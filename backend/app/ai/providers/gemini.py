import json
import logging
from importlib.metadata import PackageNotFoundError, version
from functools import lru_cache

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.ai.providers.base import ProviderResult
from app.ai.providers.common import parse_structured_value, parse_structured_text
from app.ai.providers.gemini_diagnostics import log_gemini_request_failure
from app.ai.providers.gemini_schema import gemini_response_schema
from app.core.config import settings

logger = logging.getLogger(__name__)


@lru_cache
def get_genai_client() -> genai.Client:
    api_key = settings.GEMINI_API_KEY.strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")
    try:
        sdk_version = version("google-genai")
    except PackageNotFoundError:
        sdk_version = "unknown"
    logger.info(
        "Gemini client configured %s",
        json.dumps({
            "sdk_version": sdk_version,
            "api_version": settings.GEMINI_API_VERSION,
            "chat_model": settings.GEMINI_CHAT_MODEL,
            "fast_model": settings.GEMINI_FAST_MODEL,
            "embedding_model": settings.GEMINI_EMBED_MODEL,
        }, sort_keys=True),
    )
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version=settings.GEMINI_API_VERSION),
    )


async def generate(
    *, prompt: str, response_schema: type[BaseModel], system_instruction: str | None,
    model: str | None, temperature: float,
) -> ProviderResult:
    client = get_genai_client()
    selected_model = model or settings.GEMINI_CHAT_MODEL
    wire_schema = gemini_response_schema(response_schema)
    request_config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        # response_schema converts JSON Schema dictionaries into the SDK's
        # typed Schema model. In google-genai 2.34.0 that model serializes
        # nested field names such as additionalProperties as snake_case,
        # which the Gemini Developer API rejects. response_json_schema sends
        # the standard JSON Schema document without that lossy conversion.
        response_json_schema=wire_schema,
        temperature=temperature,
        max_output_tokens=4096,
    )
    try:
        response = await client.aio.models.generate_content(
            model=selected_model,
            contents=prompt,
            config=request_config,
        )
    except Exception as exc:
        log_gemini_request_failure(
            exc,
            operation="generateContent",
            model=selected_model,
            api_version=settings.GEMINI_API_VERSION,
            request_config={
                "response_mime_type": "application/json",
                "response_json_schema_root_type": wire_schema.get("type"),
                "array_cardinality_bounds_removed": True,
                "temperature": temperature,
                "max_output_tokens": 4096,
                "has_system_instruction": bool(system_instruction),
                "has_tools": False,
            },
        )
        raise
    parsed = response.parsed
    if parsed is not None:
        value = parse_structured_value(parsed, response_schema)
    elif response.text:
        value = parse_structured_text(response.text, response_schema)
    else:
        raise ValueError("Gemini returned an empty structured response")
    usage = getattr(response, "usage_metadata", None)
    return ProviderResult(
        value=value,
        provider="gemini",
        model=selected_model,
        input_tokens=getattr(usage, "prompt_token_count", None),
        output_tokens=getattr(usage, "candidates_token_count", None),
    )
