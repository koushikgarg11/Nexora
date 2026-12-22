# 02 — Nexora AI System Architecture

| Field | Value |
| :--- | :--- |
| Document Version | `1.0.0` (Phase 1 Baseline) |
| Last Updated | `2026-12-22` |
| Consistency Reference | `01_PRODUCT_REQUIREMENTS.md`, `03_DATABASE_DESIGN.md`, `04_API_SPECIFICATION.md`, `05_AGENT_WORKFLOWS.md` |

---

## 1. High-Level Architecture

Nexora AI follows a **modular monolith backend** paired with a **SPA frontend**, separated cleanly along domain boundaries so compute-intensive tasks (profiling, forecasting, LangGraph orchestration) can be extracted into dedicated workers post-MVP without rewriting business logic.

```mermaid
flowchart TB
  subgraph Client["Frontend SPA (Render Static Site)"]
    UI["React 18+ / TypeScript / Vite / Tailwind"]
    TQ["TanStack Query + Auth Context"]
    VIZ["Recharts (KPIs) + Plotly Spec Renderer"]
  end

  subgraph Backend["FastAPI Modular Monolith (Render Web Service)"]
    GW["CORS + Security Headers + Rate Limiter + Request ID"]
    AUTH["Auth & RBAC Dependency Layer"]
    ROUTERS["REST Routers (/api/v1/*) + SSE Stream"]
    SVC["Domain Services (Datasets, BI, Forecasting, Automation, Reports)"]
    JOBS["DB-Backed Async Job Runner"]
  end

  subgraph Engine["Deterministic Analytics Engine (No LLM)"]
    VAL["File Validator (MIME, Size, Rows, Zip-bomb)"]
    PROF["Polars / Pandas Profiler & Quality Scorer"]
    QPLAN["QueryPlan Validator & Parameterized Executor"]
    FCST["Statsmodels / Scikit-learn Forecast Engine"]
    EXP["ReportLab (PDF) & openpyxl (XLSX) Builders"]
  end

  subgraph AI["LangGraph Multi-Agent Orchestration"]
    ORCH["Orchestrator"]
    DA["Data Analyst"]
    BI["BI Analyst"]
    FA["Forecasting"]
    BRA["Business Research"]
    AA["Automation"]
    RA["Reporting"]
    LLM["Unified LLM Adapter (OpenAI | Gemini | Anthropic)"]
  end

  subgraph External["Persistence & Integrations"]
    PG[("Render PostgreSQL\n(App Tables + Audit + Checkpoints)")]
    OBJ[("Object Storage\n(Dev: Local FS | Prod: S3/R2)\nRaw Files + Parquet + Reports")]
    SEARCH["Approved Search API\n(Tavily / Brave)"]
    LLMS["LLM Provider APIs\n(OpenAI / Google / Anthropic)"]
  end

  UI --> TQ --> GW --> AUTH --> ROUTERS --> SVC
  UI --> VIZ
  SVC --> VAL & PROF & QPLAN & FCST & EXP
  SVC --> JOBS
  JOBS --> ORCH
  ROUTERS --> ORCH
  ORCH --> DA & BI & FA & BRA & AA & RA
  DA --> PROF
  BI --> QPLAN
  FA --> FCST
  BRA --> SEARCH
  AA --> SVC
  RA --> EXP
  ORCH & DA & BI & FA & BRA & AA & RA --> LLM --> LLMS
  SVC --> PG
  AI --> PG
  VAL & EXP --> OBJ
```

---

## 2. Repository & Module Layout

```text
d:\BA_DA\
├── .agent/
│   └── rules.md
├── docs/
│   ├── 01_PRODUCT_REQUIREMENTS.md
│   ├── 02_SYSTEM_ARCHITECTURE.md
│   ├── 03_DATABASE_DESIGN.md
│   ├── 04_API_SPECIFICATION.md
│   ├── 05_AGENT_WORKFLOWS.md
│   ├── 06_UI_UX_GUIDELINES.md
│   ├── 07_SECURITY_PLAN.md
│   ├── 08_TESTING_PLAN.md
│   └── 09_DEPLOYMENT_PLAN.md
├── backend/
│   ├── alembic/                  # Database migrations (Phase 3)
│   ├── app/
│   │   ├── main.py               # FastAPI app factory
│   │   ├── core/                 # config, security, logging, errors, rate_limit
│   │   ├── db/                   # session, base, models
│   │   ├── api/v1/               # routers & dependencies
│   │   ├── schemas/              # Pydantic request/response DTOs
│   │   ├── storage/              # StorageBackend (LocalStorage, S3Storage)
│   │   ├── analytics/            # validator, profiler, quality, query_plan, forecasting
│   │   ├── llm/                  # provider interface, openai/gemini/anthropic adapters, token tracking
│   │   ├── agents/               # LangGraph state, checkpointer, 7 agents, prompts, tool wrappers
│   │   ├── automation/           # proposal validator, approval service, allowlisted handlers
│   │   ├── reporting/            # ReportLab PDF builder, openpyxl Excel builder
│   │   └── services/             # workspace, dataset, job, audit, notification services
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── api/                  # typed fetch client, TanStack Query hooks
│   │   ├── components/           # design system primitives, layout, charts
│   │   ├── features/             # domain screens (auth, dashboard, datasets, bi, agents, etc.)
│   │   ├── fixtures/             # isolated dev-only fixtures (gated by VITE_USE_DEV_FIXTURES)
│   │   ├── routes/               # React Router definitions + ProtectedRoute
│   │   └── types/                # shared TypeScript API types
│   └── package.json
├── tests/
│   ├── sample_data/              # clean, dirty, mixed-type, empty, large test CSV/XLSX
│   ├── backend/                  # pytest unit & integration tests
│   └── e2e/                      # Playwright end-to-end tests
├── README.md
└── render.yaml
```

---

## 3. Core Architectural Flows

### 3.1 Dataset Upload & Profiling Sequence

```mermaid
sequenceDiagram
  autonumber
  actor U as User
  participant FE as React Frontend
  participant API as FastAPI (/datasets/upload)
  participant VAL as FileValidator
  participant OBJ as StorageBackend
  participant PROF as ProfilerEngine
  participant DB as PostgreSQL

  U->>FE: Select CSV/XLSX file
  FE->>API: POST multipart/form-data
  API->>API: Authenticate JWT & require editor/owner role
  API->>VAL: Check extension, MIME, size <= 25MB, zip ratio
  VAL-->>API: Validated temp stream + SHA-256 checksum
  API->>PROF: Parse, enforce row/col limits, cast schema, write Parquet
  PROF-->>API: Parquet bytes + DatasetProfile JSON + quality_score
  API->>OBJ: Upload raw file + Parquet sidecar
  OBJ-->>API: storage_key_raw, storage_key_parquet
  API->>DB: Transaction: insert datasets, dataset_versions, dataset_profiles, audit_logs
  DB-->>API: Committed IDs
  API-->>FE: 201 Created (Dataset + version + profile summary)
```

### 3.2 Conversational BI Safe Query Flow (Zero Raw SQL Execution)

```mermaid
sequenceDiagram
  autonumber
  actor U as User
  participant FE as Frontend
  participant API as FastAPI (/bi/ask)
  participant ORCH as Orchestrator / BI Agent
  participant QVAL as QueryPlan Validator
  participant EXEC as Polars/Pandas Executor
  participant DB as PostgreSQL

  U->>FE: "Why did revenue drop in Q3?"
  FE->>API: POST /workspaces/{id}/bi/ask
  API->>ORCH: Send question + dataset schema/profile summary (NOT raw rows)
  ORCH-->>QVAL: Structured QueryPlan JSON (metrics, dims, filters, time_compare)
  QVAL->>QVAL: Verify columns exist, ops allowlisted, limits bounded
  QVAL->>EXEC: Execute parameterized plan on Parquet sidecar
  EXEC-->>DB: Persist analytical_queries row (result_json, chart_spec, query_hash)
  EXEC-->>ORCH: Grounded result rows + query_id
  ORCH-->>API: Narrative citing [query_id] + chart_spec + KPI summary
  API->>DB: Persist agent_runs & agent_steps
  API-->>FE: 200 OK (answer, citations, chart_spec, analytical_query_ids)
```

### 3.3 Human-in-the-Loop Automation Gate

1. `automation` agent outputs a structured `ProposalDraft` schema (never an execution command).
2. `AutomationService` validates the action name against `ALLOWLISTED_ACTIONS`, validates JSON payload against the action's strict Pydantic schema, assigns/validates risk classification, computes `expires_at`, and persists `automation_proposals` with `status = 'pending_approval'`.
3. Only a user with `owner` or `approver` role in the same workspace can call `POST /proposals/{id}/approve` or `/reject`.
4. Approval executes inside a single PostgreSQL transaction using `SELECT ... FOR UPDATE`:
   - Confirm `status == 'pending_approval'` and `expires_at > now()`.
   - Confirm caller role is `owner` or `approver`.
   - Insert immutable `approval_decisions` row (`decision = 'approved'`).
   - Update proposal `status = 'approved'` and create unique `action_executions` record (`idempotency_key`).
   - Append `audit_logs` record.
5. Worker executes the allowlisted Python handler with validated payload, records `succeeded` or `failed` + output/error JSON, updates proposal status (`executed` or `failed`), and writes final `audit_logs` entry.
6. Retries respect `idempotency_key` so duplicate execution is impossible.

---

## 4. Storage, State & Scaling Design

| Concern | Dev Environment | Production (Render) |
| :--- | :--- | :--- |
| Relational DB | Local PostgreSQL 16/17 (or Docker) | Render Managed PostgreSQL |
| LangGraph Checkpoints | PostgreSQL checkpointer (`langgraph-checkpoint-postgres`) | Same Render PostgreSQL instance |
| Uploaded Raw & Parquet Files | `LOCAL_STORAGE_PATH` (`./var/storage`) | S3-compatible bucket (Cloudflare R2 or AWS S3) |
| Report Artifacts (PDF/XLSX) | `LOCAL_STORAGE_PATH/reports` | S3-compatible bucket (`reports/{workspace_id}/...`) |
| Async Jobs | In-process worker polling `jobs` table (`SKIP LOCKED`) | Dedicated Render Background Worker using identical `jobs` table (or Redis/ARQ post-MVP) |
| Real-time Progress | FastAPI SSE streaming `agent_steps` updates | Same SSE endpoint with heartbeat pings (`15s`) + client polling fallback |

---

## 5. Key Interface Contracts (Abstraction Boundaries)

To keep modules swappable and testable:
- **`StorageBackend`**: `put(key, bytes, content_type)`, `get(key) -> bytes`, `delete(key)`, `exists(key)`.
- **`LLMProvider`**: `generate_structured(messages, response_schema, model, timeout, metadata) -> StructuredResult`, `health_check() -> bool`.
- **`ResearchProvider`**: `search(query, max_results, recency_days) -> list[ResearchHit]`, `is_configured() -> bool`.
- **`ActionHandler`**: `action_type: str`, `payload_schema: type[BaseModel]`, `risk_floor: RiskLevel`, `execute(ctx, payload) -> dict`.
- **`ReportExporter`**: `render_pdf(report_doc) -> bytes`, `render_xlsx(report_doc) -> bytes`.

---

## 6. Cross-Cutting Concerns

- **Error Envelope:** Uniform RFC-like JSON error shape across all FastAPI routes (`error.code`, `error.message`, `error.details`, `request_id`).
- **Logging:** `structlog` JSON output with correlation IDs; automatic redaction of `authorization`, `cookie`, `password`, `api_key`, and token fields.
- **Configuration:** Single `pydantic-settings` `Settings` class; fails fast on missing critical production secrets (`SECRET_KEY`, `ENCRYPTION_KEY`, `DATABASE_URL`).
- **Timezone:** All timestamps stored and serialized in UTC ISO-8601 (`Z`).
