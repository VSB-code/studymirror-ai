import httpx
from pydantic import BaseModel

from app.ai.providers.base import ProviderResult
from app.ai.providers.common import parse_structured_text, schema_instruction
from app.core.config import settings


async def generate(
    *, prompt: str, response_schema: type[BaseModel], system_instruction: str | None,
    model: str | None, temperature: float,
) -> ProviderResult:
    selected_model = settings.OPENAI_CHAT_MODEL
    system = "\n\n".join(part for part in (system_instruction, schema_instruction(response_schema)) if part)
    async with httpx.AsyncClient(timeout=settings.AI_PROVIDER_TIMEOUT_SECONDS) as client:
        response = await client.post(
            "https://api.openai.com/v1/responses",
            headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
            json={
                "model": selected_model,
                "instructions": system,
                "input": prompt,
                "max_output_tokens": 4096,
                "text": {"format": {"type": "json_object"}},
            },
        )
    response.raise_for_status()
    payload = response.json()
    output = payload.get("output_text")
    if not output:
        texts = [
            block.get("text", "")
            for item in payload.get("output", [])
            for block in item.get("content", [])
            if block.get("type") == "output_text"
        ]
        output = "\n".join(texts)
    if not output:
        raise ValueError("OpenAI returned an empty structured response")
    usage = payload.get("usage") or {}
    return ProviderResult(
        value=parse_structured_text(output, response_schema),
        provider="openai",
        model=selected_model,
        input_tokens=usage.get("input_tokens"),
        output_tokens=usage.get("output_tokens"),
    )
