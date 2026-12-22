# 01 — Nexora AI Product Requirements Document (PRD)

| Field | Value |
| :--- | :--- |
| Product Name | **Nexora AI** |
| Tagline | *Your Autonomous Business Intelligence & Automation Partner* |
| Document Version | `1.0.0` (Phase 1 Baseline) |
| Workspace Root | `d:\BA_DA` |
| Deployment Target | Render (Static Frontend + FastAPI Web Service + Render PostgreSQL + S3-Compatible Storage) |
| Status | Draft for Phase 1 Approval |

---

## 1. Product Vision & Objectives

Businesses frequently possess rich CSV and Excel operational datasets (sales, inventory, customer cohorts, finance) yet struggle to move from raw files to validated insights, reliable forecasts, executive reports, and safe operational actions.

**Nexora AI** is a multi-tenant, enterprise-oriented SaaS platform where a business user:
1. Uploads structured datasets (`CSV` / `XLSX`) into an isolated workspace.
2. Receives automatic, deterministic data quality profiling and exploratory statistics.
3. Asks natural-language business questions backed by validated, non-fabricated analytical computations.
4. Coordinates **7 specialist AI agents** via LangGraph for deeper analysis, forecasting, market/business research, automation proposals, and report generation.
5. Reviews and explicitly **approves or rejects** every proposed automation action before any allowlisted handler executes.
6. Exports management-ready, reproducible **PDF** and **Excel** reports traceable to exact dataset versions and agent runs.

### Non-Goals (MVP)
- Arbitrary AI-generated Python, SQL, or shell execution.
- Fully autonomous (unapproved) external business actions (e.g., placing POs, sending external emails, modifying ERPs).
- Unstructured multimedia ingestion (PDFs, images, audio) — deferred post-MVP.
- Real-time streaming warehouse connectors (Snowflake, BigQuery, Kafka) — deferred post-MVP.
- Multi-region active-active deployment or SSO/SAML — deferred post-MVP.

---

## 2. Target Personas

| Persona | Primary Needs | Key Modules |
| :--- | :--- | :--- |
| **Business Owner / Executive** | Plain-English KPI diagnosis, executive forecasts, downloadable board reports, final approval over actions | Dashboard, AI Workspace, Reports, Approvals |
| **Data / Business Analyst** | Automated profiling, outlier/missingness detection, variance breakdowns, verifiable query evidence | Datasets, Data Explorer, Analytics, Forecasting |
| **Operations Manager** | Actionable workflow proposals (e.g., reorder alerts, anomaly notifications) with risk labels and audit trails | Automation, Approvals, AI Agents |
| **Platform / Portfolio Reviewer** | Clean architecture, real data math, tenant isolation, provider-agnostic LLM switching, full test coverage | All screens + Settings + Audit Logs |

---

## 3. Functional Requirements

### 3.1 Authentication & User Management (`FR-AUTH`)
- `FR-AUTH-01`: Users can register with email, display name, and strong password (hashed via Argon2id / bcrypt).
- `FR-AUTH-02`: Users can log in and receive a short-lived access JWT (15 min) + `httpOnly` rotating refresh cookie (7 days).
- `FR-AUTH-03`: Logout revokes the active refresh token family in PostgreSQL.
- `FR-AUTH-04`: Every protected API route authenticates the caller and verifies workspace membership server-side.

### 3.2 Business Workspaces & RBAC (`FR-WS`)
- `FR-WS-01`: Authenticated users can create, rename, and delete business workspaces.
- `FR-WS-02`: Workspaces support role-based members: `owner`, `editor`, `approver`, `viewer` (MVP UI defaults the creator to `owner`).
- `FR-WS-03`: Complete data isolation across workspaces; cross-workspace resource access returns `403`/`404` without leaking existence.

### 3.3 Dataset Ingestion & Management (`FR-DATA`)
- `FR-DATA-01`: Upload `CSV` and `XLSX` files up to **25 MB**, **250,000 rows**, and **200 columns** (configurable via environment variables).
- `FR-DATA-02`: Validate extension, MIME/magic bytes, UTF-8/encoding handling, zip-bomb protection for XLSX, and header integrity.
- `FR-DATA-03`: Persist raw file + converted typed **Parquet sidecar** through the storage abstraction layer (local disk in dev, S3-compatible/R2 in prod).
- `FR-DATA-04`: Support paginated dataset preview and soft/hard deletion (removing stored objects and cascading dependent records per policy).
- `FR-DATA-05`: Maintain immutable `dataset_versions` so reports and forecasts remain reproducible.

### 3.4 Data Quality Profiling & EDA (`FR-PROF`)
- `FR-PROF-01`: Deterministic profiling via Polars/Pandas producing: row/column count, inferred types, missing-value counts & percentages, duplicate row count, unique counts, numeric descriptive statistics (`min`, `max`, `mean`, `median`, `std`, `p25`, `p75`, `iqr`), top categorical distributions, IQR/z-score outlier indicators, Pearson correlation matrix (numeric columns), detected date range & granularity, and a documented **Data Quality Score (0–100)**.
- `FR-PROF-02`: Never send full raw datasets to LLM providers by default; agents receive structured summaries, schemas, and bounded samples.

### 3.5 Conversational Business Intelligence & Dashboards (`FR-BI`)
- `FR-BI-01`: Users ask natural-language questions over a selected dataset/version.
- `FR-BI-02`: System classifies intent, selects columns, builds a **strict Pydantic `QueryPlan`**, validates it against schema, executes parameterized aggregation/comparison over the Parquet sidecar, and generates Plotly-compatible chart specs.
- `FR-BI-03`: Every numeric value in the narrative response must reference an `analytical_query_id` returned by deterministic execution.
- `FR-BI-04`: Dashboard displays live workspace KPI cards and Recharts visualizations computed from real datasets (empty state when no dataset exists).

### 3.6 Predictive Forecasting (`FR-FCST`)
- `FR-FCST-01`: Detect valid date and numeric target columns; validate regularity, minimum observation count, and missing periods.
- `FR-FCST-02`: Compare baseline (`seasonal_naive` / `naive`) against statistical model (`arima` / `ets` via `statsmodels`).
- `FR-FCST-03`: Compute holdout error metrics (`MAE`, `RMSE`, `MAPE` when non-zero actuals exist), forecast horizon values, and prediction intervals (`80%` and `95%`).
- `FR-FCST-04`: Return explicit `insufficient_data` diagnostics and model assumptions when series cannot be reliably forecast.

### 3.7 Business Research (`FR-RES`)
- `FR-RES-01`: Accept explicit research objectives and execute queries via an approved search adapter (`tavily` or `brave` when API key is configured).
- `FR-RES-02`: Record source URL, title, publisher, retrieved date, snippet, and classification (`verified` vs. `hypothesis`).
- `FR-RES-03`: Never fabricate URLs or citations; return `integration_not_configured` gracefully when no search key exists.

### 3.8 Multi-Agent Orchestration (`FR-AGT`)
- `FR-AGT-01`: Coordinate 7 LangGraph agents: `orchestrator`, `data_analyst`, `bi_analyst`, `forecasting`, `business_research`, `automation`, `reporting`.
- `FR-AGT-02`: Persist run metadata, per-step inputs/outputs, latency, token usage, estimated cost, and error details in PostgreSQL.
- `FR-AGT-03`: Stream progress events via SSE (`GET /api/v1/runs/{run_id}/events`) with polling fallback.
- `FR-AGT-04`: Support switching LLM providers (`openai`, `gemini`, `anthropic`) and models per workspace or server default without modifying agent code.

### 3.9 Human-in-the-Loop Automation (`FR-AUTO`)
- `FR-AUTO-01`: `automation` agent creates schema-validated `automation_proposals` with action type, payload, expected outcome, business rationale, required permission, risk level (`low`/`medium`/`high`/`critical`), and `expires_at`.
- `FR-AUTO-02`: Proposals appear in the Approvals Center for authorized reviewers (`owner` or `approver`).
- `FR-AUTO-03`: Reviewers can approve or reject with optional rationale; decision is immutably recorded in `approval_decisions`.
- `FR-AUTO-04`: Only DB-verified `approved`, non-expired, **allowlisted** actions execute via idempotent handlers (`idempotency_key`).
- `FR-AUTO-05`: MVP allowlisted handlers: `internal.create_notification`, `internal.generate_report`, `internal.flag_dataset_issue`. External integrations are disabled unless explicitly enabled and separately authorized.

### 3.10 Reporting Engine (`FR-RPT`)
- `FR-RPT-01`: Generate structured executive reports containing: executive summary, business problem, data quality overview, KPI table, trends, forecasts, recommendations, methodology, assumptions, evidence references, and limitations.
- `FR-RPT-02`: Export reproducible **PDF** (via `ReportLab`) and **Excel** (via `openpyxl`, with formula neutralization).
- `FR-RPT-03`: Enforce workspace authorization on report viewing and downloads.

### 3.11 Settings & Audit Logs (`FR-SET`, `FR-AUD`)
- `FR-SET-01`: View account info, manage workspace LLM provider configuration (encrypted BYOK keys masked on read), and test provider connectivity.
- `FR-AUD-01`: Append-only `audit_logs` capturing auth events, dataset uploads/deletions, LLM config changes, agent runs, approvals, rejections, executions, and report exports.

---

## 4. Non-Functional Requirements

| Category | Target (MVP) |
| :--- | :--- |
| **Security** | Argon2id/bcrypt, JWT HS256/RS256 with rotating refresh cookies, strict tenant scoping, rate limiting, no arbitrary code execution |
| **Accuracy** | 100% of numerical KPIs, profiling stats, and forecast metrics computed deterministically by backend libraries |
| **Performance** | Profile 100k-row CSV in < 10 s; paginated previews < 300 ms; API P95 (non-LLM) < 500 ms |
| **Reliability** | Bounded LLM retries & timeouts; transactional approval-to-execution gating; graceful degraded states when API keys are absent |
| **Observability** | Structured JSON logs with `request_id`, `workspace_id`, `run_id`; health/readiness endpoints |
| **Accessibility & UX** | Responsive desktop (1280px+) and mobile (375px+) layouts; keyboard navigation; clear loading, empty, and error states |
| **Maintainability** | Typed Pydantic/TypeScript contracts synchronized via OpenAPI; Alembic migrations; automated test suites |

---

## 5. End-to-End Acceptance Criteria (MVP Release Gate)

A user can complete the full vertical slice on real uploaded sales data:
1. Register an account and log in.
2. Create a business workspace.
3. Upload a real CSV and XLSX sales dataset.
4. Inspect reproducible data profiling & quality score.
5. Ask natural-language business questions and receive evidence-backed answers + charts.
6. Run a multi-agent workflow and observe step-by-step execution logs.
7. Generate a forecast (with error metrics & intervals) or see explicit insufficient-data diagnostics.
8. Generate and download a PDF and Excel executive report.
9. Review an AI-generated automation proposal, approve one, reject another, and verify duplicate execution is blocked.
10. Inspect immutable audit logs for every approval, rejection, and execution.
11. Switch LLM provider configuration (`openai` / `gemini` / `anthropic`) without code changes.
12. Deploy cleanly to Render using `render.yaml` and external PostgreSQL + S3-compatible storage.

---

## 6. Approved Baseline Decisions Summary

All Phase 1 decisions (`D1`–`D13`) are locked in accordance with the approved plan:
- Canonical root: `d:\BA_DA`
- Charts: Hybrid (`Recharts` + `Plotly` JSON specs)
- Storage: Local (dev) / S3-compatible R2 or S3 (prod) + Parquet sidecars
- Jobs & progress: DB-backed `jobs` table + SSE (`GET /runs/{id}/events`) with polling fallback
- LLM keys: Server `.env` defaults + optional encrypted workspace BYOK
- Research: Pluggable adapter (`tavily` / `brave`), safe unconfigured state
- Auth: `httpOnly; SameSite=Lax` rotating refresh cookie + 15-min access JWT
- RBAC: `workspace_members` schema from Day 1
- PDF: `ReportLab` + `openpyxl`
- `pgvector`: Deferred post-MVP
- Python: Test on 3.13 first; Dockerfile fallback to 3.12-slim if any native wheel fails.
