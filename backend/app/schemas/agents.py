from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class AgentRunCreateRequest(BaseModel):
    objective: str = Field(min_length=5, max_length=4000)
    dataset_id: UUID | None = None
    version_id: UUID | None = None
    requested_agents: list[str] = Field(default_factory=list)


class AgentStepResponse(BaseModel):
    id: UUID
    agent_run_id: UUID
    agent_name: str
    step_order: int
    status: str
    input_json: dict[str, Any]
    output_json: dict[str, Any] | None
    input_tokens: int
    output_tokens: int
    latency_ms: int | None
    error_detail: str | None
    started_at: datetime
    completed_at: datetime | None


class AgentRunResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    dataset_version_id: UUID | None
    objective: str
    status: str
    provider_used: str | None
    model_used: str | None
    selected_agents: list[str]
    final_summary: str | None = None
    key_findings: list[dict[str, Any]] = Field(default_factory=list)
    chart_spec: dict[str, Any] | None = None
    analytical_query_ids: list[str] = Field(default_factory=list)
    forecast_run_ids: list[str] = Field(default_factory=list)
    research_source_ids: list[str] = Field(default_factory=list)
    proposal_ids: list[str] = Field(default_factory=list)
    total_input_tokens: int
    total_output_tokens: int
    estimated_cost_usd: float
    steps: list[AgentStepResponse] = Field(default_factory=list)
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
