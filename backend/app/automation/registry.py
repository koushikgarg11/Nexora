"""Allowlisted internal automation actions & strict payload schemas (zero arbitrary execution)."""
from typing import Any, Literal

from pydantic import BaseModel, Field

RiskLevel = Literal["low", "medium", "high", "critical"]

RISK_RANK: dict[str, int] = {"low": 1, "medium": 2, "high": 3, "critical": 4}


class CreateNotificationPayload(BaseModel):
    severity: Literal["info", "warning", "critical"] = "info"
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=3, max_length=2000)
    related_entity_id: str | None = None


class GenerateReportPayload(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    dataset_version_id: str | None = None
    agent_run_id: str | None = None
    formats: list[Literal["pdf", "xlsx"]] = Field(default_factory=lambda: ["pdf", "xlsx"], min_length=1)


class FlagDatasetIssuePayload(BaseModel):
    dataset_version_id: str
    column_name: str | None = None
    issue_type: str = Field(min_length=2, max_length=80)
    severity: Literal["info", "warning", "critical"] = "warning"
    note: str = Field(min_length=3, max_length=1000)


class ActionSpec:
    def __init__(
        self,
        *,
        action_type: str,
        payload_schema: type[BaseModel],
        risk_floor: RiskLevel,
        required_permission: Literal["approver", "owner"] = "approver",
        description: str,
    ) -> None:
        self.action_type = action_type
        self.payload_schema = payload_schema
        self.risk_floor = risk_floor
        self.required_permission = required_permission
        self.description = description


ALLOWLISTED_ACTIONS: dict[str, ActionSpec] = {
    "internal.create_notification": ActionSpec(
        action_type="internal.create_notification",
        payload_schema=CreateNotificationPayload,
        risk_floor="low",
        description="Creates an in-app alert or executive notification inside the workspace.",
    ),
    "internal.generate_report": ActionSpec(
        action_type="internal.generate_report",
        payload_schema=GenerateReportPayload,
        risk_floor="low",
        description="Compiles a reproducible PDF or Excel executive report from verified run artifacts.",
    ),
    "internal.flag_dataset_issue": ActionSpec(
        action_type="internal.flag_dataset_issue",
        payload_schema=FlagDatasetIssuePayload,
        risk_floor="medium",
        description="Attaches a structured data quality remediation flag to a dataset column/version.",
    ),
}


def enforce_risk_floor(requested: RiskLevel, floor: RiskLevel) -> RiskLevel:
    return requested if RISK_RANK[requested] >= RISK_RANK[floor] else floor


def validate_proposal_payload(action_type: str, raw_payload: dict[str, Any]) -> tuple[ActionSpec, dict[str, Any]]:
    spec = ALLOWLISTED_ACTIONS.get(action_type)
    if spec is None:
        raise ValueError(f"Action '{action_type}' is not allowlisted.")
    validated = spec.payload_schema.model_validate(raw_payload)
    return spec, validated.model_dump()
