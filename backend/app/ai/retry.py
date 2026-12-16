import asyncio
import logging
import random
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")
logger = logging.getLogger(__name__)


def is_transient_error(exc: Exception) -> bool:
    """Recognize common retryable API/network failures without retrying bad input."""
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    response = getattr(exc, "response", None)
    status = status or getattr(response, "status_code", None)
    if status is not None:
        try:
            if int(status) in {408, 429, 500, 502, 503, 504}:
                return True
        except (TypeError, ValueError):
            pass

    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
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
) -> T:
    """Run an async API call with a per-attempt timeout and short bounded backoff."""
    for attempt in range(max_attempts):
        try:
            return await asyncio.wait_for(operation(), timeout=timeout_seconds)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if attempt + 1 >= max_attempts or not is_transient_error(exc):
                raise
            delay = min(0.5 * (2**attempt) + random.uniform(0, 0.25), 2.0)
            # Avoid logging exception payloads, which may contain request details.
            logger.warning(
                "%s failed transiently (attempt %s/%s); retrying in %.2fs",
                operation_name,
                attempt + 1,
                max_attempts,
                delay,
            )
            await asyncio.sleep(delay)

    raise RuntimeError(f"{operation_name} failed without an exception")
