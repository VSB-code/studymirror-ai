from pydantic import BaseModel

from app.ai.providers.base import ProviderResult
from app.ai.providers.openai_compatible import generate_chat_completions
from app.core.config import settings


async def generate(
    *, prompt: str, response_schema: type[BaseModel], system_instruction: str | None,
    model: str | None, temperature: float,
) -> ProviderResult:
    # Model hints at existing call sites are Gemini-specific; OpenRouter uses its own setting.
    return await generate_chat_completions(
        prompt=prompt,
        response_schema=response_schema,
        system_instruction=system_instruction,
        model=model or settings.OPENROUTER_CHAT_MODEL,
        temperature=temperature,
        endpoint="https://openrouter.ai/api/v1/chat/completions",
        api_key=settings.OPENROUTER_API_KEY,
        provider="openrouter",
    )