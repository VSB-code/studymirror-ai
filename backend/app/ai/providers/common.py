import json
import re
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def schema_instruction(schema: type[BaseModel]) -> str:
    return (
        "Return only a JSON object matching this JSON schema. Do not add markdown fences "
        "or text outside the object.\nJSON schema:\n"
        + json.dumps(schema.model_json_schema(), ensure_ascii=False)
    )


def parse_structured_text(text: str, schema: type[T]) -> T:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    try:
        return schema.model_validate_json(cleaned)
    except Exception:
        match = re.search(r"(\{.*\}|\[.*\])", cleaned, flags=re.DOTALL)
        if not match:
            raise
        return schema.model_validate_json(match.group(1))


def parse_structured_value(value: object, schema: type[T]) -> T:
    if isinstance(value, schema):
        return value
    if isinstance(value, str):
        return parse_structured_text(value, schema)
    return schema.model_validate(value)
