"""Privacy-safe diagnostics for Gemini API failures."""

import json
import logging
import re
from typing import Any
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

_SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"(?i)(?:bearer\s+)[^\s,;]+"),
    re.compile(r"(?i)(?:api[_-]?key|authorization)\s*[:=]\s*[^\s,;]+"),
)
_SENSITIVE_DETAIL_KEYS = {
    "prompt",
    "content",
    "contents",
    "input",
    "authorization",
    "headers",
    "api_key",
    "apikey",
    "access_token",
    "token",
}


def log_gemini_request_failure(
    exc: Exception,
    *,
    operation: str,
    model: str,
    api_version: str,
    request_config: dict[str, Any],
) -> None:
    """Log the provider's error fields without logging prompts, headers, or secrets."""
    response = getattr(exc, "response", None)
    endpoint = _safe_endpoint(response) or f"{api_version}/models/{model}:{operation}"
    details = getattr(exc, "details", None)
    message = getattr(exc, "message", None)
    if message is None and isinstance(details, dict):
        error = details.get("error")
        if isinstance(error, dict):
            message = error.get("message")
        if message is None:
            message = details.get("message")

    event = {
        "event": "gemini_api_error",
        "operation": operation,
        "model": model,
        "endpoint": endpoint,
        "http_status": _http_status(exc, response),
        "provider_code": _safe_scalar(getattr(exc, "code", None)),
        "provider_status": _safe_scalar(getattr(exc, "status", None)),
        "error_type": type(exc).__name__,
        "error_message": _safe_text(message),
        "provider_details": _safe_details(details),
        "request_config": request_config,
    }
    logger.error("%s", json.dumps(event, ensure_ascii=True, sort_keys=True, default=str))


def _safe_endpoint(response: Any) -> str | None:
    request = getattr(response, "request", None)
    url = getattr(request, "url", None)
    if url is None:
        return None
    try:
        parsed = urlsplit(str(url))
    except ValueError:
        return None
    if not parsed.scheme or not parsed.netloc:
        return parsed.path or None
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"


def _http_status(exc: Exception, response: Any) -> int | None:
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


def _safe_scalar(value: Any) -> str | int | float | bool | None:
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return _safe_text(value)


def _safe_details(value: Any) -> Any:
    if not isinstance(value, (dict, list, tuple)):
        return _safe_text(value)
    try:
        serialized = json.dumps(_redact_detail_fields(value), ensure_ascii=True, default=str)
    except (TypeError, ValueError):
        return _safe_text(value)
    return _safe_text(serialized, limit=4000)


def _redact_detail_fields(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _redact_detail_fields(item)
            for key, item in value.items()
            if str(key).lower() not in _SENSITIVE_DETAIL_KEYS
        }
    if isinstance(value, (list, tuple)):
        return [_redact_detail_fields(item) for item in value]
    return value


def _safe_text(value: Any, *, limit: int = 2000) -> str | None:
    if value is None:
        return None
    text = str(value)
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    text = "".join(character for character in text if character.isprintable())
    return text[:limit]
