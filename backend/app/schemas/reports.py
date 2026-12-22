from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ReportCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    dataset_version_id: UUID | None = None
    agent_run_id: UUID | None = None


class ReportResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    dataset_version_id: UUID | None
    agent_run_id: UUID | None
    title: str
    status: str
    executive_summary: str
    sections: list[dict[str, Any]]
    assumptions: list[str]
    limitations: list[str]
    formats_available: list[Literal["pdf", "xlsx"]]
    created_at: datetime
