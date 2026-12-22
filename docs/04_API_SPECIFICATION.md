# 04 — Nexora AI API Specification

| Field | Value |
| :--- | :--- |
| Base Prefix | `/api/v1` |
| Auth Scheme | `Authorization: Bearer <access_jwt>` + `httpOnly` cookie `nexora_refresh` |
| Content Types | `application/json`, `multipart/form-data` (uploads), `text/event-stream` (SSE), `application/pdf`, `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` |
| OpenAPI Source | Auto-generated at `/openapi.json` (disabled or auth-gated in hardened prod if desired) |

---

## 1. Standard Conventions

### 1.1 Pagination
List endpoints accept `?limit=20&offset=0` (max `limit=100`) and return:
```json
{
  "items": [],
  "total": 42,
  "limit": 20,
  "offset": 0
}
```

### 1.2 Standard Error Envelope
All non-2xx responses use:
```json
{
  "error": {
    "code": "PROPOSAL_EXPIRED",
    "message": "This automation proposal expired and can no longer be approved.",
    "details": {}
  },
  "request_id": "req_01j..."
}
```

Common HTTP codes: `400` validation/domain error, `401` unauthenticated, `403` insufficient role/tenant mismatch, `404` resource not found, `409` duplicate/conflict/idempotency violation, `413` payload too large, `422` Pydantic schema error, `429` rate limit exceeded, `502` upstream LLM/research failure, `503` readiness dependency down.

### 1.3 Role Permission Legend
- `public`: No auth required
- `auth`: Any authenticated user
- `viewer+`: `viewer`, `approver`, `editor`, `owner`
- `editor+`: `editor`, `owner`
- `approver+`: `approver`, `owner`
- `owner`: `owner` only

---

## 2. Endpoint Reference

### 2.1 Health
| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health/live` | `public` | Liveness check (`200 {"status": "ok"}`) |
| `GET` | `/api/v1/health/ready` | `public` | Verifies PostgreSQL connectivity & storage accessibility |

### 2.2 Authentication
| Method | Path | Access | Request / Notes | Response |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | `public` | `{email, full_name, password}` | `201` User + access JWT + sets `nexora_refresh` cookie |
| `POST` | `/api/v1/auth/login` | `public` | `{email, password}` (rate limited) | `200` User + access JWT + sets `nexora_refresh` cookie |
| `POST` | `/api/v1/auth/refresh` | `cookie` | Rotates refresh token; reuse revokes family | `200` `{access_token, token_type, expires_in}` |
| `POST` | `/api/v1/auth/logout` | `auth` | Revokes refresh token family + clears cookie | `204` |
| `GET` | `/api/v1/auth/me` | `auth` | Current user profile | `200` `UserResponse` |

### 2.3 Workspaces & Members
| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/workspaces` | `auth` | List workspaces where caller is a member |
| `POST` | `/api/v1/workspaces` | `auth` | Create workspace (`{name, industry?, description?}`); caller becomes `owner` |
| `GET` | `/api/v1/workspaces/{workspace_id}` | `viewer+` | Get workspace details & caller role |
| `PATCH` | `/api/v1/workspaces/{workspace_id}` | `owner` | Update workspace metadata |
| `DELETE` | `/api/v1/workspaces/{workspace_id}` | `owner` | Delete workspace and cascade records |
| `GET` | `/api/v1/workspaces/{workspace_id}/members` | `viewer+` | List members |
| `POST` | `/api/v1/workspaces/{workspace_id}/members` | `owner` | Add member by email & role |
| `DELETE` | `/api/v1/workspaces/{workspace_id}/members/{member_id}` | `owner` | Remove member (cannot remove last owner) |

### 2.4 Datasets & Profiling
| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/workspaces/{workspace_id}/datasets/upload` | `editor+` | Multipart upload (`file`, `name?`, `description?`). Validates, converts to Parquet, profiles, returns `201` |
| `GET` | `/api/v1/workspaces/{workspace_id}/datasets` | `viewer+` | Paginated list of datasets with latest version metadata & quality score |
| `GET` | `/api/v1/datasets/{dataset_id}` | `viewer+` | Dataset detail + version history |
| `DELETE` | `/api/v1/datasets/{dataset_id}` | `editor+` | Delete dataset and associated storage objects |
| `GET` | `/api/v1/datasets/{dataset_id}/profile` | `viewer+` | Full `DatasetProfile` JSON (`?version_id=`) |
| `GET` | `/api/v1/datasets/{dataset_id}/preview` | `viewer+` | Paginated tabular rows (`?version_id=&limit=50&offset=0`) |

### 2.5 Deterministic Analytics & Conversational BI
| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/workspaces/{workspace_id}/kpis` | `viewer+` | Real computed workspace KPIs (optional `?dataset_id=`) |
| `POST` | `/api/v1/datasets/{dataset_id}/query-plan` | `viewer+` | Execute a validated `QueryPlan` directly (deterministic, no LLM) |
| `POST` | `/api/v1/workspaces/{workspace_id}/bi/ask` | `editor+` | Conversational BI question (`{dataset_id, version_id?, question}`) returning narrative, `analytical_query_ids`, KPIs, and Plotly `chart_spec` |
| `GET` | `/api/v1/workspaces/{workspace_id}/queries` | `viewer+` | History of `analytical_queries` |

**Example `QueryPlan` schema:**
```json
{
  "dataset_version_id": "uuid",
  "metrics": [{"column": "revenue", "agg": "sum", "alias": "total_revenue"}],
  "group_by": ["region"],
  "filters": [{"column": "order_date", "op": "gte", "value": "2026-01-01"}],
  "order_by": [{"field": "total_revenue", "direction": "desc"}],
  "limit": 20,
  "chart_hint": "bar"
}
```
Allowlisted `agg`: `sum`, `mean`, `median`, `min`, `max`, `count`, `nunique`, `std`.
Allowlisted `op`: `eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `in`, `contains`, `is_null`, `not_null`.

### 2.6 Forecasting
| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/datasets/{dataset_id}/forecasts` | `editor+` | Run time-series validation & forecast (`{version_id?, date_column, target_column, frequency?, horizon, model_strategy?}`) |
| `GET` | `/api/v1/workspaces/{workspace_id}/forecasts` | `viewer+` | List forecast runs |
| `GET` | `/api/v1/forecasts/{forecast_id}` | `viewer+` | Detailed forecast series, intervals, metrics, assumptions |

### 2.7 Multi-Agent Runs & SSE
| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/workspaces/{workspace_id}/runs` | `editor+` | Launch LangGraph workflow (`{objective, dataset_id?, version_id?, requested_agents?}`) → `202 Accepted` |
| `GET` | `/api/v1/workspaces/{workspace_id}/runs` | `viewer+` | Paginated agent run history |
| `GET` | `/api/v1/runs/{run_id}` | `viewer+` | Run detail + ordered `agent_steps` + `research_sources` + cited IDs |
| `GET` | `/api/v1/runs/{run_id}/events` | `viewer+` | SSE stream emitting `step_started`, `step_completed`, `proposal_created`, `run_completed`, `run_failed`, `heartbeat` |
| `POST` | `/api/v1/runs/{run_id}/cancel` | `editor+` | Request cancellation of queued/running job |

### 2.8 Automation Proposals & Human Approvals
| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/workspaces/{workspace_id}/proposals` | `viewer+` | Filterable list (`?status=&risk_level=`) |
| `GET` | `/api/v1/proposals/{proposal_id}` | `viewer+` | Full proposal + approval decision + executions |
| `POST` | `/api/v1/proposals/{proposal_id}/approve` | `approver+` | Body: `{rationale?}`. Transactional DB gate → queues idempotent execution |
| `POST` | `/api/v1/proposals/{proposal_id}/reject` | `approver+` | Body: `{rationale}` (required). Records immutable rejection |
| `GET` | `/api/v1/proposals/{proposal_id}/executions` | `viewer+` | Execution attempts, status, output/error |
| `POST` | `/api/v1/executions/{execution_id}/retry` | `approver+` | Retry failed execution respecting `max_attempts` and `idempotency_key` |

### 2.9 Reports
| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/workspaces/{workspace_id}/reports` | `editor+` | Generate report from `agent_run_id` and/or `dataset_version_id` |
| `GET` | `/api/v1/workspaces/{workspace_id}/reports` | `viewer+` | List reports |
| `GET` | `/api/v1/reports/{report_id}` | `viewer+` | Structured report JSON |
| `GET` | `/api/v1/reports/{report_id}/download` | `viewer+` | `?format=pdf` or `?format=xlsx` (streams file with `Content-Disposition: attachment`) |

### 2.10 Settings, Notifications & Audit
| Method | Path | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/workspaces/{workspace_id}/llm-config` | `viewer+` | Active & available LLM providers (API keys **always masked**) |
| `PUT` | `/api/v1/workspaces/{workspace_id}/llm-config` | `owner` | Set provider, model, optional BYOK key (encrypted at rest) |
| `POST` | `/api/v1/workspaces/{workspace_id}/llm-config/test` | `owner` | Send lightweight structured ping to verify connectivity |
| `GET` | `/api/v1/workspaces/{workspace_id}/notifications` | `viewer+` | List workspace/user notifications |
| `POST` | `/api/v1/notifications/{notification_id}/read` | `viewer+` | Mark notification read |
| `GET` | `/api/v1/workspaces/{workspace_id}/audit-logs` | `owner` | Paginated, filterable immutable audit log (`?action=&actor_type=&from=&to=`) |

---

## 3. Contract Synchronization Rule
Frontend TypeScript types in `frontend/src/types/` must mirror the FastAPI Pydantic schemas. Any breaking backend change requires updating this document and the frontend types in the same milestone.
