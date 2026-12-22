from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.forecasting import run_time_series_forecast
from app.analytics.query_plan import load_dataframe_from_sidecar
from app.api.v1.deps import WorkspaceContext, get_authorized_dataset, get_current_user, require_workspace_role
from app.core.errors import AppError
from app.db.models import DatasetVersion, ForecastRun, User, WorkspaceMember
from app.db.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.forecasting import ForecastCreateRequest, ForecastRunResponse
from app.storage.factory import get_storage_backend

router = APIRouter(tags=["forecasting"])


def _to_response(row: ForecastRun) -> ForecastRunResponse:
    assump = row.assumptions_json or {}
    return ForecastRunResponse(
        id=row.id,
        workspace_id=row.workspace_id,
        dataset_version_id=row.dataset_version_id,
        date_column=row.date_column,
        target_column=row.target_column,
        frequency=row.frequency,
        horizon=row.horizon,
        selected_model=row.selected_model,
        status=row.status,
        metrics=row.metrics_json or {},
        series=(row.forecast_json or {}).get("series", []),
        assumptions=assump.get("assumptions", []),
        limitations=assump.get("limitations", []),
        created_at=row.created_at,
    )


@router.post("/datasets/{dataset_id}/forecasts", response_model=ForecastRunResponse, status_code=201)
def create_forecast(
    dataset_id: UUID,
    payload: ForecastCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ForecastRunResponse:
    dataset, _ = get_authorized_dataset(dataset_id, min_role="editor", current_user=current_user, db=db)
    target_ver_id = payload.version_id or dataset.current_version_id
    if target_ver_id is None:
        raise AppError(status_code=404, code="DATASET_VERSION_NOT_FOUND", message="Dataset has no version.")
    version = db.get(DatasetVersion, target_ver_id)
    if version is None or version.dataset_id != dataset.id:
        raise AppError(status_code=404, code="DATASET_VERSION_NOT_FOUND", message="Dataset version not found.")

    df = load_dataframe_from_sidecar(get_storage_backend().get(version.storage_key_parquet))
    fc = run_time_series_forecast(
        df,
        date_column=payload.date_column,
        target_column=payload.target_column,
        frequency=payload.frequency,
        horizon=payload.horizon,
    )
    row = ForecastRun(
        workspace_id=dataset.workspace_id,
        dataset_version_id=version.id,
        date_column=payload.date_column,
        target_column=payload.target_column,
        frequency=payload.frequency,
        horizon=payload.horizon,
        selected_model=fc["selected_model"],
        status=fc["status"],
        metrics_json=fc["metrics"],
        forecast_json={"series": fc["series"]},
        assumptions_json={"assumptions": fc["assumptions"], "limitations": fc["limitations"]},
        created_by=current_user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_response(row)


@router.get("/workspaces/{workspace_id}/forecasts", response_model=PaginatedResponse[ForecastRunResponse])
def list_forecasts(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ForecastRunResponse]:
    total = db.execute(
        select(func.count(ForecastRun.id)).where(ForecastRun.workspace_id == ctx.workspace.id)
    ).scalar_one()
    rows = (
        db.execute(
            select(ForecastRun)
            .where(ForecastRun.workspace_id == ctx.workspace.id)
            .order_by(ForecastRun.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(items=[_to_response(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/forecasts/{forecast_id}", response_model=ForecastRunResponse)
def get_forecast(
    forecast_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ForecastRunResponse:
    row = db.execute(
        select(ForecastRun)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == ForecastRun.workspace_id)
        .where(ForecastRun.id == forecast_id, WorkspaceMember.user_id == current_user.id)
    ).scalar_one_or_none()
    if row is None:
        raise AppError(status_code=404, code="FORECAST_NOT_FOUND", message="Forecast run not found.")
    return _to_response(row)
