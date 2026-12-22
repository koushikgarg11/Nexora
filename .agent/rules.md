# Nexora AI — Project Engineering Rules

These rules govern every phase of development inside `d:\BA_DA`.

## 1. Architecture & Process Rules
- Follow the approved milestone sequence (Phases 1 → 12). Never generate multiple phases in one shot.
- Keep `docs/01`–`09` synchronized whenever a schema, API route, agent contract, or env var changes.
- Frontend TypeScript types in `frontend/src/types/` must match backend Pydantic schemas under `/api/v1`.
- Never claim a feature is complete or production-ready without running and reporting actual verification tests.
- Document incomplete functionality or missing integrations explicitly instead of faking behavior.

## 2. Data Accuracy & AI Integrity Rules
- **No fake analytics:** All KPIs, profiling stats, correlations, and forecast metrics must be computed deterministically by Pandas/Polars/Statsmodels/Scikit-learn.
- **No fake agents:** All 7 canonical agents (`orchestrator`, `data_analyst`, `bi_analyst`, `forecasting`, `business_research`, `automation`, `reporting`) must have typed schemas, prompts, error handling, execution logs, and tests.
- **No fabricated citations or metrics:** Every number cites an `analytical_query_id` or `forecast_run_id`; every external research claim cites a persisted `research_sources.id`.
- **No full raw dataset dumps to LLMs:** Send only schemas, profiles, query results, and bounded samples (≤ 20 rows).
- Isolate any Phase 2 UI fixtures strictly inside `frontend/src/fixtures/` gated by `VITE_USE_DEV_FIXTURES=true`.

## 3. Security & Safety Rules
- **No arbitrary code execution:** Never execute AI-generated SQL, Python, or shell commands. Use validated `QueryPlan` schemas only.
- **Mandatory human approval:** No automation handler executes without an authenticated, DB-recorded `approval_decisions` row (`approved`), valid `expires_at`, and unique `idempotency_key`.
- **Allowlisted actions only:** MVP supports `internal.create_notification`, `internal.generate_report`, and `internal.flag_dataset_issue`.
- **Server-side tenant isolation:** Enforce `require_workspace_role()` on every protected endpoint.
- **No hardcoded secrets:** All keys come from environment variables; workspace BYOK keys are encrypted with Fernet and masked on read.
- Neutralize formula prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`) in Excel exports.

## 4. Coding Conventions
- **Backend:** Python 3.13 (Dockerfile fallback 3.12-slim if wheels fail), FastAPI, SQLAlchemy 2.0 typed models, Alembic migrations, Pydantic v2, `structlog` JSON logs.
- **Frontend:** React, TypeScript (`strict: true`), Vite, Tailwind CSS, TanStack Query, React Router, Recharts + Plotly JSON renderer.
- **Tests:** `pytest` for backend, `Vitest` for frontend components, `Playwright` for E2E. Fix failing tests before advancing phases.
- **Timestamps & IDs:** UTC `TIMESTAMPTZ` ISO-8601 (`Z`), UUID primary keys.
