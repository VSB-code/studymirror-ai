import httpx
from pydantic import BaseModel

from app.ai.providers.base import ProviderResult
from app.ai.providers.common import parse_structured_text, schema_instruction
from app.core.config import settings


def chat_completions_payload(
    model: str,
    system: str,
    prompt: str,
    temperature: float,
) -> dict:
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
        "response_format": {"type": "json_object"},
    }


async def generate_chat_completions(
    *, prompt: str, response_schema: type[BaseModel], system_instruction: str | None,
    model: str, temperature: float, endpoint: str, api_key: str, provider: str,
) -> ProviderResult:
    system = "\n\n".join(part for part in (system_instruction, schema_instruction(response_schema)) if part)
    async with httpx.AsyncClient(timeout=settings.AI_PROVIDER_TIMEOUT_SECONDS) as client:
        response = await client.post(
            endpoint,
            headers={"Authorization": f"Bearer {api_key}"},
            json=chat_completions_payload(model, system, prompt, temperature),
        )
    if response.status_code == 429:
        # Preserve the status so the router can cool this provider down immediately.
        raise RuntimeError("rate_limit_exhausted")
    response.raise_for_status()
    payload = response.json()
    choices = payload.get("choices") or []
    content = choices[0].get("message", {}).get("content") if choices else None
    if not content:
        raise ValueError(f"{provider} returned an empty structured response")
    usage = payload.get("usage") or {}
    return ProviderResult(
        value=parse_structured_text(content, response_schema),
        provider=provider,
        model=model,
        input_tokens=usage.get("prompt_tokens"),
        output_tokens=usage.get("completion_tokens"),
    )