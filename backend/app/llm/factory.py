from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decrypt_secret
from app.db.models import LLMConfig
from app.llm.base import LLMProvider, LLMProviderError, ProviderName
from app.llm.pricing import AVAILABLE_PROVIDER_MODELS
from app.llm.providers import AnthropicProvider, GeminiProvider, OpenAIProvider


@dataclass(frozen=True)
class ResolvedLLMConfig:
    provider: LLMProvider
    provider_name: ProviderName
    model_name: str
    temperature: float
    max_tokens: int
    timeout_seconds: int


def get_server_api_key(provider_name: str) -> str:
    settings = get_settings()
    if provider_name == "openai":
        return settings.openai_api_key
    if provider_name == "gemini":
        return settings.gemini_api_key
    if provider_name == "anthropic":
        return settings.anthropic_api_key
    return ""


def build_provider(provider_name: ProviderName, api_key: str) -> LLMProvider:
    if provider_name == "openai":
        return OpenAIProvider(api_key)
    if provider_name == "gemini":
        return GeminiProvider(api_key)
    if provider_name == "anthropic":
        return AnthropicProvider(api_key)
    raise LLMProviderError(f"Unsupported LLM provider '{provider_name}'.", provider=provider_name)


def resolve_workspace_llm(db: Session, workspace_id: UUID) -> ResolvedLLMConfig:
    settings = get_settings()
    cfg = db.execute(
        select(LLMConfig).where(LLMConfig.workspace_id == workspace_id, LLMConfig.is_active.is_(True))
    ).scalar_one_or_none()

    if cfg is not None:
        provider_name: ProviderName = cfg.provider  # type: ignore[assignment]
        model_name = cfg.model_name
        temperature = float(cfg.temperature)
        max_tokens = cfg.max_tokens
        timeout_seconds = cfg.timeout_seconds
        api_key = decrypt_secret(cfg.api_key_encrypted) if cfg.api_key_encrypted else get_server_api_key(provider_name)
    else:
        provider_name = settings.default_llm_provider
        model_name = AVAILABLE_PROVIDER_MODELS[provider_name][0]
        temperature = 0.1
        max_tokens = 4096
        timeout_seconds = 60
        api_key = get_server_api_key(provider_name)

    provider = build_provider(provider_name, api_key)
    return ResolvedLLMConfig(
        provider=provider,
        provider_name=provider_name,
        model_name=model_name,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout_seconds=timeout_seconds,
    )
