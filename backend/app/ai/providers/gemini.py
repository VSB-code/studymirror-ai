from functools import lru_cache

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.ai.providers.base import ProviderResult
from app.ai.providers.common import parse_structured_value, parse_structured_text
from app.core.config import settings


@lru_cache
def get_genai_client() -> genai.Client:
    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured")
    return genai.Client(api_key=settings.GEMINI_API_KEY)


async def generate(
    *, prompt: str, response_schema: type[BaseModel], system_instruction: str | None,
    model: str | None, temperature: float,
) -> ProviderResult:
    client = get_genai_client()
    request_config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        response_schema=response_schema,
        temperature=temperature,
        max_output_tokens=4096,
    )
    response = await client.aio.models.generate_content(
        model=model or settings.GEMINI_CHAT_MODEL,
        contents=prompt,
        config=request_config,
    )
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
        model=model or settings.GEMINI_CHAT_MODEL,
        input_tokens=getattr(usage, "prompt_token_count", None),
        output_tokens=getattr(usage, "candidates_token_count", None),
    )
