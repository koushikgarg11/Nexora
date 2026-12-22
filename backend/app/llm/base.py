from dataclasses import dataclass
from typing import Any, Generic, Literal, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)
ProviderName = Literal["openai", "gemini", "anthropic"]


@dataclass(frozen=True)
class StructuredLLMResult(Generic[T]):
    parsed: T
    provider: ProviderName
    model: str
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    latency_ms: int


class LLMProviderError(Exception):
    def __init__(self, message: str, *, provider: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.provider = provider
        self.retryable = retryable


class LLMProvider(Protocol):
    provider_name: ProviderName

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_payload: dict[str, Any],
        response_schema: type[T],
        model: str,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        timeout_seconds: int = 60,
    ) -> StructuredLLMResult[T]: ...
