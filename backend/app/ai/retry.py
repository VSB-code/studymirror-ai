import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

import httpx

T = TypeVar("T")
logger = logging.getLogger(__name__)

# Provider name -> monotonic timestamp when it becomes eligible again.
_PROVIDER_COOLDOWN_UNTIL: dict[str, float] = {}


def _cooldown_key(provider: str) -> str:
    return provider


def is_provider_cooling_down(provider: str) -> bool:
    return _PROVIDER_COOLDOWN_UNTIL.get(_cooldown_key(provider), 0) > time.monotonic()


def mark_provider_cooling_down(provider: str, seconds: float) -> None:
    _PROVIDER_COOLDOWN_UNTIL[_cooldown_key(provider)] = time.monotonic() + seconds


def _quota_cooldown_seconds(exc: Exception) -> float:
    message = str(exc).lower()
    return 900 if "per day" in message else 60


def _cooldown_error(provider: str, exc: Exception) -> None:
    mark_provider_cooling_down(provider, _quota_cooldown_seconds(exc))
    logger.warning(
        "Provider quota hit; failing over immediately provider=%s http_status=%s cooldown=%ss",
        provider,
        get_http_status_code(exc),
        _quota_cooldown_seconds(exc),
    )


def get_http_status_code(exc: Exception) -> int | None:
    """Extract a numeric HTTP status without logging provider response bodies."""
    response = getattr(exc, "response", None)
    for candidate in (
        getattr(exc, "code", None),
        getattr(exc, "status_code", None),
        getattr(response, "status_code", None),
    ):
        try:
            status = int(candidate)
        except (TypeError, ValueError):
            continue
        if 100 <= status <= 599:
            return status
    return None


def is_quota_or_rate_limit(exc: Exception) -> bool:
    """429 / quota / resource-exhausted errors: do not retry the same provider."""
    status = get_http_status_code(exc)
    message = str(exc).lower()
    return (
        status == 429
        or "429" in message
        or "resource_exhausted" in message
        or "quota" in message
        or "rate_limit" in message
        or "rate limit" in message
    )


def is_transient_error(exc: Exception) -> bool:
    """Recognize common retryable API/network failures without retrying quota errors."""
    if is_quota_or_rate_limit(exc):
        return False

    if get_http_status_code(exc) in {408, 500, 502, 503, 504}:
        return True

    if isinstance(exc, (httpx.TransportError, TimeoutError, ConnectionError, OSError)):
        return True

    message = str(exc).lower()
    return any(
        marker in message
        for marker in (
            "429",
            "resource_exhausted",
            "rate limit",
            "503",
            "unavailable",
            "timeout",
            "deadline exceeded",
            "connection reset",
            "connection refused",
            "temporarily unavailable",
        )
    )


async def call_with_retry(
    operation: Callable[[], Awaitable[T]],
    *,
    timeout_seconds: float,
    max_attempts: int,
    operation_name: str,
    provider_name: str | None = None,
) -> T:
    """Run an async API call with a per-attempt timeout and short bounded backoff."""
    for attempt in range(max_attempts):
        try:
            return await asyncio.wait_for(operation(), timeout=timeout_seconds)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if is_quota_or_rate_limit(exc):
                _cooldown_error(provider_name or operation_name, exc)
                raise
            if attempt + 1 >= max_attempts or not is_transient_error(exc):
                raise
            delay = min(0.5 * (2**attempt) + random.uniform(0, 0.25), 2.0)
            # Avoid logging exception payloads, which may contain request details.
            logger.warning(
                "%s failed transiently (attempt %s/%s; error_type=%s; http_status=%s); retrying in %.2fs",
                operation_name,
                attempt + 1,
                max_attempts,
                type(exc).__name__,
                get_http_status_code(exc),
                delay,
            )
            await asyncio.sleep(delay)

    raise RuntimeError(f"{operation_name} failed without an exception")
