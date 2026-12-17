import asyncio
import json
import logging
from typing import TypeVar

from pydantic import BaseModel

from app.ai.providers import anthropic, gemini, groq, mistral, openai, openrouter
from app.ai.providers.base import ProviderResult
from app.ai.providers.gemini_diagnostics import log_gemini_request_failure
from app.ai.retry import (
    call_with_retry,
    classify_provider_error,
    get_http_status_code,
    is_provider_cooling_down,
    is_transient_error,
)
from app.core.config import settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

# Kept as a public import for the Gemini embedding module and existing callers.
get_genai_client = gemini.get_genai_client

_PROVIDERS = {
    "gemini": (gemini.generate, lambda: settings.GEMINI_API_KEY, settings.GEMINI_CHAT_MODEL),
    "openai": (openai.generate, lambda: settings.OPENAI_API_KEY, settings.OPENAI_CHAT_MODEL),
    "anthropic": (anthropic.generate, lambda: settings.ANTHROPIC_API_KEY, settings.ANTHROPIC_CHAT_MODEL),
    "mistral": (mistral.generate, lambda: settings.MISTRAL_API_KEY, settings.MISTRAL_CHAT_MODEL),
    "groq": (groq.generate, lambda: settings.GROQ_API_KEY, settings.GROQ_CHAT_MODEL),
    "openrouter": (
        openrouter.generate,
        lambda: settings.OPENROUTER_API_KEY,
        settings.OPENROUTER_CHAT_MODEL,
    ),
}


class AIProviderUnavailable(RuntimeError):
    """No configured provider could produce a validated response."""

    def __init__(self, message: str, *, failure_summary: str | None = None) -> None:
        super().__init__(message)
        self.failure_summary = failure_summary


def _provider_order() -> list[str]:
    primary = settings.AI_PRIMARY_PROVIDER.strip().lower()
    if primary not in _PROVIDERS:
        raise ValueError(f"Unsupported AI_PRIMARY_PROVIDER: {primary}")
    fallbacks = [
        item.strip().lower()
        for item in settings.AI_FALLBACK_PROVIDERS.split(",")
        if item.strip()
    ]
    invalid = [name for name in fallbacks if name not in _PROVIDERS]
    if invalid:
        raise ValueError(f"Unsupported AI fallback provider(s): {', '.join(invalid)}")
    return list(dict.fromkeys([primary, *fallbacks]))


def configured_provider_names() -> list[str]:
    """Return configured provider names in failover order without exposing credentials."""
    return [name for name in _provider_order() if _PROVIDERS[name][1]().strip()]


async def generate_structured_with_metadata(
    *,
    prompt: str,
    response_schema: type[T],
    system_instruction: str | None = None,
    model: str | None = None,
    temperature: float = 0.2,
) -> ProviderResult[T]:
    """Generate typed output, falling through configured providers on failure.

    Model hints from existing call sites are Gemini-specific (for example, the
    fast topic model). Other providers use their own configured model names.
    """
    available = configured_provider_names()
    if not available:
        logger.error("AI generation is not configured: no provider API keys were found")
        raise AIProviderUnavailable(
            "No AI provider API key is configured; set GEMINI_API_KEY or a fallback provider key.",
            failure_summary="No provider API keys were loaded by the backend.",
        )
    if len(available) == 1:
        logger.warning(
            "Only one AI provider is enabled; configure AI_FALLBACK_PROVIDERS and valid keys for failover"
        )

    timeout = min(settings.LLM_TIMEOUT_SECONDS, settings.AI_PROVIDER_TIMEOUT_SECONDS)
    safe_failures: list[str] = []
    # Providers on a quota cooldown are skipped entirely; only use them if every
    # configured provider is in cooldown.
    active = [name for name in available if not is_provider_cooling_down(name)]
    # If every configured provider is cooling down, try the configured set as a
    # last resort. Never invoke providers that do not have API keys configured.
    candidates = active or available
    try:
        async with asyncio.timeout(settings.AI_ORCHESTRATION_TIMEOUT_SECONDS):
            for name in candidates:
                adapter, _, configured_model = _PROVIDERS[name]
                selected_model = model if name == "gemini" and model else configured_model
                try:
                    result = await call_with_retry(
                        lambda adapter=adapter, selected_model=selected_model: adapter(
                            prompt=prompt,
                            response_schema=response_schema,
                            system_instruction=system_instruction,
                            model=selected_model,
                            temperature=temperature,
                        ),
                        timeout_seconds=timeout,
                        max_attempts=settings.LLM_MAX_ATTEMPTS,
                        operation_name=f"{name} structured generation",
                        provider_name=name,
                    )
                    logger.info(
                        "AI generation succeeded provider=%s model=%s input_tokens=%s output_tokens=%s",
                        result.provider,
                        result.model,
                        result.input_tokens,
                        result.output_tokens,
                    )
                    return result
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    http_status = get_http_status_code(exc)
                    error_category = classify_provider_error(exc)
                    status_detail = (
                        f"HTTP {http_status} ({error_category})"
                        if http_status
                        else f"{type(exc).__name__} ({error_category})"
                    )
                    safe_failures.append(f"{name}: {status_detail}")
                    logger.warning(
                        "AI provider attempt failed %s",
                        json.dumps({
                            "provider": name,
                            "model": selected_model,
                            "operation": "structured_generation",
                            "error_type": type(exc).__name__,
                            "error_category": error_category,
                            "http_status": http_status,
                        }, sort_keys=True),
                    )
    except TimeoutError as exc:
        logger.warning("AI provider orchestration exceeded its total deadline")
        raise AIProviderUnavailable(
            "AI generation exceeded its time budget",
            failure_summary="Configured providers exceeded the request time limit.",
        ) from exc

    logger.error("All configured AI providers failed providers=%s", "; ".join(safe_failures))
    raise AIProviderUnavailable(
        "All configured AI providers failed to generate a valid response",
        failure_summary="Provider results: " + "; ".join(safe_failures),
    )


async def generate_structured(
    *,
    prompt: str,
    response_schema: type[T],
    system_instruction: str | None = None,
    model: str | None = None,
    temperature: float = 0.2,
) -> T:
    """Compatibility API used by chat, quiz generation, and topic analysis."""
    result = await generate_structured_with_metadata(
        prompt=prompt,
        response_schema=response_schema,
        system_instruction=system_instruction,
        model=model,
        temperature=temperature,
    )
    return result.value


from collections.abc import AsyncGenerator
from google import genai
from google.genai import types


async def stream_text(
    *,
    contents,
    system_instruction: str | None = None,
    model: str | None = None,
    temperature: float = 0.3,
    max_output_tokens: int = 1800,
    timeout_seconds: float | None = None,
    first_token_timeout_seconds: float | None = None,
    model_timeout_seconds: float | None = None,
) -> AsyncGenerator[str, None]:
    """Stream Gemini output with bounded first-token and total deadlines.

    The fast model is tried only when the primary fails before producing text;
    once text has reached the client, changing models would corrupt the answer.
    """
    client = get_genai_client()
    primary = model or settings.GEMINI_CHAT_MODEL
    candidates = list(dict.fromkeys([primary, settings.GEMINI_FAST_MODEL]))
    total_timeout = timeout_seconds or settings.CHAT_STREAM_TIMEOUT_SECONDS
    first_timeout = first_token_timeout_seconds or settings.CHAT_FIRST_TOKEN_TIMEOUT_SECONDS
    per_model_timeout = model_timeout_seconds or settings.CHAT_MODEL_TIMEOUT_SECONDS

    last_exc: Exception | None = None
    try:
        async with asyncio.timeout(total_timeout):
            for idx, candidate_model in enumerate(candidates):
                yielded_any = False
                try:
                    async with asyncio.timeout(per_model_timeout):
                        request_config = types.GenerateContentConfig(
                            system_instruction=system_instruction,
                            temperature=temperature,
                            max_output_tokens=max_output_tokens,
                        )

                        async def start_stream():
                            stream = await client.aio.models.generate_content_stream(
                                model=candidate_model,
                                contents=contents,
                                config=request_config,
                            )
                            iterator = stream.__aiter__()
                            async with asyncio.timeout(first_timeout):
                                while True:
                                    chunk = await anext(iterator)
                                    if chunk.text:
                                        return iterator, chunk.text
                            raise ValueError("Gemini returned no text in the response stream")

                        try:
                            iterator, first_text = await call_with_retry(
                                start_stream,
                                timeout_seconds=first_timeout + 0.1,
                                max_attempts=min(2, settings.LLM_MAX_ATTEMPTS),
                                operation_name="Gemini chat stream first token",
                                provider_name="gemini",
                            )
                        except StopAsyncIteration as exc:
                            raise ValueError("Gemini returned no text in the response stream") from exc
                        yielded_any = True
                        yield first_text
                        async for chunk in iterator:
                            if chunk.text:
                                yield chunk.text
                    return
                except StopAsyncIteration:
                    last_exc = ValueError("Gemini returned no text in the response stream")
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    last_exc = exc
                    log_gemini_request_failure(
                        exc,
                        operation="streamGenerateContent",
                        model=candidate_model,
                        api_version=settings.GEMINI_API_VERSION,
                        request_config={
                            "response_mime_type": None,
                            "response_schema": None,
                            "temperature": temperature,
                            "max_output_tokens": max_output_tokens,
                            "has_system_instruction": bool(system_instruction),
                            "has_tools": False,
                            "stream": True,
                        },
                    )

                # Retry the fast model only before any token has been delivered.
                safe_empty_response = (
                    isinstance(last_exc, ValueError)
                    and str(last_exc) == "Gemini returned no text in the response stream"
                )
                if (
                    yielded_any
                    or not (is_transient_error(last_exc) or safe_empty_response)
                    or idx >= len(candidates) - 1
                ):
                    raise last_exc
                logger.warning(
                    "Gemini model failed before first text; trying fallback model=%s error_type=%s",
                    candidates[idx + 1],
                    type(last_exc).__name__ if last_exc else "Unknown",
                )
    except TimeoutError as exc:
        logger.warning("Gemini chat stream exceeded its %ss deadline", total_timeout)
        raise TimeoutError("AI response exceeded the chat time limit") from exc

    if last_exc:
        raise last_exc
