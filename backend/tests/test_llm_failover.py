"""GeminiLLM must survive an overloaded model: no network or key needed, the client is faked."""
import asyncio
from types import SimpleNamespace

import pytest
from google.genai import errors, types

from app import llm as llm_module
from app.llm import GeminiLLM


def _chunk(text):
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part(text=text)]))],
        usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=7, candidates_token_count=3),
    )


def _fake_client(behaviour, calls):
    async def generate_content_stream(*, model, contents, config):
        calls.append(model)
        outcome = behaviour[model]
        if isinstance(outcome, Exception):
            raise outcome

        async def stream():
            yield _chunk(outcome)

        return stream()

    return SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content_stream=generate_content_stream)))


async def _run(llm):
    out = []
    async for kind, payload in llm.generate(system="s", contents=[], tools=[]):
        out.append((kind, payload))
    return out


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def instant(_):
        return None

    monkeypatch.setattr(llm_module.asyncio, "sleep", instant)


def _llm(behaviour, calls):
    g = GeminiLLM("key", "main", "medium", ["backup-1", "backup-2"])
    g.client = _fake_client(behaviour, calls)
    return g


def test_overloaded_main_model_fails_over_to_the_next():
    calls = []
    overloaded = errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})
    out = asyncio.run(_run(_llm({"main": overloaded, "backup-1": "hello from backup"}, calls)))
    assert calls == ["main", "backup-1"]
    kind, result = out[-1]
    assert kind == "done" and result.model == "backup-1" and result.input_tokens == 7 and result.output_tokens == 3
    assert ("text", "hello from backup") in out


def test_a_healthy_main_model_is_used_directly():
    calls = []
    out = asyncio.run(_run(_llm({"main": "hi"}, calls)))
    assert calls == ["main"] and out[-1][1].model == "main"


def test_a_fallback_that_rejects_our_settings_is_skipped():
    calls = []
    behaviour = {
        "main": errors.ServerError(503, {"error": {"code": 503, "message": "busy"}}),
        "backup-1": errors.ClientError(400, {"error": {"code": 400, "message": "thinking level not supported"}}),
        "backup-2": "ok",
    }
    out = asyncio.run(_run(_llm(behaviour, calls)))
    assert calls == ["main", "backup-1", "backup-2"] and out[-1][1].model == "backup-2"


def test_a_real_error_on_the_main_model_is_not_hidden():
    calls = []
    bad_key = errors.ClientError(403, {"error": {"code": 403, "message": "bad key"}})
    with pytest.raises(errors.ClientError):
        asyncio.run(_run(_llm({"main": bad_key}, calls)))
    assert calls == ["main"]


def test_gives_up_when_every_model_is_down():
    calls = []
    down = errors.ServerError(503, {"error": {"code": 503, "message": "busy"}})
    with pytest.raises(errors.ServerError):
        asyncio.run(_run(_llm({"main": down, "backup-1": down, "backup-2": down}, calls)))
    assert calls == ["main", "backup-1", "backup-2", "main"]



def test_a_timeout_from_another_httpx_package_still_fails_over():
    class TransportError(Exception):          # stands in for httpx2.TransportError (a different class)
        pass

    class ReadTimeout(TransportError):
        pass

    calls = []
    out = asyncio.run(_run(_llm({"main": ReadTimeout(), "backup-1": "answer"}, calls)))
    assert calls == ["main", "backup-1"] and out[-1][1].model == "backup-1"


def test_unrelated_bugs_are_not_swallowed():
    calls = []
    with pytest.raises(ValueError):
        asyncio.run(_run(_llm({"main": ValueError("our bug")}, calls)))
    assert calls == ["main"]