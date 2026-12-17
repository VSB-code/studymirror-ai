import logging

import httpx
import pytest
from pydantic import BaseModel

from app.ai.generation import llm
from app.ai.providers import openai_compatible
from app.ai.providers.base import ProviderResult
from app.ai.providers.groq import GroqFallbackProvider
from app.ai.retry import get_http_status_code, is_quota_or_rate_limit


class SampleResponse(BaseModel):
    answer: str


@pytest.mark.asyncio
async def test_groq_provider_validates_json_and_returns_usage():
    response = httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": '{"answer":"ready"}'}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 3},
        },
        request=httpx.Request("POST", GroqFallbackProvider.endpoint),
    )

    class FakeClient:
        payload = None

        async def post(self, *_args, **_kwargs):
            self.payload = _kwargs.get("json")
            return response

        async def aclose(self):
            return None

    provider = GroqFallbackProvider(api_key="test-key")
    await provider._client.aclose()
    fake_client = FakeClient()
    provider._client = fake_client
    try:
        result = await provider.generate_structured(prompt="answer", response_schema=SampleResponse)
    finally:
        await provider.aclose()

    assert result.value == SampleResponse(answer="ready")
    assert result.provider == "groq"
    assert result.input_tokens == 12
    assert result.output_tokens == 3
    assert fake_client.payload["max_completion_tokens"] == 4096
    assert "max_tokens" not in fake_client.payload


@pytest.mark.asyncio
async def test_openai_compatible_adapter_preserves_429_status(monkeypatch):
    response = httpx.Response(
        429,
        request=httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions"),
    )

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return response

    monkeypatch.setattr(openai_compatible.httpx, "AsyncClient", FakeClient)
    with pytest.raises(httpx.HTTPStatusError) as error:
        await openai_compatible.generate_chat_completions(
            prompt="hello",
            response_schema=SampleResponse,
            system_instruction=None,
            model="test-model",
            temperature=0.2,
            endpoint="https://openrouter.ai/api/v1/chat/completions",
            api_key="test-key",
            provider="openrouter",
        )

    assert get_http_status_code(error.value) == 429
    assert is_quota_or_rate_limit(error.value)


@pytest.mark.asyncio
async def test_cooldown_fallback_never_calls_unconfigured_provider(monkeypatch, caplog):
    calls = []

    async def configured_provider(**_kwargs):
        calls.append("configured")
        raise ValueError("sensitive provider response body")

    async def missing_key_provider(**_kwargs):
        calls.append("missing-key")
        return ProviderResult(
            value=SampleResponse(answer="unexpected"),
            provider="missing-key",
            model="test-model",
        )

    monkeypatch.setattr(
        llm,
        "_PROVIDERS",
        {
            "configured": (configured_provider, lambda: "configured-key", "test-model"),
            "missing": (missing_key_provider, lambda: "", "test-model"),
        },
    )
    monkeypatch.setattr(llm.settings, "AI_PRIMARY_PROVIDER", "configured")
    monkeypatch.setattr(llm.settings, "AI_FALLBACK_PROVIDERS", "missing")
    monkeypatch.setattr(llm.settings, "LLM_MAX_ATTEMPTS", 1)
    monkeypatch.setattr(llm, "is_provider_cooling_down", lambda _name: True)

    with caplog.at_level(logging.WARNING, logger="app.ai.generation.llm"):
        with pytest.raises(llm.AIProviderUnavailable) as error:
            await llm.generate_structured_with_metadata(
                prompt="hello",
                response_schema=SampleResponse,
            )

    assert calls == ["configured"]
    assert "sensitive provider response body" not in caplog.text
    assert "configured: ValueError" in (error.value.failure_summary or "")


@pytest.mark.asyncio
async def test_gemini_temporary_failure_uses_configured_fallback_and_preserves_both_attempts(monkeypatch):
    attempts = {"gemini": 0, "fallback": 0}
    request = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/test")
    response = httpx.Response(503, request=request)
    provider_error = httpx.HTTPStatusError("temporary provider text", request=request, response=response)

    async def gemini_provider(**_kwargs):
        attempts["gemini"] += 1
        raise provider_error

    async def fallback_provider(**_kwargs):
        attempts["fallback"] += 1
        return ProviderResult(
            value=SampleResponse(answer="valid fallback"),
            provider="fallback",
            model="fallback-model",
        )

    async def no_wait(_seconds):
        return None

    monkeypatch.setattr(
        llm,
        "_PROVIDERS",
        {
            "gemini": (gemini_provider, lambda: "gemini-key", "gemini-model"),
            "fallback": (fallback_provider, lambda: "fallback-key", "fallback-model"),
        },
    )
    monkeypatch.setattr(llm.settings, "AI_PRIMARY_PROVIDER", "gemini")
    monkeypatch.setattr(llm.settings, "AI_FALLBACK_PROVIDERS", "fallback")
    monkeypatch.setattr(llm.settings, "LLM_MAX_ATTEMPTS", 2)
    monkeypatch.setattr("app.ai.retry.asyncio.sleep", no_wait)
    monkeypatch.setattr("app.ai.retry.random.uniform", lambda _a, _b: 0.0)

    result = await llm.generate_structured_with_metadata(
        prompt="synthetic",
        response_schema=SampleResponse,
    )

    assert result.value.answer == "valid fallback"
    assert result.provider == "fallback"
    assert attempts == {"gemini": 2, "fallback": 1}
