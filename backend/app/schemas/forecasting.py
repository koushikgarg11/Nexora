from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ForecastCreateRequest(BaseModel):
    version_id: UUID | None = None
    date_column: str = Field(min_length=1, max_length=160)
    target_column: str = Field(min_length=1, max_length=160)
    frequency: Literal["D", "W", "M", "Q", "Y"] = "M"
    horizon: int = Field(default=4, ge=1, le=24)


class ForecastRunResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    dataset_version_id: UUID
    date_column: str
    target_column: str
    frequency: str
    horizon: int
    selected_model: str
    status: str
    metrics: dict[str, Any]
    series: list[dict[str, Any]]
    assumptions: list[str]
    limitations: list[str]
    created_at: datetime
