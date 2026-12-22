from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.deps import WorkspaceContext, get_current_user, require_workspace_role
from app.core.errors import AppError
from app.db.models import Report, User, WorkspaceMember
from app.db.session import get_db
from app.reporting.builder import create_and_export_report
from app.schemas.common import PaginatedResponse
from app.schemas.reports import ReportCreateRequest, ReportResponse
from app.services.audit import record_audit_event
from app.storage.factory import get_storage_backend

router = APIRouter(tags=["reports"])


def _to_report_response(row: Report) -> ReportResponse:
    doc = row.report_json or {}
    formats: list[Literal["pdf", "xlsx"]] = []
    if row.storage_key_pdf:
        formats.append("pdf")
    if row.storage_key_xlsx:
        formats.append("xlsx")
    return ReportResponse(
        id=row.id,
        workspace_id=row.workspace_id,
        dataset_version_id=row.dataset_version_id,
        agent_run_id=row.agent_run_id,
        title=row.title,
        status=row.status,
        executive_summary=doc.get("executive_summary", ""),
        sections=doc.get("sections", []),
        assumptions=doc.get("assumptions", []),
        limitations=doc.get("limitations", []),
        formats_available=formats,
        created_at=row.created_at,
    )


def _get_authorized_report(db: Session, *, report_id: UUID, user: User) -> Report:
    row = db.execute(
        select(Report)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Report.workspace_id)
        .where(Report.id == report_id, WorkspaceMember.user_id == user.id)
    ).scalar_one_or_none()
    if row is None:
        raise AppError(status_code=404, code="REPORT_NOT_FOUND", message="Report not found.")
    return row


@router.post("/workspaces/{workspace_id}/reports", response_model=ReportResponse, status_code=201)
def create_report(
    payload: ReportCreateRequest,
    request: Request,
    ctx: WorkspaceContext = Depends(require_workspace_role("editor")),
    db: Session = Depends(get_db),
) -> ReportResponse:
    report = create_and_export_report(
        db,
        workspace_id=ctx.workspace.id,
        created_by=ctx.user.id,
        title=payload.title,
        dataset_version_id=payload.dataset_version_id,
        agent_run_id=payload.agent_run_id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(report)
    return _to_report_response(report)


@router.get("/workspaces/{workspace_id}/reports", response_model=PaginatedResponse[ReportResponse])
def list_reports(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ReportResponse]:
    total = db.execute(select(func.count(Report.id)).where(Report.workspace_id == ctx.workspace.id)).scalar_one()
    rows = (
        db.execute(
            select(Report)
            .where(Report.workspace_id == ctx.workspace.id)
            .order_by(Report.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(items=[_to_report_response(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/reports/{report_id}", response_model=ReportResponse)
def get_report(
    report_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportResponse:
    return _to_report_response(_get_authorized_report(db, report_id=report_id, user=current_user))


@router.get("/reports/{report_id}/download")
def download_report(
    report_id: UUID,
    request: Request,
    format: Literal["pdf", "xlsx"] = Query(default="pdf"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    report = _get_authorized_report(db, report_id=report_id, user=current_user)
    key = report.storage_key_pdf if format == "pdf" else report.storage_key_xlsx
    if not key:
        raise AppError(status_code=404, code="FORMAT_NOT_AVAILABLE", message=f"Report {format} export unavailable.")
    content = get_storage_backend().get(key)
    media_type = (
        "application/pdf"
        if format == "pdf"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=current_user.id,
        workspace_id=report.workspace_id,
        action="report.downloaded",
        resource_type="report",
        resource_id=str(report.id),
        request_id=getattr(request.state, "request_id", None),
        details={"format": format},
    )
    db.commit()
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="nexora-report-{report.id}.{format}"'},
    )
