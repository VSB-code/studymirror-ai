from dataclasses import dataclass
from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class ProviderResult(Generic[T]):
    value: T
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
