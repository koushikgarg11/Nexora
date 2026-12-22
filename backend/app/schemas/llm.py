from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

ProviderName = Literal["openai", "gemini", "anthropic"]


class AvailableProviderItem(BaseModel):
    provider: ProviderName
    models: list[str]
    server_key_configured: bool


class LLMConfigResponse(BaseModel):
    provider: ProviderName
    model_name: str
    key_hint: str | None = None
    has_custom_key: bool = False
    temperature: float = 0.1
    max_tokens: int = 4096
    timeout_seconds: int = 60
    available_providers: list[AvailableProviderItem]
    updated_at: datetime | None = None


class LLMConfigUpdateRequest(BaseModel):
    provider: ProviderName
    model_name: str = Field(min_length=2, max_length=100)
    api_key: str | None = Field(default=None, min_length=8, max_length=512)
    temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    max_tokens: int = Field(default=4096, ge=256, le=16384)
    timeout_seconds: int = Field(default=60, ge=5, le=180)


class LLMTestResponse(BaseModel):
    ok: bool
    provider: ProviderName
    model_name: str
    latency_ms: int
    message: str
