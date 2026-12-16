import httpx
from pydantic import BaseModel

from app.ai.providers.base import ProviderResult
from app.ai.providers.common import parse_structured_text, schema_instruction
from app.core.config import settings


async def generate(
    *, prompt: str, response_schema: type[BaseModel], system_instruction: str | None,
    model: str | None, temperature: float,
) -> ProviderResult:
    selected_model = settings.MISTRAL_CHAT_MODEL
    system = "\n\n".join(part for part in (system_instruction, schema_instruction(response_schema)) if part)
    async with httpx.AsyncClient(timeout=settings.AI_PROVIDER_TIMEOUT_SECONDS) as client:
        response = await client.post(
            "https://api.mistral.ai/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.MISTRAL_API_KEY}"},
            json={
                "model": selected_model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "temperature": temperature,
                "response_format": {"type": "json_object"},
            },
        )
    response.raise_for_status()
    payload = response.json()
    choices = payload.get("choices") or []
    content = choices[0].get("message", {}).get("content") if choices else None
    if not content:
        raise ValueError("Mistral returned an empty structured response")
    usage = payload.get("usage") or {}
    return ProviderResult(
        value=parse_structured_text(content, response_schema),
        provider="mistral",
        model=selected_model,
        input_tokens=usage.get("prompt_tokens"),
        output_tokens=usage.get("completion_tokens"),
    )
