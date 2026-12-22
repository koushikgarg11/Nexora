# 09 — Nexora AI Deployment Plan (Render)

| Field | Value |
| :--- | :--- |
| Target Platform | **Render** (Blueprint via `render.yaml`) |
| Services | 1 Static Site (`nexora-frontend`), 1 Docker Web Service (`nexora-backend`), 1 Managed PostgreSQL (`nexora-db`) |
| External Object Storage | S3-compatible bucket (Cloudflare R2 or AWS S3) — **required for durable uploads & reports** |
| Source Control | GitHub repository (`main` branch auto-deploy after QA pass) |

> [!WARNING]
> Render Web Service local filesystems are **ephemeral**. Never rely on local disk for uploaded datasets, Parquet sidecars, or generated reports in production. Configure `STORAGE_BACKEND=s3` with S3/R2 credentials.

---

## 1. Production Deployment Topology

```mermaid
flowchart LR
  User["Browser (HTTPS)"] --> FE["Render Static Site\nnexora-frontend\n(React + Vite Build)"]
  FE -->|"VITE_API_BASE_URL\n(CORS Allowlist)"| BE["Render Web Service\nnexora-backend\n(FastAPI + Uvicorn)"]
  BE --> DB[("Render PostgreSQL\nnexora-db")]
  BE --> S3[("S3-Compatible Storage\n(Cloudflare R2 / AWS S3)\nRaw, Parquet, PDF/XLSX")]
  BE --> LLM["LLM APIs\n(OpenAI / Gemini / Anthropic)"]
  BE --> SEARCH["Research API\n(Tavily / Brave - Optional)"]
```

---

## 2. Environment Variables Reference

### Backend (`nexora-backend`)
| Variable | Required in Prod | Description |
| :--- | :--- | :--- |
| `ENVIRONMENT` | Yes | `production` (enables strict secret validation & secure cookies) |
| `DATABASE_URL` | Yes | Auto-injected from `nexora-db` (`postgresql+psycopg://...`) |
| `SECRET_KEY` | Yes | Random 64-hex-char secret for JWT signing (`openssl rand -hex 32`) |
| `ENCRYPTION_KEY` | Yes | Valid Fernet key for encrypting workspace BYOK API keys |
| `CORS_ORIGINS` | Yes | Comma-separated frontend origins (e.g., `https://nexora-frontend.onrender.com`) |
| `COOKIE_DOMAIN` / `COOKIE_SECURE` | Yes | `COOKIE_SECURE=true`, `COOKIE_SAMESITE=lax` (or `none` if cross-site domains — prefer custom domain same-site!) |
| `STORAGE_BACKEND` | Yes | `s3` (`local` allowed in dev only) |
| `S3_ENDPOINT_URL` | For R2/MinIO | S3-compatible endpoint URL |
| `S3_BUCKET_NAME` | Yes | Private bucket name (block public access) |
| `S3_ACCESS_KEY_ID` | Yes | Bucket access key |
| `S3_SECRET_ACCESS_KEY` | Yes | Bucket secret key |
| `S3_REGION` | Optional | Defaults to `auto` (R2) or region code (AWS) |
| `DEFAULT_LLM_PROVIDER` | Optional | `openai`, `gemini`, or `anthropic` |
| `OPENAI_API_KEY` | Optional | Server default OpenAI key |
| `GEMINI_API_KEY` | Optional | Server default Google Gemini key |
| `ANTHROPIC_API_KEY` | Optional | Server default Anthropic key |
| `RESEARCH_PROVIDER` | Optional | `tavily`, `brave`, or `none` |
| `TAVILY_API_KEY` / `BRAVE_API_KEY` | Optional | Search provider API key |
| `MAX_UPLOAD_SIZE_MB` | Optional | Default `25` |
| `MAX_UPLOAD_ROWS` | Optional | Default `250000` |
| `ENABLE_EXTERNAL_AUTOMATIONS` | Optional | Default `false` (must remain `false` for MVP) |
| `LOG_LEVEL` | Optional | Default `INFO` |
| `SENTRY_DSN` | Optional | Error monitoring hook |

### Frontend (`nexora-frontend`)
| Variable | Required in Prod | Description |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | Yes | Full backend API URL (e.g., `https://nexora-backend.onrender.com/api/v1`) |
| `VITE_USE_DEV_FIXTURES` | Yes | Must be `false` in production |

---

## 3. Cookie & Domain Strategy
Because refresh tokens use `httpOnly` cookies:
- **Best setup:** Custom domain with subdomains sharing a registrable site (e.g., `app.nexora-ai.com` + `api.nexora-ai.com`) using `SameSite=Lax; Secure`.
- **Render default `*.onrender.com` setup:** Frontend and backend sit on different origins (`onrender.com` is on the Public Suffix List). Configure `COOKIE_SAMESITE=none; COOKIE_SECURE=true` with strict `CORS_ORIGINS` **or** configure a Render Static Site rewrite proxy for `/api/*` → backend URL so cookies stay first-party. (First-party rewrite proxy is preferred for reliability across Safari/iOS.)

---

## 4. Database Migration & Startup Strategy
- Backend container runs `alembic upgrade head` via Render's `preDeployCommand` (ensures migrations finish once before new instances receive traffic, avoiding race conditions across replicas).
- Health check path: `/api/v1/health/live` (liveness) and manual smoke check against `/api/v1/health/ready` (DB + storage).

---

## 5. Manual Production Deployment Checklist (Phase 11 Gate)
1. Confirm all Phase 10 Critical/High QA findings are resolved and pushed to GitHub.
2. Provision private S3-compatible bucket (R2 or AWS S3) and scoped IAM key.
3. Generate fresh `SECRET_KEY` and `ENCRYPTION_KEY` (never reuse dev values).
4. In Render, import `render.yaml` Blueprint and fill all `sync: false` secrets.
5. Verify `nexora-db` provisions and `alembic upgrade head` succeeds.
6. Verify `GET /api/v1/health/ready` returns `200 OK`.
7. Set `VITE_API_BASE_URL` and `VITE_USE_DEV_FIXTURES=false` on `nexora-frontend`, trigger build.
8. Run Phase 12 end-to-end smoke test against live production URL (register, upload sample sales CSV, profile, BI question, forecast, PDF/XLSX export, approve/reject, audit log).

---

## 6. Rollback Plan
- **Application rollback:** Render Dashboard → service → Deploys → Roll back to previous green deploy.
- **Database rollback:** Take Render PostgreSQL backup/snapshot before destructive migrations. Prefer additive (expand-and-contract) Alembic migrations so older app builds remain compatible during rollback.
