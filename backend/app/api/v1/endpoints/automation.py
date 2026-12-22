from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.deps import ROLE_RANK, WorkspaceContext, get_current_user, require_workspace_role
from app.automation.executor import approve_and_execute_proposal, reject_proposal
from app.core.errors import AppError
from app.core.security import utc_now
from app.db.models import (
    ActionExecution,
    ApprovalDecision,
    AuditLog,
    AutomationProposal,
    Notification,
    User,
    WorkspaceMember,
)
from app.db.session import get_db
from app.schemas.automation import (
    ActionExecutionResponse,
    ApprovalDecisionResponse,
    ApproveProposalRequest,
    AuditLogResponse,
    NotificationResponse,
    ProposalResponse,
    RejectProposalRequest,
)
from app.schemas.common import PaginatedResponse

router = APIRouter(tags=["automation"])


def _get_authorized_proposal(
    db: Session,
    *,
    proposal_id: UUID,
    user: User,
    min_role: str = "viewer",
) -> tuple[AutomationProposal, WorkspaceMember]:
    row = db.execute(
        select(AutomationProposal, WorkspaceMember)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == AutomationProposal.workspace_id)
        .where(AutomationProposal.id == proposal_id, WorkspaceMember.user_id == user.id)
    ).first()
    if row is None:
        raise AppError(status_code=404, code="PROPOSAL_NOT_FOUND", message="Automation proposal not found.")
    proposal, membership = row
    if ROLE_RANK.get(membership.role, 0) < ROLE_RANK.get(min_role, 99):
        raise AppError(
            status_code=403,
            code="FORBIDDEN",
            message=f"Insufficient workspace role. Required: '{min_role}' or higher.",
        )
    return proposal, membership


def _to_proposal_response(db: Session, proposal: AutomationProposal) -> ProposalResponse:
    dec = db.execute(
        select(ApprovalDecision).where(ApprovalDecision.proposal_id == proposal.id)
    ).scalar_one_or_none()
    dec_resp: ApprovalDecisionResponse | None = None
    if dec is not None:
        reviewer = db.get(User, dec.reviewer_id)
        dec_resp = ApprovalDecisionResponse(
            id=dec.id,
            reviewer_name=reviewer.full_name if reviewer else "Unknown",
            decision=dec.decision,
            rationale=dec.rationale,
            decided_at=dec.decided_at,
        )
    execs = (
        db.execute(
            select(ActionExecution)
            .where(ActionExecution.proposal_id == proposal.id)
            .order_by(ActionExecution.created_at.desc())
        )
        .scalars()
        .all()
    )
    return ProposalResponse(
        id=proposal.id,
        workspace_id=proposal.workspace_id,
        agent_run_id=proposal.agent_run_id,
        title=proposal.title,
        action_type=proposal.action_type,
        payload_json=proposal.payload_json or {},
        business_reason=proposal.business_reason,
        expected_outcome=proposal.expected_outcome,
        required_permission=proposal.required_permission,
        risk_level=proposal.risk_level,
        status=proposal.status,
        expires_at=proposal.expires_at,
        idempotency_key=proposal.idempotency_key,
        decision=dec_resp,
        executions=[
            ActionExecutionResponse(
                id=e.id,
                idempotency_key=e.idempotency_key,
                status=e.status,
                attempt_count=e.attempt_count,
                max_attempts=e.max_attempts,
                result_json=e.result_json,
                error_message=e.error_message,
                completed_at=e.completed_at,
            )
            for e in execs
        ],
        created_at=proposal.created_at,
    )


@router.get("/workspaces/{workspace_id}/proposals", response_model=PaginatedResponse[ProposalResponse])
def list_proposals(
    status: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProposalResponse]:
    stmt = select(AutomationProposal).where(AutomationProposal.workspace_id == ctx.workspace.id)
    count_stmt = select(func.count(AutomationProposal.id)).where(AutomationProposal.workspace_id == ctx.workspace.id)
    if status:
        stmt = stmt.where(AutomationProposal.status == status)
        count_stmt = count_stmt.where(AutomationProposal.status == status)
    if risk_level:
        stmt = stmt.where(AutomationProposal.risk_level == risk_level)
        count_stmt = count_stmt.where(AutomationProposal.risk_level == risk_level)

    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(stmt.order_by(AutomationProposal.created_at.desc()).limit(limit).offset(offset)).scalars().all()
    return PaginatedResponse(items=[_to_proposal_response(db, r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/proposals/{proposal_id}", response_model=ProposalResponse)
def get_proposal(
    proposal_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProposalResponse:
    proposal, _ = _get_authorized_proposal(db, proposal_id=proposal_id, user=current_user, min_role="viewer")
    return _to_proposal_response(db, proposal)


@router.post("/proposals/{proposal_id}/approve", response_model=ProposalResponse)
def approve_proposal_endpoint(
    proposal_id: UUID,
    payload: ApproveProposalRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProposalResponse:
    proposal, _ = _get_authorized_proposal(db, proposal_id=proposal_id, user=current_user, min_role="approver")
    updated = approve_and_execute_proposal(
        db,
        proposal_id=proposal.id,
        workspace_id=proposal.workspace_id,
        reviewer=current_user,
        rationale=payload.rationale,
        request_id=getattr(request.state, "request_id", None),
    )
    return _to_proposal_response(db, updated)


@router.post("/proposals/{proposal_id}/reject", response_model=ProposalResponse)
def reject_proposal_endpoint(
    proposal_id: UUID,
    payload: RejectProposalRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProposalResponse:
    proposal, _ = _get_authorized_proposal(db, proposal_id=proposal_id, user=current_user, min_role="approver")
    updated = reject_proposal(
        db,
        proposal_id=proposal.id,
        workspace_id=proposal.workspace_id,
        reviewer=current_user,
        rationale=payload.rationale,
        request_id=getattr(request.state, "request_id", None),
    )
    return _to_proposal_response(db, updated)


@router.get("/proposals/{proposal_id}/executions", response_model=list[ActionExecutionResponse])
def list_proposal_executions(
    proposal_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ActionExecutionResponse]:
    proposal, _ = _get_authorized_proposal(db, proposal_id=proposal_id, user=current_user, min_role="viewer")
    execs = (
        db.execute(
            select(ActionExecution)
            .where(ActionExecution.proposal_id == proposal.id)
            .order_by(ActionExecution.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [
        ActionExecutionResponse(
            id=e.id,
            idempotency_key=e.idempotency_key,
            status=e.status,
            attempt_count=e.attempt_count,
            max_attempts=e.max_attempts,
            result_json=e.result_json,
            error_message=e.error_message,
            completed_at=e.completed_at,
        )
        for e in execs
    ]


@router.get("/workspaces/{workspace_id}/notifications", response_model=PaginatedResponse[NotificationResponse])
def list_notifications(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[NotificationResponse]:
    total = db.execute(
        select(func.count(Notification.id)).where(Notification.workspace_id == ctx.workspace.id)
    ).scalar_one()
    rows = (
        db.execute(
            select(Notification)
            .where(Notification.workspace_id == ctx.workspace.id)
            .order_by(Notification.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        items=[
            NotificationResponse(
                id=n.id, severity=n.severity, title=n.title, body=n.body, read_at=n.read_at, created_at=n.created_at
            )
            for n in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/notifications/{notification_id}/read", status_code=204)
def mark_notification_read(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    row = db.execute(
        select(Notification)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Notification.workspace_id)
        .where(Notification.id == notification_id, WorkspaceMember.user_id == current_user.id)
    ).scalar_one_or_none()
    if row is None:
        raise AppError(status_code=404, code="NOTIFICATION_NOT_FOUND", message="Notification not found.")
    row.read_at = utc_now()
    db.commit()


@router.get("/workspaces/{workspace_id}/audit-logs", response_model=PaginatedResponse[AuditLogResponse])
def list_audit_logs(
    action: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace_role("owner")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditLogResponse]:
    stmt = select(AuditLog).where(AuditLog.workspace_id == ctx.workspace.id)
    count_stmt = select(func.count(AuditLog.id)).where(AuditLog.workspace_id == ctx.workspace.id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
        count_stmt = count_stmt.where(AuditLog.action == action)
    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)).scalars().all()
    items: list[AuditLogResponse] = []
    for log in rows:
        label = log.actor_type
        if log.actor_user_id:
            u = db.get(User, log.actor_user_id)
            if u:
                label = u.full_name
        items.append(
            AuditLogResponse(
                id=log.id,
                actor_type=log.actor_type,
                actor_label=label,
                action=log.action,
                resource_type=log.resource_type,
                resource_id=log.resource_id,
                request_id=log.request_id,
                details_json=log.details_json or {},
                created_at=log.created_at,
            )
        )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)
