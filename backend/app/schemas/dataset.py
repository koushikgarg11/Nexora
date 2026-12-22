from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class DatasetCreateMetadataRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    original_filename: str = Field(min_length=1, max_length=255)
    file_format: Literal["csv", "xlsx"]


class DatasetResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    name: str
    description: str | None
    status: Literal["uploading", "ready", "error", "deleted"]
    current_version_id: UUID | None
    version_number: int = 1
    original_filename: str = ""
    file_format: Literal["csv", "xlsx"] = "csv"
    file_size_bytes: int = 0
    row_count: int = 0
    column_count: int = 0
    quality_score: float | None = None
    created_at: datetime
    updated_at: datetime


class DatasetProfileResponse(BaseModel):
    id: UUID
    dataset_version_id: UUID
    quality_score: float
    row_count: int
    column_count: int
    duplicate_row_count: int
    missing_cell_ratio: float
    date_columns: list[dict[str, Any]]
    columns: list[dict[str, Any]]
    correlations: dict[str, Any]
    warnings: list[dict[str, Any]]
    profile_duration_ms: int
    created_at: datetime


class DatasetPreviewResponse(BaseModel):
    columns: list[str]
    rows: list[dict[str, Any]]
    total_rows: int
    limit: int
    offset: int
