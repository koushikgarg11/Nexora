import re
import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.deps import WorkspaceContext, get_current_user, require_workspace_role
from app.core.errors import AppError
from app.db.models import User, Workspace, WorkspaceMember
from app.db.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.workspace import (
    WorkspaceCreateRequest,
    WorkspaceMemberAddRequest,
    WorkspaceMemberResponse,
    WorkspaceResponse,
    WorkspaceUpdateRequest,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:120] or "workspace"
    return f"{base}-{secrets.token_hex(3)}"


def _to_response(workspace: Workspace, role: str) -> WorkspaceResponse:
    return WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        industry=workspace.industry,
        description=workspace.description,
        role=role,  # type: ignore[arg-type]
        created_at=workspace.created_at,
        updated_at=workspace.updated_at,
    )


@router.get("", response_model=PaginatedResponse[WorkspaceResponse])
def list_workspaces(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[WorkspaceResponse]:
    total = db.execute(
        select(func.count(WorkspaceMember.id)).where(WorkspaceMember.user_id == current_user.id)
    ).scalar_one()

    rows = db.execute(
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == current_user.id)
        .order_by(Workspace.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = [_to_response(ws, role) for ws, role in rows]
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("", response_model=WorkspaceResponse, status_code=201)
def create_workspace(
    payload: WorkspaceCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    workspace = Workspace(
        name=payload.name.strip(),
        slug=_slugify(payload.name),
        industry=payload.industry.strip() if payload.industry else None,
        description=payload.description.strip() if payload.description else None,
        created_by=current_user.id,
    )
    db.add(workspace)
    db.flush()

    membership = WorkspaceMember(workspace_id=workspace.id, user_id=current_user.id, role="owner")
    db.add(membership)
    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=current_user.id,
        workspace_id=workspace.id,
        action="workspace.created",
        resource_type="workspace",
        resource_id=str(workspace.id),
        request_id=getattr(request.state, "request_id", None),
        details={"name": workspace.name},
    )
    db.commit()
    db.refresh(workspace)
    return _to_response(workspace, "owner")


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
def get_workspace(ctx: WorkspaceContext = Depends(require_workspace_role("viewer"))) -> WorkspaceResponse:
    return _to_response(ctx.workspace, ctx.membership.role)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
def update_workspace(
    payload: WorkspaceUpdateRequest,
    request: Request,
    ctx: WorkspaceContext = Depends(require_workspace_role("owner")),
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    if payload.name is not None:
        ctx.workspace.name = payload.name.strip()
    if payload.industry is not None:
        ctx.workspace.industry = payload.industry.strip() or None
    if payload.description is not None:
        ctx.workspace.description = payload.description.strip() or None

    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        action="workspace.updated",
        resource_type="workspace",
        resource_id=str(ctx.workspace.id),
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(ctx.workspace)
    return _to_response(ctx.workspace, ctx.membership.role)


@router.delete("/{workspace_id}", status_code=204)
def delete_workspace(
    ctx: WorkspaceContext = Depends(require_workspace_role("owner")),
    db: Session = Depends(get_db),
) -> None:
    db.delete(ctx.workspace)
    db.commit()


@router.get("/{workspace_id}/members", response_model=PaginatedResponse[WorkspaceMemberResponse])
def list_members(
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[WorkspaceMemberResponse]:
    rows = db.execute(
        select(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .where(WorkspaceMember.workspace_id == ctx.workspace.id)
        .order_by(WorkspaceMember.created_at.asc())
    ).all()
    items = [
        WorkspaceMemberResponse(
            id=m.id,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=m.role,  # type: ignore[arg-type]
            created_at=m.created_at,
        )
        for m, u in rows
    ]
    return PaginatedResponse(items=items, total=len(items), limit=len(items) or 20, offset=0)


@router.post("/{workspace_id}/members", response_model=WorkspaceMemberResponse, status_code=201)
def add_member(
    payload: WorkspaceMemberAddRequest,
    request: Request,
    ctx: WorkspaceContext = Depends(require_workspace_role("owner")),
    db: Session = Depends(get_db),
) -> WorkspaceMemberResponse:
    target_user = db.execute(select(User).where(User.email == payload.email.lower().strip())).scalar_one_or_none()
    if target_user is None:
        raise AppError(status_code=404, code="USER_NOT_FOUND", message="No user found with that email.")

    existing = db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ctx.workspace.id,
            WorkspaceMember.user_id == target_user.id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(status_code=409, code="MEMBER_EXISTS", message="User is already a member of this workspace.")

    member = WorkspaceMember(workspace_id=ctx.workspace.id, user_id=target_user.id, role=payload.role)
    db.add(member)
    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        action="workspace.member_added",
        resource_type="workspace_member",
        resource_id=str(target_user.id),
        request_id=getattr(request.state, "request_id", None),
        details={"role": payload.role, "email": target_user.email},
    )
    db.commit()
    db.refresh(member)
    return WorkspaceMemberResponse(
        id=member.id,
        user_id=target_user.id,
        email=target_user.email,
        full_name=target_user.full_name,
        role=member.role,  # type: ignore[arg-type]
        created_at=member.created_at,
    )


@router.delete("/{workspace_id}/members/{member_id}", status_code=204)
def remove_member(
    member_id: UUID,
    ctx: WorkspaceContext = Depends(require_workspace_role("owner")),
    db: Session = Depends(get_db),
) -> None:
    member = db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.id == member_id,
            WorkspaceMember.workspace_id == ctx.workspace.id,
        )
    ).scalar_one_or_none()
    if member is None:
        raise AppError(status_code=404, code="MEMBER_NOT_FOUND", message="Workspace member not found.")
    if member.role == "owner":
        owner_count = db.execute(
            select(func.count(WorkspaceMember.id)).where(
                WorkspaceMember.workspace_id == ctx.workspace.id,
                WorkspaceMember.role == "owner",
            )
        ).scalar_one()
        if owner_count <= 1:
            raise AppError(status_code=400, code="LAST_OWNER", message="Cannot remove the last workspace owner.")
    db.delete(member)
    db.commit()
