# 05 — Nexora AI Agent Workflows & Orchestration

| Field | Value |
| :--- | :--- |
| Orchestration Engine | **LangGraph** (`StateGraph` + PostgreSQL checkpointer) |
| LLM Providers | `openai`, `gemini`, `anthropic` (via unified `LLMProvider` interface) |
| Output Policy | Strict Pydantic structured JSON outputs with schema repair retry (max 1) |
| Evidence Policy | Zero fabricated numbers or URLs; every claim links to deterministic IDs |

---

## 1. Shared Graph State (`NexoraState`)

```python
class NexoraState(TypedDict):
    run_id: str
    workspace_id: str
    dataset_version_id: str | None
    user_id: str
    objective: str
    requested_agents: list[str]
    execution_plan: list[str]           # Ordered subset of canonical agent slugs
    dataset_profile_summary: dict | None
    analytical_query_ids: list[str]
    agent_outputs: dict[str, dict]      # Keyed by canonical agent slug
    research_source_ids: list[str]
    forecast_run_ids: list[str]
    proposal_ids: list[str]
    report_id: str | None
    errors: list[dict]
    status: str
```

---

## 2. Orchestration Topology

```mermaid
flowchart LR
  START((Start)) --> ORCH_PLAN["orchestrator\n(Intent & Plan)"]
  ORCH_PLAN --> DA["data_analyst"]
  ORCH_PLAN --> BI["bi_analyst"]
  ORCH_PLAN --> FA["forecasting"]
  ORCH_PLAN --> BRA["business_research"]
  DA & BI & FA & BRA --> ORCH_SYNTH["orchestrator\n(Evidence Synthesis)"]
  ORCH_SYNTH --> AA["automation\n(Draft Proposals)"]
  ORCH_SYNTH --> RA["reporting\n(Executive Report)"]
  AA --> END((End / Awaiting Human Approval))
  RA --> END
```

Conditional edges ensure only the agents required by the user's objective (or explicitly requested) are executed.

---

## 3. Canonical 7-Agent Registry

| # | Slug | Responsibility | Allowed Tools | Prohibitions |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `orchestrator` | Decompose business objective, select specialist agents, synthesize cross-agent findings, enforce evidence check | `get_workspace_context`, `get_dataset_schema_summary` | Must not compute metrics or bypass human approvals |
| 2 | `data_analyst` | Interpret deterministic `DatasetProfile`, highlight missingness, duplicates, outliers, type anomalies, and data readiness for BI/forecasting | `get_dataset_profile`, `get_sample_rows` (bounded ≤ 20 rows) | Must not request full raw dataset; must not invent statistics |
| 3 | `bi_analyst` | Answer business questions, generate KPI breakdowns, period comparisons, variance drivers, and Plotly chart hints | `execute_query_plan`, `get_dataset_schema_summary` | No raw SQL; every numeric value must cite `analytical_query_id` |
| 4 | `forecasting` | Select candidate date/target columns, run time-series validation & statistical forecasting, explain accuracy metrics and limitations | `run_forecast_engine`, `get_dataset_profile` | Never invent predictions when `status == insufficient_data` |
| 5 | `business_research` | Frame external market/competitor queries, retrieve verified sources via approved adapter, distinguish facts from hypotheses | `search_approved_sources` | Never fabricate URLs, publication dates, or unretrieved citations |
| 6 | `automation` | Translate evidence-backed recommendations into strict `ProposalDraft` objects with risk classification and business rationale | `list_allowlisted_actions`, `create_automation_proposal` | Never execute actions; never claim user approval inside text |
| 7 | `reporting` | Assemble executive report JSON combining verified profiling, KPIs, forecasts, research citations, recommendations, assumptions, and limitations | `compile_report_document`, `queue_report_export` | Must not introduce metrics absent from referenced run artifacts |

---

## 4. Detailed Agent Contracts

### 4.1 `orchestrator`
- **Input:** `objective`, `dataset_schema_summary?`, `requested_agents?`, prior `agent_outputs` (synthesis pass).
- **Output (Plan pass):** `OrchestratorPlan { intent, selected_agents: list[AgentSlug], sub_tasks: dict[AgentSlug, str], reasoning_summary }`.
- **Output (Synthesis pass):** `OrchestratorSynthesis { executive_answer, key_findings: list[CitedFinding], confidence: 'low'|'medium'|'high', limitations: list[str], next_steps: list[str] }`.
- **Failure Mode:** Defaults to `["data_analyst", "bi_analyst"]` if dataset is attached and planner returns invalid subset.

### 4.2 `data_analyst`
- **Input:** `dataset_version_id`, `dataset_profile_json`.
- **Output:** `DataAnalystOutput { quality_summary, key_issues: list[QualityIssue], anomaly_observations: list[str], readiness_for_bi: bool, readiness_for_forecasting: bool, recommended_cleaning_steps: list[str] }`.
- **Failure Mode:** Returns deterministic warnings from `dataset_profiles.warnings_json` if LLM fails.

### 4.3 `bi_analyst`
- **Input:** `objective`, `dataset_version_id`, `schema_json`, `dataset_profile_summary`.
- **Execution loop:** Generates 1–3 validated `QueryPlan` objects → executes via deterministic engine → stores `analytical_queries` → synthesizes answer citing exact `query_id`s.
- **Output:** `BIAnalystOutput { answer_summary, kpis: list[CitedKPI], drivers: list[str], analytical_query_ids: list[str], chart_specs: list[dict], caveats: list[str] }`.
- **Failure Mode:** Invalid `QueryPlan` gets 1 structured repair attempt; otherwise records explicit `query_validation_failed` error without guessing numbers.

### 4.4 `forecasting`
- **Input:** `objective`, `dataset_version_id`, candidate `date_column`, `target_column`, `horizon`.
- **Output:** `ForecastAgentOutput { forecast_run_id, status, selected_model, metrics_summary, interpretation, assumptions: list[str], limitations: list[str] }`.
- **Failure Mode:** Insufficient observations, non-numeric targets, or irregular gaps yield `status = "insufficient_data"` with actionable explanation.

### 4.5 `business_research`
- **Input:** `research_objective`, `industry_context?`, `max_results` (default 5, max 8).
- **Output:** `ResearchAgentOutput { status: 'completed'|'integration_not_configured'|'provider_error', findings: list[ResearchFinding], research_source_ids: list[str], hypotheses: list[str] }`.
- **Rule:** Every item in `findings` must carry `evidence_type = 'verified'` and reference a persisted `research_sources.id`. Unsourced claims must be labeled `hypothesis`.

### 4.6 `automation`
- **Input:** `synthesized_findings`, `allowed_actions`, `workspace_context`.
- **MVP Allowlisted Actions:**
  1. `internal.create_notification` (risk floor: `low`) — payload: `{severity, title, body, related_entity_id?}`
  2. `internal.generate_report` (risk floor: `low`) — payload: `{title, dataset_version_id?, agent_run_id?, formats: ['pdf'|'xlsx']}`
  3. `internal.flag_dataset_issue` (risk floor: `medium`) — payload: `{dataset_version_id, column_name?, issue_type, severity, note}`
- **Output:** `AutomationAgentOutput { proposal_ids: list[str], skipped_ideas: list[SkippedIdea] }`.
- **Guarantee:** Any proposed action outside `ALLOWLISTED_ACTIONS` is rejected by schema validation and logged in `skipped_ideas`.

### 4.7 `reporting`
- **Input:** `agent_run_id`, `dataset_version_id?`, all grounded `agent_outputs`, `analytical_query_ids`, `forecast_run_ids`, `research_source_ids`.
- **Output:** `ReportingAgentOutput { report_id, title, sections_included: list[str], missing_evidence_warnings: list[str] }`.

---

## 5. Unified LLM Provider Abstraction

```python
class LLMProvider(Protocol):
    provider_name: Literal["openai", "gemini", "anthropic"]
    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_payload: dict[str, Any],
        response_schema: type[T],
        model: str,
        temperature: float,
        max_tokens: int,
        timeout_seconds: int,
    ) -> StructuredLLMResult[T]: ...
```

- **Timeouts & Retries:** Default 60s timeout; exponential backoff retry (max 2 retries) for `429` / transient `5xx` only.
- **Cost Tracking:** Token counts returned by provider SDKs are multiplied by a versioned pricing table (`app/llm/pricing.py`) and saved on `agent_steps` and `agent_runs`.
- **Prompt-Injection Defense:** Untrusted dataset headers/values and web snippets are wrapped in explicit JSON data blocks with system rules forbidding instruction execution from data fields.

---

## 6. Agent Execution Logging & Auditability
Every node transition writes:
1. `agent_steps` row (`started_at`, `input_json`, `status='running'`).
2. Completion update (`output_json`, `input_tokens`, `output_tokens`, `latency_ms`, `status`).
3. SSE event broadcast (`step_started` / `step_completed` / `proposal_created` / `run_completed` / `run_failed`).
4. `audit_logs` entry for run start, completion, failure, and proposal creation.
