from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class ApproveProposalRequest(BaseModel):
    rationale: str | None = Field(default=None, max_length=1000)


class RejectProposalRequest(BaseModel):
    rationale: str = Field(min_length=2, max_length=1000)


class ApprovalDecisionResponse(BaseModel):
    id: UUID
    reviewer_name: str
    decision: str
    rationale: str | None
    decided_at: datetime


class ActionExecutionResponse(BaseModel):
    id: UUID
    idempotency_key: str
    status: str
    attempt_count: int
    max_attempts: int
    result_json: dict[str, Any] | None
    error_message: str | None
    completed_at: datetime | None


class ProposalResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    agent_run_id: UUID | None
    title: str
    action_type: str
    payload_json: dict[str, Any]
    business_reason: str
    expected_outcome: str
    required_permission: str
    risk_level: str
    status: str
    expires_at: datetime
    idempotency_key: str
    decision: ApprovalDecisionResponse | None = None
    executions: list[ActionExecutionResponse] = Field(default_factory=list)
    created_at: datetime


class NotificationResponse(BaseModel):
    id: UUID
    severity: str
    title: str
    body: str
    read_at: datetime | None
    created_at: datetime


class AuditLogResponse(BaseModel):
    id: UUID
    actor_type: str
    actor_label: str
    action: str
    resource_type: str
    resource_id: str | None
    request_id: str | None
    details_json: dict[str, Any]
    created_at: datetime
