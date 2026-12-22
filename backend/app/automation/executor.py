"""Phase 8 Human-in-the-Loop transactional approval gate & idempotent allowlisted executor."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.automation.registry import ALLOWLISTED_ACTIONS
from app.core.errors import AppError
from app.core.security import utc_now
from app.db.models import (
    ActionExecution,
    ApprovalDecision,
    AutomationProposal,
    DatasetProfile,
    Notification,
    User,
)
from app.services.audit import record_audit_event


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _execute_allowlisted_handler(
    db: Session,
    *,
    proposal: AutomationProposal,
    actor_user_id: UUID,
) -> dict:
    action_type = proposal.action_type
    payload = proposal.payload_json or {}

    if action_type == "internal.create_notification":
        notif = Notification(
            workspace_id=proposal.workspace_id,
            user_id=None,
            severity=str(payload.get("severity", "info")),
            title=str(payload.get("title", proposal.title))[:200],
            body=str(payload.get("body", proposal.business_reason))[:2000],
            metadata_json={"proposal_id": str(proposal.id), "related_entity_id": payload.get("related_entity_id")},
        )
        db.add(notif)
        db.flush()
        return {"notification_id": str(notif.id), "severity": notif.severity}

    if action_type == "internal.flag_dataset_issue":
        ds_ver_id = payload.get("dataset_version_id")
        if ds_ver_id:
            try:
                ver_uuid = UUID(str(ds_ver_id))
                prof = db.execute(
                    select(DatasetProfile).where(
                        DatasetProfile.dataset_version_id == ver_uuid,
                        DatasetProfile.workspace_id == proposal.workspace_id,
                    )
                ).scalar_one_or_none()
                if prof is not None:
                    updated_warnings = list(prof.warnings_json or [])
                    updated_warnings.append(
                        {
                            "severity": str(payload.get("severity", "warning")),
                            "column": payload.get("column_name"),
                            "message": f"[Flagged via approved proposal {proposal.id}] {payload.get('note', '')}",
                        }
                    )
                    prof.warnings_json = updated_warnings
                    db.flush()
                    return {"profile_id": str(prof.id), "flagged": True}
            except ValueError:
                pass
        return {"flagged": False, "reason": "Matching dataset_version profile not found in workspace."}

    if action_type == "internal.generate_report":
        # Lazy import avoids circular imports with Phase 9 reporting service
        from app.reporting.builder import create_and_export_report

        ds_ver_uuid = UUID(str(payload["dataset_version_id"])) if payload.get("dataset_version_id") else None
        run_uuid = UUID(str(payload["agent_run_id"])) if payload.get("agent_run_id") else proposal.agent_run_id
        report = create_and_export_report(
            db,
            workspace_id=proposal.workspace_id,
            created_by=actor_user_id,
            title=str(payload.get("title", proposal.title))[:240],
            dataset_version_id=ds_ver_uuid,
            agent_run_id=run_uuid,
        )
        return {"report_id": str(report.id), "status": report.status}

    raise AppError(
        status_code=400,
        code="ACTION_NOT_ALLOWLISTED",
        message=f"Action '{action_type}' is not in the allowlisted handler registry.",
    )


def approve_and_execute_proposal(
    db: Session,
    *,
    proposal_id: UUID,
    workspace_id: UUID,
    reviewer: User,
    rationale: str | None = None,
    request_id: str | None = None,
) -> AutomationProposal:
    stmt = (
        select(AutomationProposal)
        .where(AutomationProposal.id == proposal_id, AutomationProposal.workspace_id == workspace_id)
        .with_for_update()
    )
    proposal = db.execute(stmt).scalar_one_or_none()
    if proposal is None:
        raise AppError(status_code=404, code="PROPOSAL_NOT_FOUND", message="Automation proposal not found.")

    if proposal.action_type not in ALLOWLISTED_ACTIONS:
        raise AppError(
            status_code=400,
            code="ACTION_NOT_ALLOWLISTED",
            message=f"Action '{proposal.action_type}' cannot be approved or executed.",
        )

    if proposal.status != "pending_approval":
        raise AppError(
            status_code=409,
            code="PROPOSAL_ALREADY_DECIDED",
            message=f"Proposal is already '{proposal.status}' and cannot be approved again.",
        )

    if _ensure_utc(proposal.expires_at) <= utc_now():
        proposal.status = "expired"
        record_audit_event(
            db,
            actor_type="system",
            workspace_id=workspace_id,
            action="proposal.expired",
            resource_type="automation_proposal",
            resource_id=str(proposal.id),
            request_id=request_id,
        )
        db.commit()
        raise AppError(
            status_code=400,
            code="PROPOSAL_EXPIRED",
            message="This automation proposal expired and can no longer be approved.",
        )

    decision = ApprovalDecision(
        proposal_id=proposal.id,
        workspace_id=workspace_id,
        reviewer_id=reviewer.id,
        decision="approved",
        rationale=rationale.strip() if rationale else None,
        decided_at=utc_now(),
    )
    db.add(decision)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status_code=409,
            code="DUPLICATE_DECISION",
            message="A decision has already been recorded for this proposal.",
        ) from exc

    proposal.status = "approved"
    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=reviewer.id,
        workspace_id=workspace_id,
        action="proposal.approved",
        resource_type="automation_proposal",
        resource_id=str(proposal.id),
        request_id=request_id,
        details={"idempotency_key": proposal.idempotency_key, "rationale": decision.rationale},
    )

    execution = ActionExecution(
        proposal_id=proposal.id,
        approval_decision_id=decision.id,
        workspace_id=workspace_id,
        idempotency_key=proposal.idempotency_key,
        status="running",
        attempt_count=1,
        max_attempts=3,
        started_at=utc_now(),
    )
    db.add(execution)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status_code=409,
            code="DUPLICATE_EXECUTION",
            message="An execution for this idempotency key already exists.",
        ) from exc

    # Verify DB approval record exists right before executing allowlisted handler.
    verified_decision = db.execute(
        select(ApprovalDecision).where(
            ApprovalDecision.proposal_id == proposal.id,
            ApprovalDecision.decision == "approved",
        )
    ).scalar_one_or_none()
    if verified_decision is None:
        raise AppError(status_code=403, code="APPROVAL_REQUIRED", message="Verified DB approval required.")

    try:
        result = _execute_allowlisted_handler(db, proposal=proposal, actor_user_id=reviewer.id)
        execution.status = "succeeded"
        execution.result_json = result
        execution.completed_at = utc_now()
        proposal.status = "executed"
        record_audit_event(
            db,
            actor_type="system",
            actor_user_id=reviewer.id,
            workspace_id=workspace_id,
            action="execution.succeeded",
            resource_type="action_execution",
            resource_id=str(execution.id),
            request_id=request_id,
            details={"proposal_id": str(proposal.id), "result": result},
        )
    except Exception as exc:
        execution.status = "failed"
        execution.error_message = str(exc)[:1000]
        execution.completed_at = utc_now()
        proposal.status = "failed"
        record_audit_event(
            db,
            actor_type="system",
            actor_user_id=reviewer.id,
            workspace_id=workspace_id,
            action="execution.failed",
            resource_type="action_execution",
            resource_id=str(execution.id),
            request_id=request_id,
            details={"proposal_id": str(proposal.id), "error": str(exc)[:300]},
        )

    db.commit()
    db.refresh(proposal)
    return proposal


def reject_proposal(
    db: Session,
    *,
    proposal_id: UUID,
    workspace_id: UUID,
    reviewer: User,
    rationale: str,
    request_id: str | None = None,
) -> AutomationProposal:
    stmt = (
        select(AutomationProposal)
        .where(AutomationProposal.id == proposal_id, AutomationProposal.workspace_id == workspace_id)
        .with_for_update()
    )
    proposal = db.execute(stmt).scalar_one_or_none()
    if proposal is None:
        raise AppError(status_code=404, code="PROPOSAL_NOT_FOUND", message="Automation proposal not found.")
    if proposal.status != "pending_approval":
        raise AppError(
            status_code=409,
            code="PROPOSAL_ALREADY_DECIDED",
            message=f"Proposal is already '{proposal.status}'.",
        )

    decision = ApprovalDecision(
        proposal_id=proposal.id,
        workspace_id=workspace_id,
        reviewer_id=reviewer.id,
        decision="rejected",
        rationale=rationale.strip(),
        decided_at=utc_now(),
    )
    db.add(decision)
    proposal.status = "rejected"
    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=reviewer.id,
        workspace_id=workspace_id,
        action="proposal.rejected",
        resource_type="automation_proposal",
        resource_id=str(proposal.id),
        request_id=request_id,
        details={"rationale": decision.rationale},
    )
    db.commit()
    db.refresh(proposal)
    return proposal
