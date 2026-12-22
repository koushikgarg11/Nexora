from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.advanced_agents import automation_node, business_research_node, forecasting_node, reporting_node
from app.agents.graph import run_core_agent_graph
from app.api.v1.deps import WorkspaceContext, get_authorized_dataset, get_current_user, require_workspace_role
from app.core.errors import AppError
from app.db.models import AgentRun, AgentStep, DatasetVersion, User, WorkspaceMember
from app.db.session import get_db
from app.llm.base import LLMProviderError
from app.llm.factory import resolve_workspace_llm
from app.schemas.agents import AgentRunCreateRequest, AgentRunResponse, AgentStepResponse
from app.schemas.common import PaginatedResponse

router = APIRouter(tags=["agents"])


def _to_run_response(db: Session, run: AgentRun) -> AgentRunResponse:
    steps = (
        db.execute(
            select(AgentStep).where(AgentStep.agent_run_id == run.id).order_by(AgentStep.step_order.asc())
        )
        .scalars()
        .all()
    )
    out = run.final_output_json or {}
    return AgentRunResponse(
        id=run.id,
        workspace_id=run.workspace_id,
        dataset_version_id=run.dataset_version_id,
        objective=run.objective,
        status=run.status,
        provider_used=run.provider_used,
        model_used=run.model_used,
        selected_agents=run.selected_agents_json or [],
        final_summary=out.get("final_summary"),
        key_findings=out.get("key_findings", []),
        chart_spec=out.get("chart_spec"),
        analytical_query_ids=out.get("analytical_query_ids", []),
        forecast_run_ids=out.get("forecast_run_ids", []),
        research_source_ids=out.get("research_source_ids", []),
        proposal_ids=out.get("proposal_ids", []),
        total_input_tokens=run.total_input_tokens,
        total_output_tokens=run.total_output_tokens,
        estimated_cost_usd=float(run.estimated_cost_usd),
        steps=[
            AgentStepResponse(
                id=s.id,
                agent_run_id=s.agent_run_id,
                agent_name=s.agent_name,
                step_order=s.step_order,
                status=s.status,
                input_json=s.input_json,
                output_json=s.output_json,
                input_tokens=s.input_tokens,
                output_tokens=s.output_tokens,
                latency_ms=s.latency_ms,
                error_detail=s.error_detail,
                started_at=s.started_at,
                completed_at=s.completed_at,
            )
            for s in steps
        ],
        error_message=run.error_message,
        started_at=run.started_at,
        completed_at=run.completed_at,
        created_at=run.created_at,
    )


@router.post("/workspaces/{workspace_id}/runs", response_model=AgentRunResponse, status_code=201)
def create_agent_run(
    payload: AgentRunCreateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("editor")),
    db: Session = Depends(get_db),
) -> AgentRunResponse:
    dataset_version: DatasetVersion | None = None
    if payload.dataset_id is not None:
        dataset, _ = get_authorized_dataset(
            payload.dataset_id, min_role="viewer", current_user=ctx.user, db=db
        )
        if dataset.workspace_id != ctx.workspace.id:
            raise AppError(status_code=404, code="DATASET_NOT_FOUND", message="Dataset not found in workspace.")
        target_ver_id = payload.version_id or dataset.current_version_id
        if target_ver_id is not None:
            dataset_version = db.get(DatasetVersion, target_ver_id)

    try:
        resolved_llm = resolve_workspace_llm(db, ctx.workspace.id)
    except LLMProviderError as exc:
        raise AppError(status_code=503, code="LLM_NOT_CONFIGURED", message=str(exc)) from exc

    run = AgentRun(
        workspace_id=ctx.workspace.id,
        dataset_version_id=dataset_version.id if dataset_version else None,
        objective=payload.objective.strip(),
        status="queued",
        created_by=ctx.user.id,
    )
    db.add(run)
    db.flush()

    run_core_agent_graph(
        db,
        run=run,
        llm=resolved_llm,
        dataset_version=dataset_version,
        requested_agents=payload.requested_agents,
        extra_nodes={
            "forecasting": forecasting_node,
            "business_research": business_research_node,
            "automation": automation_node,
            "reporting": reporting_node,
        },
    )
    return _to_run_response(db, run)


@router.get("/workspaces/{workspace_id}/runs", response_model=PaginatedResponse[AgentRunResponse])
def list_agent_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AgentRunResponse]:
    total = db.execute(
        select(func.count(AgentRun.id)).where(AgentRun.workspace_id == ctx.workspace.id)
    ).scalar_one()
    runs = (
        db.execute(
            select(AgentRun)
            .where(AgentRun.workspace_id == ctx.workspace.id)
            .order_by(AgentRun.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    items = [_to_run_response(db, r) for r in runs]
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/runs/{run_id}", response_model=AgentRunResponse)
def get_agent_run(
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentRunResponse:
    row = db.execute(
        select(AgentRun)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == AgentRun.workspace_id)
        .where(AgentRun.id == run_id, WorkspaceMember.user_id == current_user.id)
    ).scalar_one_or_none()
    if row is None:
        raise AppError(status_code=404, code="AGENT_RUN_NOT_FOUND", message="Agent run not found.")
    return _to_run_response(db, row)
