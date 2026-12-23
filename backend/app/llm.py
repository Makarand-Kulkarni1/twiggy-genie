"""The language-model side of Genie. The agent only knows the small `generate` interface below, so
tests can plug in a scripted model and the eval script can swap models without touching agent code."""
import asyncio
from dataclasses import dataclass
from typing import AsyncIterator

import httpx
from google.genai import types

# Approximate USD per 1M tokens (check the current Gemini price list). Used only for the cost column in the evals.
PRICE_INPUT_PER_M = 0.30
PRICE_OUTPUT_PER_M = 2.50


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    return input_tokens / 1e6 * PRICE_INPUT_PER_M + output_tokens / 1e6 * PRICE_OUTPUT_PER_M


@dataclass
class LLMResult:
    content: types.Content          # the full model turn (text and/or function calls), ready to store
    input_tokens: int = 0
    output_tokens: int = 0          # includes thinking tokens, which are billed as output
    model: str = ""                 # which model actually answered (after any failover)


# ------------------------------------------------------------------ tool schemas
_KEEP = {"type", "description", "properties", "required", "items", "enum", "minimum", "maximum"}


def clean_schema(schema: dict) -> dict:
    """Pydantic's JSON schema is richer than Gemini likes: drop titles and defaults, and turn
    `anyOf: [X, null]` (an optional field) into plain X."""
    if "anyOf" in schema:
        options = [s for s in schema["anyOf"] if s.get("type") != "null"]
        merged = dict(options[0]) if options else {"type": "string"}
        if "description" in schema:
            merged["description"] = schema["description"]
        return clean_schema(merged)
    out = {k: v for k, v in schema.items() if k in _KEEP}
    if "properties" in out:
        out["properties"] = {k: clean_schema(v) for k, v in out["properties"].items()}
    if "items" in out:
        out["items"] = clean_schema(out["items"])
    return out


def build_declarations(mcp_tools: list[dict]) -> list[types.FunctionDeclaration]:
    return [
        types.FunctionDeclaration(
            name=t["name"], description=t.get("description", ""),
            parameters_json_schema=clean_schema(t["inputSchema"]),
        )
        for t in mcp_tools
    ]

_NETWORK_ERROR_NAMES = {"TransportError", "TimeoutException", "TimeoutError"}


def _is_network_error(e: Exception) -> bool:
    """Timeouts, DNS and connection failures. Matched by class name as well, because the SDK may raise
    them from a different httpx package than the one we import (httpx vs httpx2)."""
    return isinstance(e, (httpx.TransportError, OSError, asyncio.TimeoutError)) or any(
        c.__name__ in _NETWORK_ERROR_NAMES for c in type(e).__mro__
    )

# ------------------------------------------------------------------ Gemini
def _merge_parts(parts: list[types.Part]) -> list[types.Part]:
    """Streaming gives text in many small pieces: glue neighbours together, keep function calls and
    thought signatures intact (Gemini wants them echoed back on the next request)."""
    merged: list[types.Part] = []
    for p in parts:
        if p.function_call:
            merged.append(p)
        elif p.text and not p.thought:
            last = merged[-1] if merged else None
            if last is not None and last.text is not None and not last.function_call:
                last.text += p.text
                if p.thought_signature:
                    last.thought_signature = p.thought_signature
            else:
                merged.append(types.Part(text=p.text, thought_signature=p.thought_signature))
    return merged


class GeminiLLM:
    """Gemini with automatic failover: if the main model is overloaded (503), rate limited (429) or
    unreachable, the same request is retried on the next model in the list instead of failing the chat."""

    def __init__(self, api_key: str, model: str, thinking_level: str = "medium",
                 fallback_models: list[str] | None = None, timeout_seconds: int = 60):
        from google import genai

        self._genai = genai
        self.client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_seconds * 1000))
        self.model = model
        self.models = list(dict.fromkeys([model, *(fallback_models or [])]))
        self.thinking_level = thinking_level

    async def generate(
        self, *, system: str, contents: list[types.Content], tools: list[types.FunctionDeclaration]
    ) -> AsyncIterator[tuple[str, object]]:
        """Yields ("text", delta) as tokens arrive, then ("done", LLMResult)."""
        config = types.GenerateContentConfig(
            system_instruction=system,
            # Gemini 3 is tuned for its default temperature, so we leave it alone.
            tools=[types.Tool(function_declarations=tools)],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),  # our loop runs the tools
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel(self.thinking_level.upper())),
        )

        attempts = len(self.models) + 1          # every model once, then the main one again
        for attempt in range(attempts):
            model = self.models[attempt % len(self.models)]
            parts: list[types.Part] = []
            usage = None
            started = False
            try:
                stream = await self.client.aio.models.generate_content_stream(
                    model=model, contents=contents, config=config
                )
                async for chunk in stream:
                    if chunk.usage_metadata:
                        usage = chunk.usage_metadata
                    candidate = chunk.candidates[0] if chunk.candidates else None
                    if candidate is None or candidate.content is None or not candidate.content.parts:
                        continue
                    for p in candidate.content.parts:
                        parts.append(p)
                        if p.text and not p.thought and not p.function_call:
                            started = True
                            yield "text", p.text
                break
            except Exception as e:
                is_api_error = isinstance(e, self._genai.errors.APIError)
                network = _is_network_error(e)
                if not (is_api_error or network):
                    raise
                # Network blips and temporary Gemini errors are worth another try. A fallback model that
                # rejects our settings (4xx) is skipped too. Never retry once text has reached the user.
                temporary = network or getattr(e, "code", None) in (429, 500, 503)
                on_fallback = model != self.model
                if started or attempt == attempts - 1 or not (temporary or on_fallback):
                    raise
                await asyncio.sleep(min(1.0 * (attempt + 1), 3.0))

        merged = _merge_parts(parts)

        if not merged:
            merged = [types.Part(text="Sorry, I could not come up with a reply. Could you rephrase that?")]
            yield "text", merged[0].text
        # field names differ between SDK versions, so read them defensively
        out_tokens = ((getattr(usage, "candidates_token_count", None) or 0)
                      + (getattr(usage, "thoughts_token_count", None) or 0)) if usage else 0
        in_tokens = (getattr(usage, "prompt_token_count", None) or 0) if usage else 0
        yield "done", LLMResult(types.Content(role="model", parts=merged), in_tokens, out_tokens, model)