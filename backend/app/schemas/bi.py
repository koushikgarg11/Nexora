from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.analytics.query_plan import QueryPlan


class BIAskRequest(BaseModel):
    dataset_id: UUID
    version_id: UUID | None = None
    question: str = Field(min_length=3, max_length=1500)


class AnalyticalQueryResponse(BaseModel):
    id: UUID
    dataset_version_id: UUID
    question: str | None = None
    answer_summary: str | None = None
    query_plan: dict[str, Any]
    rows: list[dict[str, Any]]
    chart_spec: dict[str, Any] | None = None
    row_count_returned: int
    execution_ms: int
    created_at: datetime


class KpiSparkPoint(BaseModel):
    label: str
    value: float


class KpiMetricResponse(BaseModel):
    id: str
    label: str
    value: str
    numeric_value: float
    delta_pct: float | None = None
    delta_label: str
    trend: Literal["up", "down", "neutral"]
    sparkline: list[KpiSparkPoint] = Field(default_factory=list)
    analytical_query_id: str | None = None
