from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import WorkspaceContext, require_workspace_role
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import encrypt_secret, mask_api_key
from app.db.models import LLMConfig
from app.db.session import get_db
from app.llm.base import LLMProviderError
from app.llm.factory import get_server_api_key, resolve_workspace_llm
from app.llm.pricing import AVAILABLE_PROVIDER_MODELS
from app.schemas.llm import (
    AvailableProviderItem,
    LLMConfigResponse,
    LLMConfigUpdateRequest,
    LLMTestResponse,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/workspaces/{workspace_id}/llm-config", tags=["llm-config"])


class _PingSchema(BaseModel):
    ok: bool


def _available_providers() -> list[AvailableProviderItem]:
    return [
        AvailableProviderItem(
            provider=prov,  # type: ignore[arg-type]
            models=models,
            server_key_configured=bool(get_server_api_key(prov)),
        )
        for prov, models in AVAILABLE_PROVIDER_MODELS.items()
    ]


@router.get("", response_model=LLMConfigResponse)
def get_llm_config(
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
    db: Session = Depends(get_db),
) -> LLMConfigResponse:
    settings = get_settings()
    cfg = db.execute(
        select(LLMConfig).where(LLMConfig.workspace_id == ctx.workspace.id, LLMConfig.is_active.is_(True))
    ).scalar_one_or_none()
    if cfg is None:
        default_provider = settings.default_llm_provider
        return LLMConfigResponse(
            provider=default_provider,
            model_name=AVAILABLE_PROVIDER_MODELS[default_provider][0],
            key_hint=None,
            has_custom_key=False,
            available_providers=_available_providers(),
        )
    return LLMConfigResponse(
        provider=cfg.provider,  # type: ignore[arg-type]
        model_name=cfg.model_name,
        key_hint=cfg.key_hint,
        has_custom_key=bool(cfg.api_key_encrypted),
        temperature=float(cfg.temperature),
        max_tokens=cfg.max_tokens,
        timeout_seconds=cfg.timeout_seconds,
        available_providers=_available_providers(),
        updated_at=cfg.updated_at,
    )


@router.put("", response_model=LLMConfigResponse)
def update_llm_config(
    payload: LLMConfigUpdateRequest,
    request: Request,
    ctx: WorkspaceContext = Depends(require_workspace_role("owner")),
    db: Session = Depends(get_db),
) -> LLMConfigResponse:
    cfg = db.execute(
        select(LLMConfig).where(LLMConfig.workspace_id == ctx.workspace.id, LLMConfig.is_active.is_(True))
    ).scalar_one_or_none()

    encrypted_key: str | None = cfg.api_key_encrypted if cfg else None
    key_hint: str | None = cfg.key_hint if cfg else None
    if payload.api_key:
        try:
            encrypted_key = encrypt_secret(payload.api_key.strip())
        except RuntimeError as exc:
            raise AppError(status_code=503, code="ENCRYPTION_NOT_CONFIGURED", message=str(exc)) from exc
        key_hint = mask_api_key(payload.api_key.strip())

    if cfg is None:
        cfg = LLMConfig(
            workspace_id=ctx.workspace.id,
            provider=payload.provider,
            model_name=payload.model_name,
            api_key_encrypted=encrypted_key,
            key_hint=key_hint,
            is_active=True,
            temperature=Decimal(str(payload.temperature)),
            max_tokens=payload.max_tokens,
            timeout_seconds=payload.timeout_seconds,
            updated_by=ctx.user.id,
        )
        db.add(cfg)
    else:
        cfg.provider = payload.provider
        cfg.model_name = payload.model_name
        cfg.api_key_encrypted = encrypted_key
        cfg.key_hint = key_hint
        cfg.temperature = Decimal(str(payload.temperature))
        cfg.max_tokens = payload.max_tokens
        cfg.timeout_seconds = payload.timeout_seconds
        cfg.updated_by = ctx.user.id

    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        action="llm_config.updated",
        resource_type="llm_config",
        resource_id=str(ctx.workspace.id),
        request_id=getattr(request.state, "request_id", None),
        details={"provider": payload.provider, "model_name": payload.model_name, "has_custom_key": bool(encrypted_key)},
    )
    db.commit()
    db.refresh(cfg)

    return LLMConfigResponse(
        provider=cfg.provider,  # type: ignore[arg-type]
        model_name=cfg.model_name,
        key_hint=cfg.key_hint,
        has_custom_key=bool(cfg.api_key_encrypted),
        temperature=float(cfg.temperature),
        max_tokens=cfg.max_tokens,
        timeout_seconds=cfg.timeout_seconds,
        available_providers=_available_providers(),
        updated_at=cfg.updated_at,
    )


@router.post("/test", response_model=LLMTestResponse)
def test_llm_config(
    ctx: WorkspaceContext = Depends(require_workspace_role("owner")),
    db: Session = Depends(get_db),
) -> LLMTestResponse:
    try:
        resolved = resolve_workspace_llm(db, ctx.workspace.id)
        ping = resolved.provider.generate_structured(
            system_prompt="Return {\"ok\": true}.",
            user_payload={"ping": True},
            response_schema=_PingSchema,
            model=resolved.model_name,
            temperature=0.0,
            max_tokens=64,
            timeout_seconds=min(20, resolved.timeout_seconds),
        )
        return LLMTestResponse(
            ok=ping.parsed.ok,
            provider=resolved.provider_name,
            model_name=resolved.model_name,
            latency_ms=ping.latency_ms,
            message="LLM provider responded with valid structured JSON.",
        )
    except LLMProviderError as exc:
        raise AppError(status_code=502, code="LLM_PROVIDER_ERROR", message=str(exc)) from exc
