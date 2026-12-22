"""LangGraph multi-agent graph for Phase 5 core agents (orchestrator, data_analyst, bi_analyst)."""
from __future__ import annotations

import time
from decimal import Decimal
from typing import Any
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.prompts import (
    BI_INTERPRET_PROMPT,
    BI_QUERY_PLAN_PROMPT,
    DATA_ANALYST_PROMPT,
    ORCHESTRATOR_PLAN_PROMPT,
    ORCHESTRATOR_SYNTH_PROMPT,
)
from app.agents.state import (
    BIAnalystOutput,
    BIQueryPlanDraft,
    DataAnalystOutput,
    NexoraState,
    OrchestratorPlanOutput,
    OrchestratorSynthesisOutput,
)
from app.analytics.query_plan import execute_query_plan, load_dataframe_from_sidecar
from app.core.errors import AppError
from app.core.security import utc_now
from app.db.models import (
    AgentRun,
    AgentStep,
    AnalyticalQuery,
    DatasetProfile,
    DatasetVersion,
)
from app.llm.base import LLMProviderError
from app.llm.factory import ResolvedLLMConfig
from app.services.audit import record_audit_event
from app.storage.factory import get_storage_backend


class _StepRecorder:
    def __init__(self, db: Session, run: AgentRun, llm: ResolvedLLMConfig) -> None:
        self.db = db
        self.run = run
        self.llm = llm
        self._order = 0

    def start(self, agent_name: str, input_json: dict[str, Any]) -> AgentStep:
        self._order += 1
        step = AgentStep(
            agent_run_id=self.run.id,
            workspace_id=self.run.workspace_id,
            agent_name=agent_name,
            step_order=self._order,
            status="running",
            input_json=input_json,
            started_at=utc_now(),
        )
        self.db.add(step)
        self.db.flush()
        return step

    def finish(
        self,
        step: AgentStep,
        *,
        output_json: dict[str, Any],
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        latency_ms: int = 0,
    ) -> None:
        step.status = "completed"
        step.output_json = output_json
        step.input_tokens = input_tokens
        step.output_tokens = output_tokens
        step.latency_ms = latency_ms
        step.completed_at = utc_now()
        self.run.total_input_tokens += input_tokens
        self.run.total_output_tokens += output_tokens
        self.run.estimated_cost_usd = Decimal(str(float(self.run.estimated_cost_usd) + cost_usd)).quantize(
            Decimal("0.000001")
        )
        self.db.flush()

    def fail(self, step: AgentStep, error_message: str, latency_ms: int = 0) -> None:
        step.status = "failed"
        step.error_detail = error_message[:1000]
        step.latency_ms = latency_ms
        step.completed_at = utc_now()
        self.db.flush()


def run_core_agent_graph(
    db: Session,
    *,
    run: AgentRun,
    llm: ResolvedLLMConfig,
    dataset_version: DatasetVersion | None,
    requested_agents: list[str] | None = None,
    extra_nodes: dict[str, Any] | None = None,
) -> AgentRun:
    """Executes the LangGraph StateGraph with DB-persisted agent_steps, tokens, and evidence."""
    recorder = _StepRecorder(db, run, llm)
    run.status = "running"
    run.started_at = utc_now()
    run.provider_used = llm.provider_name
    run.model_used = llm.model_name
    db.flush()

    # Load deterministic profile summary & schema (never sends raw full dataset to LLM).
    profile_summary: dict[str, Any] | None = None
    schema_columns: list[str] = []
    if dataset_version is not None:
        schema_columns = list((dataset_version.schema_json or {}).keys())
        prof = db.execute(
            select(DatasetProfile).where(DatasetProfile.dataset_version_id == dataset_version.id)
        ).scalar_one_or_none()
        if prof is not None:
            profile_summary = {
                "profile_id": str(prof.id),
                "dataset_version_id": str(dataset_version.id),
                "row_count": dataset_version.row_count,
                "column_count": dataset_version.column_count,
                "quality_score": float(prof.quality_score),
                "duplicate_row_count": prof.duplicate_row_count,
                "missing_cell_ratio": float(prof.missing_cell_ratio),
                "date_columns": prof.date_columns_json,
                "columns": prof.columns_json,
                "warnings": prof.warnings_json,
            }
            if not schema_columns:
                schema_columns = [str(c.get("name")) for c in prof.columns_json if c.get("name")]

    supported_core = ["data_analyst", "bi_analyst"]
    supported_extra = list((extra_nodes or {}).keys())
    all_supported = set(supported_core + supported_extra)

    def orchestrator_plan_node(state: NexoraState) -> dict[str, Any]:
        payload = {
            "objective": state["objective"],
            "has_dataset": bool(state.get("dataset_version_id")),
            "schema_columns": state.get("schema_columns", []),
            "requested_agents": state.get("requested_agents", []),
            "available_agents": sorted(all_supported),
        }
        step = recorder.start("orchestrator", payload)
        t0 = time.perf_counter()
        try:
            result = llm.provider.generate_structured(
                system_prompt=ORCHESTRATOR_PLAN_PROMPT,
                user_payload=payload,
                response_schema=OrchestratorPlanOutput,
                model=llm.model_name,
                temperature=llm.temperature,
                max_tokens=llm.max_tokens,
                timeout_seconds=llm.timeout_seconds,
            )
            chosen = [a for a in result.parsed.selected_agents if a in all_supported]
            if state.get("requested_agents"):
                for req in state["requested_agents"]:
                    if req in all_supported and req not in chosen:
                        chosen.append(req)
            if not chosen and state.get("dataset_version_id"):
                chosen = ["data_analyst", "bi_analyst"]
            run.selected_agents_json = ["orchestrator", *chosen]
            recorder.finish(
                step,
                output_json=result.parsed.model_dump(),
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                cost_usd=result.estimated_cost_usd,
                latency_ms=result.latency_ms,
            )
            return {
                "execution_plan": chosen,
                "agent_outputs": {
                    **state.get("agent_outputs", {}),
                    "orchestrator_plan": result.parsed.model_dump(),
                },
            }
        except LLMProviderError as exc:
            recorder.fail(step, str(exc), int((time.perf_counter() - t0) * 1000))
            return {
                "execution_plan": [],
                "errors": [*state.get("errors", []), {"agent": "orchestrator", "error": str(exc)}],
            }

    def data_analyst_node(state: NexoraState) -> dict[str, Any]:
        if "data_analyst" not in state.get("execution_plan", []) or not state.get("dataset_profile_summary"):
            return {}
        payload = {"objective": state["objective"], "dataset_profile": state["dataset_profile_summary"]}
        step = recorder.start("data_analyst", {"dataset_version_id": state.get("dataset_version_id")})
        t0 = time.perf_counter()
        try:
            result = llm.provider.generate_structured(
                system_prompt=DATA_ANALYST_PROMPT,
                user_payload=payload,
                response_schema=DataAnalystOutput,
                model=llm.model_name,
                temperature=llm.temperature,
                max_tokens=llm.max_tokens,
                timeout_seconds=llm.timeout_seconds,
            )
            recorder.finish(
                step,
                output_json=result.parsed.model_dump(),
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                cost_usd=result.estimated_cost_usd,
                latency_ms=result.latency_ms,
            )
            return {
                "agent_outputs": {
                    **state.get("agent_outputs", {}),
                    "data_analyst": result.parsed.model_dump(),
                }
            }
        except LLMProviderError as exc:
            recorder.fail(step, str(exc), int((time.perf_counter() - t0) * 1000))
            return {"errors": [*state.get("errors", []), {"agent": "data_analyst", "error": str(exc)}]}

    def bi_analyst_node(state: NexoraState) -> dict[str, Any]:
        if "bi_analyst" not in state.get("execution_plan", []) or dataset_version is None:
            return {}
        plan_payload = {
            "objective": state["objective"],
            "schema_columns": state.get("schema_columns", []),
            "dataset_profile_summary": {
                "row_count": dataset_version.row_count,
                "date_columns": (state.get("dataset_profile_summary") or {}).get("date_columns", []),
            },
        }
        step = recorder.start("bi_analyst", plan_payload)
        t0 = time.perf_counter()
        total_in = 0
        total_out = 0
        total_cost = 0.0
        query_ids: list[str] = list(state.get("analytical_query_ids", []))
        analytical_results: list[dict[str, Any]] = []
        primary_chart: dict[str, Any] | None = state.get("chart_spec")

        try:
            draft_res = llm.provider.generate_structured(
                system_prompt=BI_QUERY_PLAN_PROMPT,
                user_payload=plan_payload,
                response_schema=BIQueryPlanDraft,
                model=llm.model_name,
                temperature=llm.temperature,
                max_tokens=llm.max_tokens,
                timeout_seconds=llm.timeout_seconds,
            )
            total_in += draft_res.input_tokens
            total_out += draft_res.output_tokens
            total_cost += draft_res.estimated_cost_usd

            sidecar_bytes = get_storage_backend().get(dataset_version.storage_key_parquet)
            df = load_dataframe_from_sidecar(sidecar_bytes)

            for plan in draft_res.parsed.query_plans:
                try:
                    exec_out = execute_query_plan(df, plan, dataset_version_id=str(dataset_version.id))
                except AppError as qerr:
                    analytical_results.append({"error": qerr.message, "plan": plan.model_dump()})
                    continue
                aq = AnalyticalQuery(
                    workspace_id=run.workspace_id,
                    dataset_version_id=dataset_version.id,
                    agent_run_id=run.id,
                    question=draft_res.parsed.question,
                    query_plan_json=plan.model_dump(),
                    query_hash=exec_out["query_hash"],
                    result_summary_json={"rows": exec_out["rows"]},
                    chart_spec_json=exec_out["chart_spec"],
                    row_count_returned=exec_out["row_count_returned"],
                    execution_ms=exec_out["execution_ms"],
                    created_by=UUID(state["user_id"]),
                )
                db.add(aq)
                db.flush()
                qid = str(aq.id)
                query_ids.append(qid)
                if primary_chart is None:
                    primary_chart = exec_out["chart_spec"]
                analytical_results.append(
                    {"analytical_query_id": qid, "rows": exec_out["rows"], "chart_title": exec_out["chart_spec"]["title"]}
                )

            interp_res = llm.provider.generate_structured(
                system_prompt=BI_INTERPRET_PROMPT,
                user_payload={"objective": state["objective"], "analytical_results": analytical_results},
                response_schema=BIAnalystOutput,
                model=llm.model_name,
                temperature=llm.temperature,
                max_tokens=llm.max_tokens,
                timeout_seconds=llm.timeout_seconds,
            )
            total_in += interp_res.input_tokens
            total_out += interp_res.output_tokens
            total_cost += interp_res.estimated_cost_usd

            out_dict = interp_res.parsed.model_dump()
            out_dict["analytical_query_ids"] = query_ids
            recorder.finish(
                step,
                output_json=out_dict,
                input_tokens=total_in,
                output_tokens=total_out,
                cost_usd=total_cost,
                latency_ms=int((time.perf_counter() - t0) * 1000),
            )
            return {
                "analytical_query_ids": query_ids,
                "chart_spec": primary_chart,
                "agent_outputs": {**state.get("agent_outputs", {}), "bi_analyst": out_dict},
            }
        except (LLMProviderError, AppError) as exc:
            recorder.fail(step, str(exc), int((time.perf_counter() - t0) * 1000))
            return {"errors": [*state.get("errors", []), {"agent": "bi_analyst", "error": str(exc)}]}

    def orchestrator_synth_node(state: NexoraState) -> dict[str, Any]:
        payload = {
            "objective": state["objective"],
            "agent_outputs": state.get("agent_outputs", {}),
            "analytical_query_ids": state.get("analytical_query_ids", []),
            "forecast_run_ids": state.get("forecast_run_ids", []),
            "research_source_ids": state.get("research_source_ids", []),
            "errors": state.get("errors", []),
        }
        step = recorder.start("orchestrator", {"pass": "synthesis", "agents_completed": list(state.get("agent_outputs", {}).keys())})
        t0 = time.perf_counter()
        try:
            result = llm.provider.generate_structured(
                system_prompt=ORCHESTRATOR_SYNTH_PROMPT,
                user_payload=payload,
                response_schema=OrchestratorSynthesisOutput,
                model=llm.model_name,
                temperature=llm.temperature,
                max_tokens=llm.max_tokens,
                timeout_seconds=llm.timeout_seconds,
            )
            out_dict = result.parsed.model_dump()
            recorder.finish(
                step,
                output_json=out_dict,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                cost_usd=result.estimated_cost_usd,
                latency_ms=result.latency_ms,
            )
            return {"agent_outputs": {**state.get("agent_outputs", {}), "synthesis": out_dict}}
        except LLMProviderError as exc:
            recorder.fail(step, str(exc), int((time.perf_counter() - t0) * 1000))
            return {"errors": [*state.get("errors", []), {"agent": "orchestrator_synth", "error": str(exc)}]}

    graph = StateGraph(NexoraState)
    graph.add_node("orchestrator_plan", orchestrator_plan_node)
    graph.add_node("data_analyst", data_analyst_node)
    graph.add_node("bi_analyst", bi_analyst_node)
    graph.add_node("orchestrator_synth", orchestrator_synth_node)

    graph.add_edge(START, "orchestrator_plan")
    graph.add_edge("orchestrator_plan", "data_analyst")
    graph.add_edge("data_analyst", "bi_analyst")

    prev_node = "bi_analyst"
    if extra_nodes:
        for slug, node_fn in extra_nodes.items():
            # Wrap extra node so recorder and db context stay accessible
            def _make_wrapper(fn: Any) -> Any:
                return lambda s: fn(s, db=db, run=run, llm=llm, recorder=recorder, dataset_version=dataset_version)

            graph.add_node(slug, _make_wrapper(node_fn))
            graph.add_edge(prev_node, slug)
            prev_node = slug

    graph.add_edge(prev_node, "orchestrator_synth")
    graph.add_edge("orchestrator_synth", END)

    compiled = graph.compile()
    initial_state: NexoraState = {
        "run_id": str(run.id),
        "workspace_id": str(run.workspace_id),
        "dataset_id": str(dataset_version.dataset_id) if dataset_version else None,
        "dataset_version_id": str(dataset_version.id) if dataset_version else None,
        "user_id": str(run.created_by),
        "objective": run.objective,
        "requested_agents": requested_agents or [],
        "execution_plan": [],
        "schema_columns": schema_columns,
        "dataset_profile_summary": profile_summary,
        "analytical_query_ids": [],
        "agent_outputs": {},
        "chart_spec": None,
        "research_source_ids": [],
        "forecast_run_ids": [],
        "proposal_ids": [],
        "report_id": None,
        "errors": [],
        "status": "running",
    }

    final_state = compiled.invoke(initial_state)

    synth = (final_state.get("agent_outputs") or {}).get("synthesis")
    errors = final_state.get("errors") or []
    proposal_ids = final_state.get("proposal_ids") or []

    run.final_output_json = {
        "final_summary": synth.get("executive_answer") if synth else None,
        "key_findings": synth.get("key_findings", []) if synth else [],
        "confidence": synth.get("confidence") if synth else None,
        "limitations": synth.get("limitations", []) if synth else [],
        "next_steps": synth.get("next_steps", []) if synth else [],
        "analytical_query_ids": final_state.get("analytical_query_ids", []),
        "forecast_run_ids": final_state.get("forecast_run_ids", []),
        "research_source_ids": final_state.get("research_source_ids", []),
        "proposal_ids": proposal_ids,
        "report_id": final_state.get("report_id"),
        "chart_spec": final_state.get("chart_spec"),
        "errors": errors,
    }
    if proposal_ids:
        run.status = "awaiting_approval"
    elif errors and not synth:
        run.status = "failed"
        run.error_message = errors[0].get("error", "Agent workflow failed.")
    else:
        run.status = "completed"
    run.completed_at = utc_now()

    record_audit_event(
        db,
        actor_type="agent",
        actor_user_id=run.created_by,
        workspace_id=run.workspace_id,
        action=f"agent_run.{run.status}",
        resource_type="agent_run",
        resource_id=str(run.id),
        details={
            "provider": llm.provider_name,
            "model": llm.model_name,
            "selected_agents": run.selected_agents_json,
            "total_tokens": run.total_input_tokens + run.total_output_tokens,
            "estimated_cost_usd": float(run.estimated_cost_usd),
        },
    )
    db.commit()
    db.refresh(run)
    return run
