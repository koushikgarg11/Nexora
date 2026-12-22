from typing import Any, Literal
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models import AuditLog


def record_audit_event(
    db: Session,
    *,
    actor_type: Literal["user", "agent", "system"],
    action: str,
    resource_type: str,
    workspace_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    resource_id: str | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        workspace_id=workspace_id,
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        request_id=request_id,
        ip_address=ip_address,
        details_json=details or {},
    )
    db.add(entry)
    return entry
