import httpx
from pydantic import BaseModel

from app.ai.providers.base import ProviderResult
from app.ai.providers.common import parse_structured_value, parse_structured_text
from app.core.config import settings


async def generate(
    *, prompt: str, response_schema: type[BaseModel], system_instruction: str | None,
    model: str | None, temperature: float,
) -> ProviderResult:
    selected_model = settings.ANTHROPIC_CHAT_MODEL
    async with httpx.AsyncClient(timeout=settings.AI_PROVIDER_TIMEOUT_SECONDS) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": settings.ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": selected_model,
                "max_tokens": 4096,
                "temperature": temperature,
                "system": system_instruction or "",
                "messages": [{"role": "user", "content": prompt}],
                "tools": [{
                    "name": "structured_response",
                    "description": "Return a response matching the required schema.",
                    "input_schema": response_schema.model_json_schema(),
                }],
                "tool_choice": {"type": "tool", "name": "structured_response"},
            },
        )
    response.raise_for_status()
    payload = response.json()
    blocks = payload.get("content", [])
    tool_result = next((block.get("input") for block in blocks if block.get("type") == "tool_use"), None)
    if tool_result is not None:
        value = parse_structured_value(tool_result, response_schema)
    else:
        text = "\n".join(block.get("text", "") for block in blocks if block.get("type") == "text")
        value = parse_structured_text(text, response_schema)
    usage = payload.get("usage") or {}
    return ProviderResult(
        value=value,
        provider="anthropic",
        model=selected_model,
        input_tokens=usage.get("input_tokens"),
        output_tokens=usage.get("output_tokens"),
    )
