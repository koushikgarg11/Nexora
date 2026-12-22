from uuid import UUID

import pandas as pd
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.prompts import BI_INTERPRET_PROMPT, BI_QUERY_PLAN_PROMPT
from app.analytics.query_plan import QueryPlan, execute_query_plan, load_dataframe_from_sidecar
from app.api.v1.deps import WorkspaceContext, get_authorized_dataset, get_current_user, require_workspace_role
from app.core.errors import AppError
from app.db.models import AnalyticalQuery, AutomationProposal, Dataset, DatasetProfile, DatasetVersion, User
from app.db.session import get_db
from app.llm.base import LLMProviderError
from app.llm.factory import resolve_workspace_llm
from app.schemas.bi import AnalyticalQueryResponse, BIAskRequest, KpiMetricResponse, KpiSparkPoint
from app.schemas.common import PaginatedResponse
from app.storage.factory import get_storage_backend

router = APIRouter(tags=["bi"])


class _SingleQueryDraft(BaseModel):
    rationale: str = ""
    query_plan: QueryPlan


class _AnswerNarrative(BaseModel):
    answer_summary: str = Field(min_length=3, max_length=2000)


def _to_query_response(row: AnalyticalQuery) -> AnalyticalQueryResponse:
    summary = row.result_summary_json or {}
    return AnalyticalQueryResponse(
        id=row.id,
        dataset_version_id=row.dataset_version_id,
        question=row.question,
        answer_summary=summary.get("answer_summary"),
        query_plan=row.query_plan_json,
        rows=summary.get("rows", []),
        chart_spec=row.chart_spec_json,
        row_count_returned=row.row_count_returned,
        execution_ms=row.execution_ms,
        created_at=row.created_at,
    )


def _resolve_dataset_version(db: Session, dataset: Dataset, version_id: UUID | None) -> DatasetVersion:
    target = version_id or dataset.current_version_id
    if target is None:
        raise AppError(status_code=404, code="DATASET_VERSION_NOT_FOUND", message="No dataset version available.")
    version = db.execute(
        select(DatasetVersion).where(
            DatasetVersion.id == target,
            DatasetVersion.dataset_id == dataset.id,
            DatasetVersion.workspace_id == dataset.workspace_id,
        )
    ).scalar_one_or_none()
    if version is None:
        raise AppError(status_code=404, code="DATASET_VERSION_NOT_FOUND", message="Dataset version not found.")
    return version


@router.post("/datasets/{dataset_id}/query-plan", response_model=AnalyticalQueryResponse, status_code=201)
def run_direct_query_plan(
    dataset_id: UUID,
    plan: QueryPlan,
    version_id: UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticalQueryResponse:
    """Executes a validated, parameterized QueryPlan deterministically with zero raw SQL."""
    dataset, _ = get_authorized_dataset(dataset_id, min_role="viewer", current_user=current_user, db=db)
    version = _resolve_dataset_version(db, dataset, version_id)
    df = load_dataframe_from_sidecar(get_storage_backend().get(version.storage_key_parquet))
    exec_out = execute_query_plan(df, plan, dataset_version_id=str(version.id))

    aq = AnalyticalQuery(
        workspace_id=dataset.workspace_id,
        dataset_version_id=version.id,
        question=None,
        query_plan_json=plan.model_dump(),
        query_hash=exec_out["query_hash"],
        result_summary_json={"rows": exec_out["rows"], "answer_summary": None},
        chart_spec_json=exec_out["chart_spec"],
        row_count_returned=exec_out["row_count_returned"],
        execution_ms=exec_out["execution_ms"],
        created_by=current_user.id,
    )
    db.add(aq)
    db.commit()
    db.refresh(aq)
    return _to_query_response(aq)


@router.post("/workspaces/{workspace_id}/bi/ask", response_model=AnalyticalQueryResponse, status_code=201)
def ask_bi_question(
    payload: BIAskRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("editor")),
    db: Session = Depends(get_db),
) -> AnalyticalQueryResponse:
    dataset, _ = get_authorized_dataset(payload.dataset_id, min_role="viewer", current_user=ctx.user, db=db)
    if dataset.workspace_id != ctx.workspace.id:
        raise AppError(status_code=404, code="DATASET_NOT_FOUND", message="Dataset not found in workspace.")
    version = _resolve_dataset_version(db, dataset, payload.version_id)

    try:
        llm = resolve_workspace_llm(db, ctx.workspace.id)
    except LLMProviderError as exc:
        raise AppError(status_code=503, code="LLM_NOT_CONFIGURED", message=str(exc)) from exc

    schema_columns = list((version.schema_json or {}).keys())
    plan_input = {
        "question": payload.question,
        "schema_columns": schema_columns,
        "schema_types": version.schema_json or {},
        "row_count": version.row_count,
    }
    try:
        draft = llm.provider.generate_structured(
            system_prompt=BI_QUERY_PLAN_PROMPT,
            user_payload=plan_input,
            response_schema=_SingleQueryDraft,
            model=llm.model_name,
            temperature=llm.temperature,
            max_tokens=llm.max_tokens,
            timeout_seconds=llm.timeout_seconds,
        )
    except LLMProviderError as exc:
        raise AppError(status_code=502, code="LLM_PROVIDER_ERROR", message=str(exc)) from exc

    df = load_dataframe_from_sidecar(get_storage_backend().get(version.storage_key_parquet))
    exec_out = execute_query_plan(df, draft.parsed.query_plan, dataset_version_id=str(version.id))

    aq = AnalyticalQuery(
        workspace_id=ctx.workspace.id,
        dataset_version_id=version.id,
        question=payload.question.strip(),
        query_plan_json=draft.parsed.query_plan.model_dump(),
        query_hash=exec_out["query_hash"],
        result_summary_json={"rows": exec_out["rows"], "answer_summary": None},
        chart_spec_json=exec_out["chart_spec"],
        row_count_returned=exec_out["row_count_returned"],
        execution_ms=exec_out["execution_ms"],
        created_by=ctx.user.id,
    )
    db.add(aq)
    db.flush()

    try:
        narrative = llm.provider.generate_structured(
            system_prompt=BI_INTERPRET_PROMPT,
            user_payload={
                "question": payload.question,
                "analytical_results": [{"analytical_query_id": str(aq.id), "rows": exec_out["rows"]}],
            },
            response_schema=_AnswerNarrative,
            model=llm.model_name,
            temperature=llm.temperature,
            max_tokens=llm.max_tokens,
            timeout_seconds=llm.timeout_seconds,
        )
        answer_text = narrative.parsed.answer_summary
    except LLMProviderError:
        answer_text = f"Query executed deterministically ({exec_out['row_count_returned']} rows). Narrative synthesis unavailable."

    aq.result_summary_json = {"rows": exec_out["rows"], "answer_summary": answer_text}
    db.commit()
    db.refresh(aq)
    return _to_query_response(aq)


@router.get("/workspaces/{workspace_id}/queries", response_model=PaginatedResponse[AnalyticalQueryResponse])
def list_queries(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AnalyticalQueryResponse]:
    total = db.execute(
        select(func.count(AnalyticalQuery.id)).where(AnalyticalQuery.workspace_id == ctx.workspace.id)
    ).scalar_one()
    rows = (
        db.execute(
            select(AnalyticalQuery)
            .where(AnalyticalQuery.workspace_id == ctx.workspace.id)
            .order_by(AnalyticalQuery.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(items=[_to_query_response(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/workspaces/{workspace_id}/kpis", response_model=list[KpiMetricResponse])
def get_workspace_kpis(
    dataset_id: UUID | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
    db: Session = Depends(get_db),
) -> list[KpiMetricResponse]:
    """Computes real workspace KPIs from actual persisted datasets, profiles, and proposals."""
    datasets_stmt = select(Dataset).where(Dataset.workspace_id == ctx.workspace.id, Dataset.status == "ready")
    if dataset_id is not None:
        datasets_stmt = datasets_stmt.where(Dataset.id == dataset_id)
    datasets = db.execute(datasets_stmt.order_by(Dataset.created_at.desc())).scalars().all()

    pending_count = db.execute(
        select(func.count(AutomationProposal.id)).where(
            AutomationProposal.workspace_id == ctx.workspace.id,
            AutomationProposal.status == "pending_approval",
        )
    ).scalar_one()

    if not datasets:
        return []

    quality_scores: list[float] = []
    total_rows = 0
    for ds in datasets:
        if ds.current_version_id:
            ver = db.get(DatasetVersion, ds.current_version_id)
            if ver:
                total_rows += ver.row_count
                prof = db.execute(
                    select(DatasetProfile).where(DatasetProfile.dataset_version_id == ver.id)
                ).scalar_one_or_none()
                if prof:
                    quality_scores.append(float(prof.quality_score))

    avg_quality = round(sum(quality_scores) / len(quality_scores), 1) if quality_scores else 0.0
    kpis: list[KpiMetricResponse] = [
        KpiMetricResponse(
            id="kpi-datasets",
            label="Active Datasets",
            value=str(len(datasets)),
            numeric_value=float(len(datasets)),
            delta_label=f"{total_rows:,} indexed rows",
            trend="neutral",
            sparkline=[KpiSparkPoint(label=f"D{i+1}", value=float(i + 1)) for i in range(min(6, len(datasets)))],
        ),
        KpiMetricResponse(
            id="kpi-quality",
            label="Avg. Data Quality",
            value=f"{avg_quality:.1f} / 100",
            numeric_value=avg_quality,
            delta_label="deterministic score",
            trend="up" if avg_quality >= 80 else "down" if avg_quality < 60 else "neutral",
            sparkline=[KpiSparkPoint(label=f"D{i+1}", value=round(q, 1)) for i, q in enumerate(quality_scores[:6])],
        ),
        KpiMetricResponse(
            id="kpi-approvals",
            label="Pending Approvals",
            value=str(pending_count),
            numeric_value=float(pending_count),
            delta_label="awaiting human review",
            trend="neutral",
        ),
    ]

    # Derive live revenue total from latest dataset if it contains a 'revenue' numeric column
    latest = datasets[0]
    if latest.current_version_id:
        ver = db.get(DatasetVersion, latest.current_version_id)
        if ver and ver.storage_key_parquet and (ver.schema_json or {}).get("revenue") == "numeric":
            df = load_dataframe_from_sidecar(get_storage_backend().get(ver.storage_key_parquet))
            total_rev = float(pd.to_numeric(df["revenue"], errors="coerce").sum())
            kpis.insert(
                0,
                KpiMetricResponse(
                    id="kpi-revenue",
                    label="Total Revenue",
                    value=f"${total_rev:,.2f}",
                    numeric_value=round(total_rev, 2),
                    delta_label=latest.name,
                    trend="up",
                ),
            )

    return kpis
