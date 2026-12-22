"""Advanced specialist LangGraph nodes: forecasting, business_research, automation."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import timedelta
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analytics.forecasting import ForecastFreq, run_time_series_forecast
from app.analytics.query_plan import load_dataframe_from_sidecar
from app.automation.registry import (
    ALLOWLISTED_ACTIONS,
    RiskLevel,
    enforce_risk_floor,
    validate_proposal_payload,
)
from app.core.security import utc_now
from app.db.models import AgentRun, AutomationProposal, DatasetVersion, ForecastRun, ResearchSource
from app.llm.base import LLMProviderError
from app.llm.factory import ResolvedLLMConfig
from app.research.provider import get_research_provider
from app.services.audit import record_audit_event
from app.storage.factory import get_storage_backend


class ForecastSelectionDraft(BaseModel):
    date_column: str
    target_column: str
    frequency: ForecastFreq = "M"
    horizon: int = Field(default=4, ge=1, le=24)
    rationale: str


class ForecastInterpretationOutput(BaseModel):
    interpretation: str
    key_takeaways: list[str] = Field(default_factory=list)


class ResearchQueryDraft(BaseModel):
    search_query: str = Field(min_length=3, max_length=240)
    research_objective: str


class ResearchSynthesisOutput(BaseModel):
    summary: str
    verified_highlights: list[str] = Field(default_factory=list)
    hypotheses: list[str] = Field(default_factory=list)


class ProposalDraftItem(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    action_type: str
    payload_json: dict[str, Any]
    business_reason: str = Field(min_length=3, max_length=1500)
    expected_outcome: str = Field(min_length=3, max_length=1000)
    risk_level: RiskLevel = "low"


class AutomationDraftOutput(BaseModel):
    proposals: list[ProposalDraftItem] = Field(default_factory=list, max_length=5)
    rationale: str = ""


def forecasting_node(
    state: dict[str, Any],
    *,
    db: Session,
    run: AgentRun,
    llm: ResolvedLLMConfig,
    recorder: Any,
    dataset_version: DatasetVersion | None,
) -> dict[str, Any]:
    if "forecasting" not in state.get("execution_plan", []) or dataset_version is None:
        return {}
    profile_summary = state.get("dataset_profile_summary") or {}
    payload = {
        "objective": state["objective"],
        "schema_columns": state.get("schema_columns", []),
        "date_columns": profile_summary.get("date_columns", []),
    }
    step = recorder.start("forecasting", payload)
    t0 = time.perf_counter()
    total_in = 0
    total_out = 0
    total_cost = 0.0

    try:
        sel = llm.provider.generate_structured(
            system_prompt=(
                "You are the Nexora AI Forecasting Agent. Choose the best date_column, numeric target_column, "
                "frequency (D/W/M/Q/Y), and forecast horizon from the schema to answer the objective."
            ),
            user_payload=payload,
            response_schema=ForecastSelectionDraft,
            model=llm.model_name,
            temperature=llm.temperature,
            max_tokens=llm.max_tokens,
            timeout_seconds=llm.timeout_seconds,
        )
        total_in += sel.input_tokens
        total_out += sel.output_tokens
        total_cost += sel.estimated_cost_usd

        df = load_dataframe_from_sidecar(get_storage_backend().get(dataset_version.storage_key_parquet))
        fc = run_time_series_forecast(
            df,
            date_column=sel.parsed.date_column,
            target_column=sel.parsed.target_column,
            frequency=sel.parsed.frequency,
            horizon=sel.parsed.horizon,
        )

        fc_row = ForecastRun(
            workspace_id=run.workspace_id,
            dataset_version_id=dataset_version.id,
            agent_run_id=run.id,
            date_column=sel.parsed.date_column,
            target_column=sel.parsed.target_column,
            frequency=sel.parsed.frequency,
            horizon=sel.parsed.horizon,
            selected_model=fc["selected_model"],
            status=fc["status"],
            metrics_json=fc["metrics"],
            forecast_json={"series": fc["series"]},
            assumptions_json={"assumptions": fc["assumptions"], "limitations": fc["limitations"]},
            created_by=UUID(state["user_id"]),
        )
        db.add(fc_row)
        db.flush()
        fc_id = str(fc_row.id)

        interp_res = llm.provider.generate_structured(
            system_prompt=(
                "You are the Nexora AI Forecasting Agent. Interpret ONLY the deterministic forecast metrics, "
                "status, and limitations provided. Never invent forecast numbers when status is insufficient_data."
            ),
            user_payload={"forecast_run_id": fc_id, "status": fc["status"], "metrics": fc["metrics"], "limitations": fc["limitations"]},
            response_schema=ForecastInterpretationOutput,
            model=llm.model_name,
            temperature=llm.temperature,
            max_tokens=llm.max_tokens,
            timeout_seconds=llm.timeout_seconds,
        )
        total_in += interp_res.input_tokens
        total_out += interp_res.output_tokens
        total_cost += interp_res.estimated_cost_usd

        out_dict = {
            "forecast_run_id": fc_id,
            "status": fc["status"],
            "selected_model": fc["selected_model"],
            "metrics": fc["metrics"],
            "interpretation": interp_res.parsed.interpretation,
            "limitations": fc["limitations"],
        }
        recorder.finish(
            step,
            output_json=out_dict,
            input_tokens=total_in,
            output_tokens=total_out,
            cost_usd=total_cost,
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
        return {
            "forecast_run_ids": [*state.get("forecast_run_ids", []), fc_id],
            "agent_outputs": {**state.get("agent_outputs", {}), "forecasting": out_dict},
        }
    except Exception as exc:
        recorder.fail(step, str(exc), int((time.perf_counter() - t0) * 1000))
        return {"errors": [*state.get("errors", []), {"agent": "forecasting", "error": str(exc)}]}


def business_research_node(
    state: dict[str, Any],
    *,
    db: Session,
    run: AgentRun,
    llm: ResolvedLLMConfig,
    recorder: Any,
    dataset_version: DatasetVersion | None,  # noqa: ARG001
) -> dict[str, Any]:
    if "business_research" not in state.get("execution_plan", []):
        return {}
    step = recorder.start("business_research", {"objective": state["objective"]})
    t0 = time.perf_counter()
    provider = get_research_provider()

    if not provider.is_configured():
        out_dict = {
            "status": "integration_not_configured",
            "research_source_ids": [],
            "verified_highlights": [],
            "hypotheses": [],
            "message": "No approved research API key (TAVILY_API_KEY / BRAVE_API_KEY) is configured; refusing to fabricate citations.",
        }
        recorder.finish(step, output_json=out_dict, latency_ms=int((time.perf_counter() - t0) * 1000))
        return {"agent_outputs": {**state.get("agent_outputs", {}), "business_research": out_dict}}

    try:
        draft = llm.provider.generate_structured(
            system_prompt="You are the Nexora AI Business Research Agent. Produce one focused search query for the objective.",
            user_payload={"objective": state["objective"]},
            response_schema=ResearchQueryDraft,
            model=llm.model_name,
            temperature=llm.temperature,
            max_tokens=512,
            timeout_seconds=llm.timeout_seconds,
        )
        hits = provider.search(draft.parsed.search_query, max_results=5)
        source_ids: list[str] = []
        evidence_payload: list[dict[str, Any]] = []
        for hit in hits:
            src = ResearchSource(
                workspace_id=run.workspace_id,
                agent_run_id=run.id,
                query=draft.parsed.search_query,
                provider=hit.provider,
                url=hit.url,
                title=hit.title,
                published_date=hit.published_date,
                snippet=hit.snippet,
                evidence_type="verified",
            )
            db.add(src)
            db.flush()
            sid = str(src.id)
            source_ids.append(sid)
            evidence_payload.append({"source_id": sid, "title": hit.title, "url": hit.url, "snippet": hit.snippet})

        synth = llm.provider.generate_structured(
            system_prompt=(
                "You are the Nexora AI Business Research Agent. Separate verified retrieved facts from hypotheses. "
                "NEVER fabricate URLs or cite sources absent from retrieved_sources."
            ),
            user_payload={"objective": state["objective"], "retrieved_sources": evidence_payload},
            response_schema=ResearchSynthesisOutput,
            model=llm.model_name,
            temperature=llm.temperature,
            max_tokens=llm.max_tokens,
            timeout_seconds=llm.timeout_seconds,
        )
        out_dict = {
            "status": "completed",
            "research_source_ids": source_ids,
            "summary": synth.parsed.summary,
            "verified_highlights": synth.parsed.verified_highlights,
            "hypotheses": synth.parsed.hypotheses,
        }
        recorder.finish(
            step,
            output_json=out_dict,
            input_tokens=draft.input_tokens + synth.input_tokens,
            output_tokens=draft.output_tokens + synth.output_tokens,
            cost_usd=draft.estimated_cost_usd + synth.estimated_cost_usd,
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
        return {
            "research_source_ids": [*state.get("research_source_ids", []), *source_ids],
            "agent_outputs": {**state.get("agent_outputs", {}), "business_research": out_dict},
        }
    except Exception as exc:
        recorder.fail(step, str(exc), int((time.perf_counter() - t0) * 1000))
        return {
            "errors": [*state.get("errors", []), {"agent": "business_research", "error": str(exc)}],
            "agent_outputs": {
                **state.get("agent_outputs", {}),
                "business_research": {"status": "provider_error", "research_source_ids": [], "error": str(exc)},
            },
        }


def automation_node(
    state: dict[str, Any],
    *,
    db: Session,
    run: AgentRun,
    llm: ResolvedLLMConfig,
    recorder: Any,
    dataset_version: DatasetVersion | None,  # noqa: ARG001
) -> dict[str, Any]:
    if "automation" not in state.get("execution_plan", []):
        return {}
    catalog = [
        {"action_type": s.action_type, "risk_floor": s.risk_floor, "description": s.description}
        for s in ALLOWLISTED_ACTIONS.values()
    ]
    payload = {
        "objective": state["objective"],
        "agent_outputs": state.get("agent_outputs", {}),
        "allowlisted_actions": catalog,
        "dataset_version_id": state.get("dataset_version_id"),
    }
    step = recorder.start("automation", {"allowlisted_actions": [c["action_type"] for c in catalog]})
    t0 = time.perf_counter()
    try:
        draft = llm.provider.generate_structured(
            system_prompt=(
                "You are the Nexora AI Automation Agent. Translate findings into safe, schema-validated action proposals. "
                "Use ONLY action_types from allowlisted_actions. Never claim an action is already approved or executed."
            ),
            user_payload=payload,
            response_schema=AutomationDraftOutput,
            model=llm.model_name,
            temperature=llm.temperature,
            max_tokens=llm.max_tokens,
            timeout_seconds=llm.timeout_seconds,
        )
        created_ids: list[str] = []
        skipped: list[dict[str, str]] = []

        for item in draft.parsed.proposals:
            try:
                spec, clean_payload = validate_proposal_payload(item.action_type, item.payload_json)
            except Exception as exc:
                skipped.append({"action_type": item.action_type, "reason": str(exc)})
                continue

            risk = enforce_risk_floor(item.risk_level, spec.risk_floor)
            idem_seed = json.dumps(
                {"run": str(run.id), "action": spec.action_type, "payload": clean_payload}, sort_keys=True
            )
            idem_key = f"idem_{hashlib.sha256(idem_seed.encode('utf-8')).hexdigest()[:32]}"

            proposal = AutomationProposal(
                workspace_id=run.workspace_id,
                agent_run_id=run.id,
                title=item.title.strip(),
                action_type=spec.action_type,
                payload_json=clean_payload,
                business_reason=item.business_reason.strip(),
                expected_outcome=item.expected_outcome.strip(),
                required_permission=spec.required_permission,
                risk_level=risk,
                status="pending_approval",
                expires_at=utc_now() + timedelta(days=7),
                idempotency_key=idem_key,
                created_by_agent=True,
            )
            db.add(proposal)
            db.flush()
            created_ids.append(str(proposal.id))
            record_audit_event(
                db,
                actor_type="agent",
                actor_user_id=run.created_by,
                workspace_id=run.workspace_id,
                action="proposal.created",
                resource_type="automation_proposal",
                resource_id=str(proposal.id),
                details={"action_type": spec.action_type, "risk_level": risk, "idempotency_key": idem_key},
            )

        out_dict = {"proposal_ids": created_ids, "skipped_ideas": skipped}
        recorder.finish(
            step,
            output_json=out_dict,
            input_tokens=draft.input_tokens,
            output_tokens=draft.output_tokens,
            cost_usd=draft.estimated_cost_usd,
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
        return {
            "proposal_ids": [*state.get("proposal_ids", []), *created_ids],
            "agent_outputs": {**state.get("agent_outputs", {}), "automation": out_dict},
        }
    except LLMProviderError as exc:
        recorder.fail(step, str(exc), int((time.perf_counter() - t0) * 1000))
        return {"errors": [*state.get("errors", []), {"agent": "automation", "error": str(exc)}]}


def reporting_node(
    state: dict[str, Any],
    *,
    db: Session,
    run: AgentRun,
    llm: ResolvedLLMConfig,  # noqa: ARG001
    recorder: Any,
    dataset_version: DatasetVersion | None,
) -> dict[str, Any]:
    if "reporting" not in state.get("execution_plan", []):
        return {}
    from app.reporting.builder import create_and_export_report

    step = recorder.start("reporting", {"dataset_version_id": state.get("dataset_version_id")})
    t0 = time.perf_counter()
    try:
        report = create_and_export_report(
            db,
            workspace_id=run.workspace_id,
            created_by=run.created_by,
            title=f"Nexora Report: {run.objective[:80]}",
            dataset_version_id=dataset_version.id if dataset_version else None,
            agent_run_id=run.id,
        )
        out_dict = {"report_id": str(report.id), "status": report.status, "formats": ["pdf", "xlsx"]}
        recorder.finish(step, output_json=out_dict, latency_ms=int((time.perf_counter() - t0) * 1000))
        return {"report_id": str(report.id), "agent_outputs": {**state.get("agent_outputs", {}), "reporting": out_dict}}
    except Exception as exc:
        recorder.fail(step, str(exc), int((time.perf_counter() - t0) * 1000))
        return {"errors": [*state.get("errors", []), {"agent": "reporting", "error": str(exc)}]}
