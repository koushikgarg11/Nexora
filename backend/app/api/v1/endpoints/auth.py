from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_opaque_token,
    hash_password,
    utc_now,
    verify_password,
)
from app.db.models import RefreshToken, User
from app.db.session import get_db
from app.schemas.auth import (
    AccessTokenResponse,
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/auth", tags=["auth"])


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_expire_days * 86400,
        path=f"{settings.api_v1_prefix}/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=f"{settings.api_v1_prefix}/auth",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )


def _issue_refresh_token(
    db: Session,
    *,
    user_id: UUID,
    family_id: UUID | None,
    request: Request,
) -> str:
    settings = get_settings()
    raw_token, token_hash = generate_refresh_token()
    record = RefreshToken(
        user_id=user_id,
        family_id=family_id or uuid4(),
        token_hash=token_hash,
        expires_at=utc_now() + timedelta(days=settings.refresh_token_expire_days),
        user_agent=(request.headers.get("user-agent") or "")[:255] or None,
        ip_address=request.client.host if request.client else None,
    )
    db.add(record)
    return raw_token


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    email = payload.email.lower().strip()
    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing is not None:
        raise AppError(status_code=409, code="EMAIL_EXISTS", message="An account with this email already exists.")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        last_login_at=utc_now(),
    )
    db.add(user)
    db.flush()

    access_token, expires_in = create_access_token(user_id=user.id, email=user.email)
    raw_refresh = _issue_refresh_token(db, user_id=user.id, family_id=None, request=request)
    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=user.id,
        action="auth.registered",
        resource_type="user",
        resource_id=str(user.id),
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
        details={"email": email},
    )
    db.commit()
    db.refresh(user)

    _set_refresh_cookie(response, raw_refresh)
    return AuthResponse(
        user=UserResponse.model_validate(user),
        access_token=access_token,
        expires_in=expires_in,
    )


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    email = payload.email.lower().strip()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise AppError(status_code=401, code="INVALID_CREDENTIALS", message="Invalid email or password.")

    user.last_login_at = utc_now()
    access_token, expires_in = create_access_token(user_id=user.id, email=user.email)
    raw_refresh = _issue_refresh_token(db, user_id=user.id, family_id=None, request=request)
    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=user.id,
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    _set_refresh_cookie(response, raw_refresh)
    return AuthResponse(
        user=UserResponse.model_validate(user),
        access_token=access_token,
        expires_in=expires_in,
    )


@router.post("/refresh", response_model=AccessTokenResponse)
def refresh_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AccessTokenResponse:
    settings = get_settings()
    raw_cookie = request.cookies.get(settings.refresh_cookie_name)
    if not raw_cookie:
        raise AppError(status_code=401, code="REFRESH_MISSING", message="Refresh token cookie missing.")

    token_hash = hash_opaque_token(raw_cookie)
    stored = db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash)).scalar_one_or_none()
    if stored is None:
        _clear_refresh_cookie(response)
        raise AppError(status_code=401, code="REFRESH_INVALID", message="Invalid refresh token.")

    if stored.revoked_at is not None:
        # Refresh token reuse detected -> revoke entire token family immediately!
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == stored.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utc_now())
        )
        record_audit_event(
            db,
            actor_type="system",
            actor_user_id=stored.user_id,
            action="auth.refresh_reuse_detected",
            resource_type="refresh_token_family",
            resource_id=str(stored.family_id),
            request_id=getattr(request.state, "request_id", None),
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        _clear_refresh_cookie(response)
        raise AppError(
            status_code=401,
            code="REFRESH_REUSED",
            message="Refresh token reuse detected. Session family revoked.",
        )

    if _ensure_utc(stored.expires_at) <= utc_now():
        stored.revoked_at = utc_now()
        db.commit()
        _clear_refresh_cookie(response)
        raise AppError(status_code=401, code="REFRESH_EXPIRED", message="Refresh token expired.")

    user = db.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise AppError(status_code=401, code="USER_INACTIVE", message="User inactive.")

    # Rotate refresh token
    stored.revoked_at = utc_now()
    new_raw = _issue_refresh_token(db, user_id=user.id, family_id=stored.family_id, request=request)
    access_token, expires_in = create_access_token(user_id=user.id, email=user.email)
    db.commit()

    _set_refresh_cookie(response, new_raw)
    return AccessTokenResponse(access_token=access_token, expires_in=expires_in)


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Response:
    settings = get_settings()
    raw_cookie = request.cookies.get(settings.refresh_cookie_name)
    if raw_cookie:
        token_hash = hash_opaque_token(raw_cookie)
        stored = db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash)).scalar_one_or_none()
        if stored is not None:
            db.execute(
                update(RefreshToken)
                .where(RefreshToken.family_id == stored.family_id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=utc_now())
            )
            db.commit()
    _clear_refresh_cookie(response)
    response.status_code = 204
    return response


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
