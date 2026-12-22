from decimal import Decimal
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.profiler import build_parquet_bytes, profile_dataframe, read_parquet_preview
from app.analytics.validator import validate_and_parse_upload
from app.api.v1.deps import WorkspaceContext, get_authorized_dataset, get_current_user, require_workspace_role
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Dataset, DatasetProfile, DatasetVersion, User
from app.db.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.dataset import (
    DatasetCreateMetadataRequest,
    DatasetPreviewResponse,
    DatasetProfileResponse,
    DatasetResponse,
)
from app.services.audit import record_audit_event
from app.storage.factory import get_storage_backend

router = APIRouter(tags=["datasets"])


def _to_dataset_response(db: Session, dataset: Dataset) -> DatasetResponse:
    version: DatasetVersion | None = None
    quality_score: float | None = None
    if dataset.current_version_id is not None:
        version = db.get(DatasetVersion, dataset.current_version_id)
        if version is not None:
            prof = db.execute(
                select(DatasetProfile).where(DatasetProfile.dataset_version_id == version.id)
            ).scalar_one_or_none()
            if prof is not None:
                quality_score = float(prof.quality_score)
    return DatasetResponse(
        id=dataset.id,
        workspace_id=dataset.workspace_id,
        name=dataset.name,
        description=dataset.description,
        status=dataset.status,  # type: ignore[arg-type]
        current_version_id=dataset.current_version_id,
        version_number=version.version_number if version else 1,
        original_filename=version.original_filename if version else "",
        file_format=version.file_format if version else "csv",  # type: ignore[arg-type]
        file_size_bytes=version.file_size_bytes if version else 0,
        row_count=version.row_count if version else 0,
        column_count=version.column_count if version else 0,
        quality_score=quality_score,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
    )


def _resolve_version(db: Session, dataset: Dataset, version_id: UUID | None) -> DatasetVersion:
    target_id = version_id or dataset.current_version_id
    if target_id is None:
        raise AppError(status_code=404, code="DATASET_VERSION_NOT_FOUND", message="No dataset version available.")
    version = db.execute(
        select(DatasetVersion).where(
            DatasetVersion.id == target_id,
            DatasetVersion.dataset_id == dataset.id,
            DatasetVersion.workspace_id == dataset.workspace_id,
        )
    ).scalar_one_or_none()
    if version is None:
        raise AppError(status_code=404, code="DATASET_VERSION_NOT_FOUND", message="Dataset version not found.")
    return version


@router.get("/workspaces/{workspace_id}/datasets", response_model=PaginatedResponse[DatasetResponse])
def list_datasets(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace_role("viewer")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DatasetResponse]:
    total = db.execute(
        select(func.count(Dataset.id)).where(
            Dataset.workspace_id == ctx.workspace.id,
            Dataset.status != "deleted",
        )
    ).scalar_one()
    datasets = (
        db.execute(
            select(Dataset)
            .where(Dataset.workspace_id == ctx.workspace.id, Dataset.status != "deleted")
            .order_by(Dataset.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    items = [_to_dataset_response(db, ds) for ds in datasets]
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("/workspaces/{workspace_id}/datasets", response_model=DatasetResponse, status_code=201)
def create_dataset_metadata(
    payload: DatasetCreateMetadataRequest,
    request: Request,
    ctx: WorkspaceContext = Depends(require_workspace_role("editor")),
    db: Session = Depends(get_db),
) -> DatasetResponse:
    dataset = Dataset(
        workspace_id=ctx.workspace.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        status="uploading",
        created_by=ctx.user.id,
    )
    db.add(dataset)
    db.flush()

    version = DatasetVersion(
        dataset_id=dataset.id,
        workspace_id=ctx.workspace.id,
        version_number=1,
        original_filename=payload.original_filename.strip(),
        file_format=payload.file_format,
        file_size_bytes=0,
        checksum_sha256="0" * 64,
        row_count=0,
        column_count=0,
        storage_key_raw="",
        storage_key_parquet="",
        schema_json={},
        uploaded_by=ctx.user.id,
    )
    db.add(version)
    db.flush()
    dataset.current_version_id = version.id

    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        action="dataset.metadata_created",
        resource_type="dataset",
        resource_id=str(dataset.id),
        request_id=getattr(request.state, "request_id", None),
        details={"file_format": payload.file_format, "original_filename": payload.original_filename},
    )
    db.commit()
    db.refresh(dataset)
    return _to_dataset_response(db, dataset)


@router.post("/workspaces/{workspace_id}/datasets/upload", response_model=DatasetResponse, status_code=201)
async def upload_dataset(
    request: Request,
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    description: str | None = Form(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_role("editor")),
    db: Session = Depends(get_db),
) -> DatasetResponse:
    settings = get_settings()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024

    # Stream-read with hard byte cap (+1 byte to detect oversize cleanly).
    chunks: list[bytes] = []
    total_read = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > max_bytes:
            raise AppError(
                status_code=413,
                code="FILE_TOO_LARGE",
                message=f"File exceeds the maximum allowed size of {settings.max_upload_size_mb} MB.",
            )
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)

    validated = validate_and_parse_upload(
        filename=file.filename or "dataset.csv",
        raw_bytes=raw_bytes,
        max_size_mb=settings.max_upload_size_mb,
        max_rows=settings.max_upload_rows,
        max_columns=settings.max_upload_columns,
    )

    parquet_bytes, schema_map = build_parquet_bytes(validated.dataframe)
    profile = profile_dataframe(validated.dataframe)

    display_name = (name.strip() if name and name.strip() else Path(validated.safe_filename).stem)[:200]
    dataset = Dataset(
        workspace_id=ctx.workspace.id,
        name=display_name,
        description=description.strip() if description else None,
        status="ready",
        created_by=ctx.user.id,
    )
    db.add(dataset)
    db.flush()

    version = DatasetVersion(
        dataset_id=dataset.id,
        workspace_id=ctx.workspace.id,
        version_number=1,
        original_filename=validated.safe_filename,
        file_format=validated.file_format,
        file_size_bytes=validated.size_bytes,
        checksum_sha256=validated.checksum_sha256,
        row_count=profile["row_count"],
        column_count=profile["column_count"],
        storage_key_raw="",
        storage_key_parquet="",
        schema_json=schema_map,
        uploaded_by=ctx.user.id,
    )
    db.add(version)
    db.flush()

    storage_key_raw = f"datasets/{ctx.workspace.id}/{dataset.id}/{version.id}/raw.{validated.file_format}"
    storage_key_parquet = f"datasets/{ctx.workspace.id}/{dataset.id}/{version.id}/data.parquet"

    storage = get_storage_backend()
    content_type = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if validated.file_format == "xlsx"
        else "text/csv"
    )
    storage.put(storage_key_raw, raw_bytes, content_type=content_type)
    storage.put(storage_key_parquet, parquet_bytes, content_type="application/octet-stream")

    version.storage_key_raw = storage_key_raw
    version.storage_key_parquet = storage_key_parquet
    dataset.current_version_id = version.id

    profile_row = DatasetProfile(
        dataset_version_id=version.id,
        workspace_id=ctx.workspace.id,
        quality_score=Decimal(str(profile["quality_score"])),
        duplicate_row_count=profile["duplicate_row_count"],
        missing_cell_ratio=Decimal(str(profile["missing_cell_ratio"])),
        date_columns_json=profile["date_columns"],
        columns_json=profile["columns"],
        correlations_json=profile["correlations"],
        warnings_json=profile["warnings"],
        profile_duration_ms=profile["profile_duration_ms"],
    )
    db.add(profile_row)

    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        action="dataset.uploaded",
        resource_type="dataset",
        resource_id=str(dataset.id),
        request_id=getattr(request.state, "request_id", None),
        details={
            "file_format": validated.file_format,
            "row_count": profile["row_count"],
            "column_count": profile["column_count"],
            "quality_score": profile["quality_score"],
            "checksum_sha256": validated.checksum_sha256,
        },
    )
    db.commit()
    db.refresh(dataset)
    return _to_dataset_response(db, dataset)


@router.get("/datasets/{dataset_id}", response_model=DatasetResponse)
def get_dataset(
    dataset_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetResponse:
    dataset, _ = get_authorized_dataset(dataset_id, min_role="viewer", current_user=current_user, db=db)
    return _to_dataset_response(db, dataset)


@router.get("/datasets/{dataset_id}/profile", response_model=DatasetProfileResponse)
def get_dataset_profile(
    dataset_id: UUID,
    version_id: UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetProfileResponse:
    dataset, _ = get_authorized_dataset(dataset_id, min_role="viewer", current_user=current_user, db=db)
    version = _resolve_version(db, dataset, version_id)
    prof = db.execute(
        select(DatasetProfile).where(DatasetProfile.dataset_version_id == version.id)
    ).scalar_one_or_none()
    if prof is None:
        raise AppError(status_code=404, code="PROFILE_NOT_FOUND", message="Dataset profile not yet generated.")
    return DatasetProfileResponse(
        id=prof.id,
        dataset_version_id=prof.dataset_version_id,
        quality_score=float(prof.quality_score),
        row_count=version.row_count,
        column_count=version.column_count,
        duplicate_row_count=prof.duplicate_row_count,
        missing_cell_ratio=float(prof.missing_cell_ratio),
        date_columns=prof.date_columns_json,
        columns=prof.columns_json,
        correlations=prof.correlations_json,
        warnings=prof.warnings_json,
        profile_duration_ms=prof.profile_duration_ms,
        created_at=prof.created_at,
    )


@router.get("/datasets/{dataset_id}/preview", response_model=DatasetPreviewResponse)
def get_dataset_preview(
    dataset_id: UUID,
    version_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetPreviewResponse:
    dataset, _ = get_authorized_dataset(dataset_id, min_role="viewer", current_user=current_user, db=db)
    version = _resolve_version(db, dataset, version_id)
    if not version.storage_key_parquet:
        raise AppError(status_code=404, code="PREVIEW_UNAVAILABLE", message="No Parquet data stored for this version.")
    parquet_bytes = get_storage_backend().get(version.storage_key_parquet)
    preview = read_parquet_preview(parquet_bytes, limit=limit, offset=offset)
    return DatasetPreviewResponse(**preview)


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(
    dataset_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    dataset, _ = get_authorized_dataset(dataset_id, min_role="editor", current_user=current_user, db=db)
    versions = db.execute(select(DatasetVersion).where(DatasetVersion.dataset_id == dataset.id)).scalars().all()
    storage = get_storage_backend()
    for version in versions:
        storage.delete(version.storage_key_raw)
        storage.delete(version.storage_key_parquet)

    dataset.status = "deleted"
    record_audit_event(
        db,
        actor_type="user",
        actor_user_id=current_user.id,
        workspace_id=dataset.workspace_id,
        action="dataset.deleted",
        resource_type="dataset",
        resource_id=str(dataset.id),
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
