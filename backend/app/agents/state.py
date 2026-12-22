"""Canonical LangGraph state & strict Pydantic agent I/O schemas matching docs/05."""
from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field

from app.analytics.query_plan import QueryPlan

AgentSlug = Literal[
    "orchestrator",
    "data_analyst",
    "bi_analyst",
    "forecasting",
    "business_research",
    "automation",
    "reporting",
]


class NexoraState(TypedDict, total=False):
    run_id: str
    workspace_id: str
    dataset_id: str | None
    dataset_version_id: str | None
    user_id: str
    objective: str
    requested_agents: list[str]
    execution_plan: list[str]
    schema_columns: list[str]
    dataset_profile_summary: dict[str, Any] | None
    analytical_query_ids: list[str]
    agent_outputs: dict[str, dict[str, Any]]
    chart_spec: dict[str, Any] | None
    research_source_ids: list[str]
    forecast_run_ids: list[str]
    proposal_ids: list[str]
    report_id: str | None
    errors: list[dict[str, Any]]
    status: str


class OrchestratorPlanOutput(BaseModel):
    intent: str = Field(min_length=2, max_length=80)
    selected_agents: list[AgentSlug] = Field(min_length=1)
    reasoning_summary: str = Field(min_length=2, max_length=500)


class QualityIssueItem(BaseModel):
    severity: Literal["info", "warning", "critical"]
    column: str | None = None
    description: str


class DataAnalystOutput(BaseModel):
    quality_summary: str
    key_issues: list[QualityIssueItem] = Field(default_factory=list)
    anomaly_observations: list[str] = Field(default_factory=list)
    readiness_for_bi: bool
    readiness_for_forecasting: bool
    recommended_cleaning_steps: list[str] = Field(default_factory=list)


class BIQueryPlanDraft(BaseModel):
    question: str
    rationale: str
    query_plans: list[QueryPlan] = Field(min_length=1, max_length=3)


class CitedFinding(BaseModel):
    text: str
    evidence_id: str
    evidence_type: Literal["query", "forecast", "research", "profile"]


class BIAnalystOutput(BaseModel):
    answer_summary: str
    drivers: list[str] = Field(default_factory=list)
    analytical_query_ids: list[str] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)


class OrchestratorSynthesisOutput(BaseModel):
    executive_answer: str
    key_findings: list[CitedFinding] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"]
    limitations: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
