from functools import lru_cache
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.core.config import settings

T = TypeVar("T", bound=BaseModel)


@lru_cache
def get_genai_client() -> genai.Client:
    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured in .env")
    return genai.Client(api_key=settings.GEMINI_API_KEY)


async def generate_structured(
    *,
    prompt: str,
    response_schema: type[T],
    system_instruction: str | None = None,
    model: str | None = None,
    temperature: float = 0.2,
) -> T:
    client = get_genai_client()
    response = await client.aio.models.generate_content(
        model=model or settings.GEMINI_CHAT_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=temperature,
        ),
    )

    parsed = response.parsed
    if parsed is not None:
        if isinstance(parsed, response_schema):
            return parsed
        return response_schema.model_validate(parsed)

    if not response.text:
        raise ValueError("Empty structured response returned by Gemini")
    return response_schema.model_validate_json(response.text)
