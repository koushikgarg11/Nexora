from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import decode_access_token
from app.db.models import Dataset, User, Workspace, WorkspaceMember
from app.db.session import get_db

_bearer_scheme = HTTPBearer(auto_error=False)

ROLE_RANK: dict[str, int] = {
    "viewer": 1,
    "approver": 2,
    "editor": 3,
    "owner": 4,
}


@dataclass(frozen=True)
class WorkspaceContext:
    workspace: Workspace
    membership: WorkspaceMember
    user: User


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(status_code=401, code="UNAUTHENTICATED", message="Authentication required.")

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = UUID(str(payload["sub"]))
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise AppError(status_code=401, code="INVALID_TOKEN", message="Invalid or expired access token.") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(status_code=401, code="USER_INACTIVE", message="User account not found or inactive.")
    return user


def _check_role(actual_role: str, min_role: str) -> None:
    if ROLE_RANK.get(actual_role, 0) < ROLE_RANK.get(min_role, 99):
        raise AppError(
            status_code=403,
            code="FORBIDDEN",
            message=f"Insufficient workspace role. Required: '{min_role}' or higher.",
        )


def require_workspace_role(min_role: str = "viewer") -> Callable[..., WorkspaceContext]:
    """Server-side tenant isolation & RBAC dependency for workspace-scoped routes."""

    def _dependency(
        workspace_id: UUID,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> WorkspaceContext:
        stmt = (
            select(Workspace, WorkspaceMember)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(Workspace.id == workspace_id, WorkspaceMember.user_id == current_user.id)
        )
        row = db.execute(stmt).first()
        if row is None:
            # Return 404 to avoid leaking existence of other tenants' workspaces.
            raise AppError(status_code=404, code="WORKSPACE_NOT_FOUND", message="Workspace not found.")
        workspace, membership = row
        _check_role(membership.role, min_role)
        return WorkspaceContext(workspace=workspace, membership=membership, user=current_user)

    return _dependency


def get_authorized_dataset(
    dataset_id: UUID,
    min_role: str = "viewer",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> tuple[Dataset, WorkspaceMember]:
    stmt = (
        select(Dataset, WorkspaceMember)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Dataset.workspace_id)
        .where(
            Dataset.id == dataset_id,
            Dataset.status != "deleted",
            WorkspaceMember.user_id == current_user.id,
        )
    )
    row = db.execute(stmt).first()
    if row is None:
        raise AppError(status_code=404, code="DATASET_NOT_FOUND", message="Dataset not found.")
    dataset, membership = row
    _check_role(membership.role, min_role)
    return dataset, membership
