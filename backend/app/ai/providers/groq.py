"""Groq's OpenAI-compatible chat completions adapter."""

from __future__ import annotations

import httpx
from pydantic import BaseModel

from app.ai.providers.base import ProviderResult
from app.ai.providers.common import parse_structured_text, schema_instruction
from app.core.config import settings


class ProviderAPIError(RuntimeError):
    """Provider error that preserves an HTTP status for retry and failover."""

    def __init__(self, message: str, http_status: int | None = None) -> None:
        super().__init__(message)
        self.http_status = http_status
        self.status_code = http_status


class GroqFallbackProvider:
    name = "groq"
    endpoint = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(
        self,
        api_key: str,
        model: str = "openai/gpt-oss-120b",
        timeout_seconds: float = 45.0,
        max_tokens: int = 4096,
        temperature: float = 0.2,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("GROQ_API_KEY is required to initialize GroqFallbackProvider.")
        self._api_key = api_key.strip()
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=min(10.0, timeout_seconds)),
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def generate_structured(
        self,
        *,
        prompt: str,
        response_schema: type[BaseModel],
        system_instruction: str | None = None,
        temperature: float | None = None,
    ) -> ProviderResult:
        system = "\n\n".join(
            part
            for part in (system_instruction, schema_instruction(response_schema))
            if part
        )
        payload = {
            "model": self.model,
            "temperature": self.temperature if temperature is None else temperature,
            "max_completion_tokens": self.max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }

        try:
            response = await self._client.post(self.endpoint, json=payload)
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise TimeoutError("Groq request timed out") from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            detail = exc.response.text[:400]
            raise ProviderAPIError(f"Groq HTTP {status}: {detail}", http_status=status) from exc
        except httpx.HTTPError as exc:
            raise ProviderAPIError(f"Groq transport error: {exc}", http_status=503) from exc

        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise ProviderAPIError("Groq returned an empty choices list.", http_status=502)

        raw_content = choices[0].get("message", {}).get("content", "")
        if not isinstance(raw_content, str) or not raw_content.strip():
            raise ProviderAPIError("Groq returned empty message content.", http_status=502)

        usage = data.get("usage") or {}
        return ProviderResult(
            value=parse_structured_text(raw_content, response_schema),
            provider="groq",
            model=self.model,
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
        )


_provider: GroqFallbackProvider | None = None


def _get_provider() -> GroqFallbackProvider:
    global _provider
    if not settings.GROQ_API_KEY.strip():
        raise RuntimeError("GROQ_API_KEY is not configured")
    if _provider is None:
        _provider = GroqFallbackProvider(
            api_key=settings.GROQ_API_KEY,
            model=settings.GROQ_CHAT_MODEL,
            timeout_seconds=settings.AI_PROVIDER_TIMEOUT_SECONDS,
        )
    return _provider


async def startup() -> None:
    """Create the reusable HTTP client before serving requests when configured."""
    if settings.GROQ_API_KEY.strip():
        _get_provider()


async def shutdown() -> None:
    """Close the shared HTTP pool during application shutdown."""
    global _provider
    if _provider is not None:
        await _provider.aclose()
        _provider = None


async def generate(
    *, prompt: str, response_schema: type[BaseModel], system_instruction: str | None,
    model: str | None, temperature: float,
) -> ProviderResult:
    # Model hints at current call sites are Gemini-specific; Groq uses its own setting.
    del model
    return await _get_provider().generate_structured(
        prompt=prompt,
        response_schema=response_schema,
        system_instruction=system_instruction,
        temperature=temperature,
    )
