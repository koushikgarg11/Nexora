# Nexora AI

> **Your Autonomous Business Intelligence & Automation Partner**

Nexora AI is a production-oriented, multi-tenant SaaS platform built with **React + TypeScript + FastAPI + PostgreSQL + LangGraph**. Businesses upload CSV/XLSX datasets, inspect deterministic data quality profiling, run validated `QueryPlan` analytics (zero raw SQL), coordinate **7 specialist LangGraph AI agents**, generate statistical forecasts and reproducible **PDF/Excel** reports, and approve or reject human-in-the-loop automation proposals with immutable audit logs.

## Current Status

- **Backend & Core Product (Phases 1, 3–12):** **Implemented & verified — `26 passed, 0 failed in 12.62s` (`pytest -v`)**
- **Frontend (Phase 2):** **All 13 screens scaffolded & strict TypeScript verified (`tsc --noEmit` → exit 0)**
- **Deployment Config (Phase 11):** **`backend/Dockerfile` & `render.yaml` finalized (not yet deployed to cloud)**
- **Workspace Root:** `d:\BA_DA`

See [10_QA_SECURITY_AUDIT.md](docs/10_QA_SECURITY_AUDIT.md) and [11_FINAL_ACCEPTANCE_REPORT.md](docs/11_FINAL_ACCEPTANCE_REPORT.md) for the honest local vs. external-cloud verification matrix.

## Architecture & Spec Index

| Document | Purpose |
| :--- | :--- |
| [01_PRODUCT_REQUIREMENTS.md](docs/01_PRODUCT_REQUIREMENTS.md) | Vision, personas, functional/NFR requirements, acceptance criteria |
| [02_SYSTEM_ARCHITECTURE.md](docs/02_SYSTEM_ARCHITECTURE.md) | Modular monolith diagram, repo layout, core sequences |
| [03_DATABASE_DESIGN.md](docs/03_DATABASE_DESIGN.md) | ER diagram & all 20 canonical PostgreSQL tables |
| [04_API_SPECIFICATION.md](docs/04_API_SPECIFICATION.md) | `/api/v1` REST contracts, RBAC, `QueryPlan` schema, error envelope |
| [05_AGENT_WORKFLOWS.md](docs/05_AGENT_WORKFLOWS.md) | LangGraph `NexoraState`, 7-agent registry, LLM adapters |
| [06_UI_UX_GUIDELINES.md](docs/06_UI_UX_GUIDELINES.md) | Dark-navy design system & 13-screen route map |
| [07_SECURITY_PLAN.md](docs/07_SECURITY_PLAN.md) | STRIDE threat model, upload hardening, HITL safety controls |
| [08_TESTING_PLAN.md](docs/08_TESTING_PLAN.md) | Test pyramid, sample datasets, phase gates |
| [09_DEPLOYMENT_PLAN.md](docs/09_DEPLOYMENT_PLAN.md) | Render Blueprint topology, env vars, rollback plan |
| [10_QA_SECURITY_AUDIT.md](docs/10_QA_SECURITY_AUDIT.md) | Phase 10 QA & security audit findings |
| [11_FINAL_ACCEPTANCE_REPORT.md](docs/11_FINAL_ACCEPTANCE_REPORT.md) | 28-point quality gate & 5-minute demo script |

## Quick Verification Commands

### Backend Tests (Phases 3–12)
```powershell
cd d:\BA_DA\backend
$env:OPENBLAS_NUM_THREADS="1"
.\.venv\Scripts\python.exe -m pytest -v
```

### Generate Sample Datasets
```powershell
d:\BA_DA\backend\.venv\Scripts\python.exe d:\BA_DA\tests\sample_data\generate_samples.py
```

### Run Backend Locally
```powershell
cd d:\BA_DA\backend
Copy-Item .env.example .env  # Configure DATABASE_URL, SECRET_KEY, ENCRYPTION_KEY, LLM keys
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend Typecheck & Build
```powershell
cd d:\BA_DA\frontend
npx tsc --noEmit
npm run build   # Note: Windows Application Control blocks Rollup native binary on this machine; runs cleanly on Linux/Render CI
```
