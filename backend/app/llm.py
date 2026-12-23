"""The language-model side of Genie. The agent only knows the small `generate` interface below, so
tests can plug in a scripted model and the eval script can swap models without touching agent code."""
import asyncio
from dataclasses import dataclass
from typing import AsyncIterator

import httpx
from google.genai import types

# Approximate USD per 1M tokens for gemini-2.5-flash. Used only for the cost column in the evals.
PRICE_INPUT_PER_M = 0.30
PRICE_OUTPUT_PER_M = 2.50


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    return input_tokens / 1e6 * PRICE_INPUT_PER_M + output_tokens / 1e6 * PRICE_OUTPUT_PER_M


@dataclass
class LLMResult:
    content: types.Content          # the full model turn (text and/or function calls), ready to store
    input_tokens: int = 0
    output_tokens: int = 0          # includes thinking tokens, which are billed as output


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
    def __init__(self, api_key: str, model: str, thinking_level: str = "medium"):
        from google import genai

        self._genai = genai
        self.client = genai.Client(api_key=api_key)
        self.model = model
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
        last_error: Exception | None = None
        for attempt in range(3):
            parts: list[types.Part] = []
            usage = None
            started = False
            try:
                stream = await self.client.aio.models.generate_content_stream(
                    model=self.model, contents=contents, config=config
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
            except (self._genai.errors.APIError, httpx.TransportError) as e:
                last_error = e
                # network blips (DNS, connect, timeout) and temporary Gemini errors are worth another try
                retryable = isinstance(e, httpx.TransportError) or getattr(e, "code", None) in (429, 500, 503)
                if started or not retryable or attempt == 2:
                    raise
                await asyncio.sleep(1.5 * (attempt + 1))
        else:  # pragma: no cover
            raise last_error  # type: ignore[misc]

        merged = _merge_parts(parts)
        if not merged:
            merged = [types.Part(text="Sorry, I could not come up with a reply. Could you rephrase that?")]
            yield "text", merged[0].text
               # field names differ between SDK versions, so read them defensively
        out_tokens = ((getattr(usage, "candidates_token_count", None) or 0)
                      + (getattr(usage, "thoughts_token_count", None) or 0)) if usage else 0
        in_tokens = (getattr(usage, "prompt_token_count", None) or 0) if usage else 0
        yield "done", LLMResult(types.Content(role="model", parts=merged), in_tokens, out_tokens)