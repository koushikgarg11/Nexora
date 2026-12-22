# 03 — Nexora AI Database Design

| Field | Value |
| :--- | :--- |
| Database Engine | PostgreSQL 16+ (Render PostgreSQL in production) |
| ORM & Migrations | SQLAlchemy 2.0 (async/sync typed mapped classes) + Alembic |
| Primary Keys | `UUID` (v4, generated app-side or `gen_random_uuid()`) |
| Timestamps | `TIMESTAMPTZ` (UTC) |
| Naming Convention | `snake_case`, plural table names |

> [!NOTE]
> `pgvector` is **deferred post-MVP** to keep initial migrations clean. All embeddings/RAG hooks are reserved as optional future tables (`document_chunks`).

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
  users ||--o{ refresh_tokens : "issues"
  users ||--o{ workspace_members : "belongs_to"
  workspaces ||--o{ workspace_members : "has_members"
  workspaces ||--o{ llm_configs : "configures"
  workspaces ||--o{ datasets : "owns"
  workspaces ||--o{ agent_runs : "runs"
  workspaces ||--o{ reports : "owns"
  workspaces ||--o{ automation_proposals : "governs"
  workspaces ||--o{ jobs : "queues"
  workspaces ||--o{ notifications : "sends"
  workspaces ||--o{ audit_logs : "records"

  datasets ||--o{ dataset_versions : "versions"
  dataset_versions ||--o| dataset_profiles : "profiled_by"
  dataset_versions ||--o{ analytical_queries : "queried_by"
  dataset_versions ||--o{ forecast_runs : "forecasted_by"

  agent_runs ||--o{ agent_steps : "contains"
  agent_runs ||--o{ analytical_queries : "cites"
  agent_runs ||--o{ forecast_runs : "triggers"
  agent_runs ||--o{ research_sources : "attributes"
  agent_runs ||--o{ automation_proposals : "drafts"
  agent_runs ||--o{ reports : "feeds"

  automation_proposals ||--o{ approval_decisions : "reviewed_by"
  automation_proposals ||--o{ action_executions : "executes"
```

---

## 2. Canonical Table Definitions

### 2.1 Identity & Workspaces

#### `users`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `email` | `VARCHAR(320)` | UNIQUE, NOT NULL | Lowercased before storage |
| `full_name` | `VARCHAR(160)` | NOT NULL | |
| `password_hash` | `VARCHAR(255)` | NOT NULL | Argon2id (or bcrypt) hash |
| `is_active` | `BOOLEAN` | NOT NULL DEFAULT true | |
| `last_login_at` | `TIMESTAMPTZ` | NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `refresh_tokens`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `user_id` | `UUID` | FK → `users.id` ON DELETE CASCADE, NOT NULL | |
| `family_id` | `UUID` | NOT NULL, INDEX | Supports reuse detection & family revocation |
| `token_hash` | `VARCHAR(128)` | UNIQUE, NOT NULL | SHA-256 of opaque refresh token |
| `expires_at` | `TIMESTAMPTZ` | NOT NULL | |
| `revoked_at` | `TIMESTAMPTZ` | NULL | |
| `user_agent` | `VARCHAR(255)` | NULL | |
| `ip_address` | `VARCHAR(64)` | NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `workspaces`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `name` | `VARCHAR(160)` | NOT NULL | |
| `slug` | `VARCHAR(180)` | NOT NULL | Unique per owner or global suffix |
| `industry` | `VARCHAR(120)` | NULL | Optional business context |
| `description` | `TEXT` | NULL | |
| `created_by` | `UUID` | FK → `users.id`, NOT NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `workspace_members`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | |
| `user_id` | `UUID` | FK → `users.id` ON DELETE CASCADE, NOT NULL | |
| `role` | `VARCHAR(20)` | NOT NULL CHECK (`owner`,`editor`,`approver`,`viewer`) | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
- **Unique Constraint:** `(workspace_id, user_id)`

#### `llm_configs`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | |
| `provider` | `VARCHAR(20)` | NOT NULL CHECK (`openai`,`gemini`,`anthropic`) | |
| `model_name` | `VARCHAR(100)` | NOT NULL | e.g., `gpt-4.1-mini`, `gemini-2.5-flash`, `claude-sonnet-4-5` |
| `api_key_encrypted` | `TEXT` | NULL | Fernet-encrypted BYOK key; NULL uses server default |
| `key_hint` | `VARCHAR(16)` | NULL | Masked suffix (e.g., `...9f3a`) |
| `is_active` | `BOOLEAN` | NOT NULL DEFAULT true | One active default per workspace |
| `temperature` | `NUMERIC(3,2)` | NOT NULL DEFAULT 0.10 | |
| `max_tokens` | `INTEGER` | NOT NULL DEFAULT 4096 | |
| `timeout_seconds` | `INTEGER` | NOT NULL DEFAULT 60 | |
| `updated_by` | `UUID` | FK → `users.id`, NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |
- **Partial Unique Index:** `UNIQUE (workspace_id) WHERE is_active = true`

---

### 2.2 Datasets & Analytics

#### `datasets`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | INDEX |
| `name` | `VARCHAR(200)` | NOT NULL | |
| `description` | `TEXT` | NULL | |
| `status` | `VARCHAR(24)` | NOT NULL CHECK (`uploading`,`ready`,`error`,`deleted`) | |
| `current_version_id` | `UUID` | NULL | Points to latest `dataset_versions.id` |
| `created_by` | `UUID` | FK → `users.id`, NOT NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `dataset_versions`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `dataset_id` | `UUID` | FK → `datasets.id` ON DELETE CASCADE, NOT NULL | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | Denormalized for fast tenant scoping |
| `version_number` | `INTEGER` | NOT NULL | Incremental per dataset |
| `original_filename` | `VARCHAR(255)` | NOT NULL | Sanitized display name |
| `file_format` | `VARCHAR(10)` | NOT NULL CHECK (`csv`,`xlsx`) | |
| `file_size_bytes` | `BIGINT` | NOT NULL | |
| `checksum_sha256` | `CHAR(64)` | NOT NULL | |
| `row_count` | `INTEGER` | NOT NULL | |
| `column_count` | `INTEGER` | NOT NULL | |
| `storage_key_raw` | `VARCHAR(512)` | NOT NULL | |
| `storage_key_parquet` | `VARCHAR(512)` | NOT NULL | |
| `schema_json` | `JSONB` | NOT NULL | Canonical column names & types |
| `uploaded_by` | `UUID` | FK → `users.id`, NOT NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
- **Unique Constraint:** `(dataset_id, version_number)`

#### `dataset_profiles`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `dataset_version_id` | `UUID` | UNIQUE, FK → `dataset_versions.id` ON DELETE CASCADE, NOT NULL | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | |
| `quality_score` | `NUMERIC(5,2)` | NOT NULL | 0–100 documented rubric |
| `duplicate_row_count` | `INTEGER` | NOT NULL | |
| `missing_cell_ratio` | `NUMERIC(6,5)` | NOT NULL | 0–1 |
| `date_columns_json` | `JSONB` | NOT NULL | Detected date cols, min/max, inferred freq |
| `columns_json` | `JSONB` | NOT NULL | Per-column stats, types, unique counts, top values, outliers |
| `correlations_json` | `JSONB` | NOT NULL | Numeric Pearson correlation matrix |
| `warnings_json` | `JSONB` | NOT NULL | Data quality flags & recommendations |
| `profile_duration_ms` | `INTEGER` | NOT NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `analytical_queries`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | Cited by agents & reports as evidence |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | |
| `dataset_version_id` | `UUID` | FK → `dataset_versions.id` ON DELETE CASCADE, NOT NULL | |
| `agent_run_id` | `UUID` | FK → `agent_runs.id` ON DELETE SET NULL, NULL | |
| `question` | `TEXT` | NULL | Original natural-language question |
| `query_plan_json` | `JSONB` | NOT NULL | Validated `QueryPlan` DTO |
| `query_hash` | `CHAR(64)` | NOT NULL | Deterministic cache/reproducibility key |
| `result_summary_json` | `JSONB` | NOT NULL | Bounded rows, totals, comparisons |
| `chart_spec_json` | `JSONB` | NULL | Plotly-compatible chart specification |
| `row_count_returned` | `INTEGER` | NOT NULL | |
| `execution_ms` | `INTEGER` | NOT NULL | |
| `created_by` | `UUID` | FK → `users.id`, NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `forecast_runs`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | |
| `dataset_version_id` | `UUID` | FK → `dataset_versions.id` ON DELETE CASCADE, NOT NULL | |
| `agent_run_id` | `UUID` | FK → `agent_runs.id` ON DELETE SET NULL, NULL | |
| `date_column` | `VARCHAR(160)` | NOT NULL | |
| `target_column` | `VARCHAR(160)` | NOT NULL | |
| `frequency` | `VARCHAR(16)` | NOT NULL | `D`, `W`, `M`, `Q`, `Y` |
| `horizon` | `INTEGER` | NOT NULL | |
| `selected_model` | `VARCHAR(40)` | NOT NULL | `naive`, `seasonal_naive`, `ets`, `arima` |
| `status` | `VARCHAR(24)` | NOT NULL CHECK (`completed`,`insufficient_data`,`failed`) | |
| `metrics_json` | `JSONB` | NOT NULL | `mae`, `rmse`, `mape`, baseline comparison |
| `forecast_json` | `JSONB` | NOT NULL | History + predictions + `ci_80` + `ci_95` |
| `assumptions_json` | `JSONB` | NOT NULL | Limitations & imputation notes |
| `created_by` | `UUID` | FK → `users.id`, NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

---

### 2.3 Agents & Research

#### `agent_runs`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | Also serves as LangGraph `thread_id` |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | INDEX |
| `dataset_version_id` | `UUID` | FK → `dataset_versions.id` ON DELETE SET NULL, NULL | |
| `objective` | `TEXT` | NOT NULL | User prompt / business problem |
| `status` | `VARCHAR(24)` | NOT NULL CHECK (`queued`,`running`,`awaiting_approval`,`completed`,`failed`,`cancelled`) | |
| `provider_used` | `VARCHAR(20)` | NULL | `openai`, `gemini`, `anthropic` |
| `model_used` | `VARCHAR(100)` | NULL | |
| `selected_agents_json` | `JSONB` | NOT NULL | Ordered plan from orchestrator |
| `final_output_json` | `JSONB` | NULL | Synthesized response + evidence IDs |
| `total_input_tokens` | `INTEGER` | NOT NULL DEFAULT 0 | |
| `total_output_tokens` | `INTEGER` | NOT NULL DEFAULT 0 | |
| `estimated_cost_usd` | `NUMERIC(10,6)` | NOT NULL DEFAULT 0 | |
| `error_message` | `TEXT` | NULL | |
| `started_at` | `TIMESTAMPTZ` | NULL | |
| `completed_at` | `TIMESTAMPTZ` | NULL | |
| `created_by` | `UUID` | FK → `users.id`, NOT NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `agent_steps`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `agent_run_id` | `UUID` | FK → `agent_runs.id` ON DELETE CASCADE, NOT NULL | INDEX |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | |
| `agent_name` | `VARCHAR(32)` | NOT NULL CHECK (`orchestrator`,`data_analyst`,`bi_analyst`,`forecasting`,`business_research`,`automation`,`reporting`) | |
| `step_order` | `INTEGER` | NOT NULL | |
| `status` | `VARCHAR(20)` | NOT NULL CHECK (`running`,`completed`,`failed`,`skipped`) | |
| `input_json` | `JSONB` | NOT NULL | Redacted / bounded input |
| `output_json` | `JSONB` | NULL | Structured schema output |
| `input_tokens` | `INTEGER` | NOT NULL DEFAULT 0 | |
| `output_tokens` | `INTEGER` | NOT NULL DEFAULT 0 | |
| `latency_ms` | `INTEGER` | NULL | |
| `error_detail` | `TEXT` | NULL | |
| `started_at` | `TIMESTAMPTZ` | NOT NULL | |
| `completed_at` | `TIMESTAMPTZ` | NULL | |

#### `research_sources`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | |
| `agent_run_id` | `UUID` | FK → `agent_runs.id` ON DELETE CASCADE, NOT NULL | |
| `query` | `TEXT` | NOT NULL | |
| `provider` | `VARCHAR(32)` | NOT NULL | `tavily`, `brave` |
| `url` | `TEXT` | NOT NULL | Verified retrieved URL only |
| `title` | `VARCHAR(500)` | NOT NULL | |
| `published_date` | `VARCHAR(40)` | NULL | |
| `snippet` | `TEXT` | NOT NULL | |
| `evidence_type` | `VARCHAR(20)` | NOT NULL CHECK (`verified`,`hypothesis`) | |
| `retrieved_at` | `TIMESTAMPTZ` | NOT NULL | |

---

### 2.4 Human-in-the-Loop Automation, Reports, Jobs & Audit

#### `automation_proposals`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | INDEX |
| `agent_run_id` | `UUID` | FK → `agent_runs.id` ON DELETE SET NULL, NULL | |
| `title` | `VARCHAR(200)` | NOT NULL | |
| `action_type` | `VARCHAR(64)` | NOT NULL | Must be in `ALLOWLISTED_ACTIONS` |
| `payload_json` | `JSONB` | NOT NULL | Validated against action payload schema |
| `business_reason` | `TEXT` | NOT NULL | |
| `expected_outcome` | `TEXT` | NOT NULL | |
| `required_permission` | `VARCHAR(32)` | NOT NULL | e.g., `approver` |
| `risk_level` | `VARCHAR(16)` | NOT NULL CHECK (`low`,`medium`,`high`,`critical`) | |
| `status` | `VARCHAR(24)` | NOT NULL CHECK (`pending_approval`,`approved`,`rejected`,`expired`,`executing`,`executed`,`failed`) | |
| `expires_at` | `TIMESTAMPTZ` | NOT NULL | Default +7 days |
| `idempotency_key` | `VARCHAR(128)` | UNIQUE, NOT NULL | Prevents duplicate proposal/execution |
| `created_by_agent` | `BOOLEAN` | NOT NULL DEFAULT true | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `approval_decisions` *(append-only)*
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `proposal_id` | `UUID` | FK → `automation_proposals.id` ON DELETE CASCADE, NOT NULL | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | |
| `reviewer_id` | `UUID` | FK → `users.id`, NOT NULL | |
| `decision` | `VARCHAR(16)` | NOT NULL CHECK (`approved`,`rejected`) | |
| `rationale` | `TEXT` | NULL | |
| `decided_at` | `TIMESTAMPTZ` | NOT NULL | |
- **Unique Constraint:** `(proposal_id)` — one final human decision per proposal.

#### `action_executions`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `proposal_id` | `UUID` | FK → `automation_proposals.id` ON DELETE CASCADE, NOT NULL | |
| `approval_decision_id` | `UUID` | FK → `approval_decisions.id`, NOT NULL | Proves approval existed |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | |
| `idempotency_key` | `VARCHAR(128)` | UNIQUE, NOT NULL | Blocks duplicate execution |
| `status` | `VARCHAR(20)` | NOT NULL CHECK (`queued`,`running`,`succeeded`,`failed`,`skipped`) | |
| `attempt_count` | `INTEGER` | NOT NULL DEFAULT 0 | |
| `max_attempts` | `INTEGER` | NOT NULL DEFAULT 3 | |
| `result_json` | `JSONB` | NULL | |
| `error_message` | `TEXT` | NULL | |
| `started_at` | `TIMESTAMPTZ` | NULL | |
| `completed_at` | `TIMESTAMPTZ` | NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `reports`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | INDEX |
| `dataset_version_id` | `UUID` | FK → `dataset_versions.id` ON DELETE SET NULL, NULL | |
| `agent_run_id` | `UUID` | FK → `agent_runs.id` ON DELETE SET NULL, NULL | |
| `title` | `VARCHAR(240)` | NOT NULL | |
| `report_json` | `JSONB` | NOT NULL | Full structured sections & citations |
| `storage_key_pdf` | `VARCHAR(512)` | NULL | |
| `storage_key_xlsx` | `VARCHAR(512)` | NULL | |
| `status` | `VARCHAR(20)` | NOT NULL CHECK (`generating`,`ready`,`failed`) | |
| `error_message` | `TEXT` | NULL | |
| `created_by` | `UUID` | FK → `users.id`, NOT NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `jobs`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NULL | |
| `job_type` | `VARCHAR(48)` | NOT NULL | `agent_run`, `execute_action`, `generate_report` |
| `payload_json` | `JSONB` | NOT NULL | |
| `status` | `VARCHAR(20)` | NOT NULL CHECK (`queued`,`running`,`succeeded`,`failed`) | |
| `attempts` | `INTEGER` | NOT NULL DEFAULT 0 | |
| `max_attempts` | `INTEGER` | NOT NULL DEFAULT 3 | |
| `run_after` | `TIMESTAMPTZ` | NOT NULL | Supports backoff retries |
| `locked_at` | `TIMESTAMPTZ` | NULL | |
| `error_message` | `TEXT` | NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `notifications`
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE CASCADE, NOT NULL | |
| `user_id` | `UUID` | FK → `users.id` ON DELETE CASCADE, NULL | NULL = workspace broadcast |
| `severity` | `VARCHAR(16)` | NOT NULL CHECK (`info`,`warning`,`critical`) | |
| `title` | `VARCHAR(200)` | NOT NULL | |
| `body` | `TEXT` | NOT NULL | |
| `metadata_json` | `JSONB` | NULL | e.g., linked dataset/proposal ID |
| `read_at` | `TIMESTAMPTZ` | NULL | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

#### `audit_logs` *(append-only)*
| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | |
| `workspace_id` | `UUID` | FK → `workspaces.id` ON DELETE SET NULL, NULL | NULL for global auth events |
| `actor_user_id` | `UUID` | FK → `users.id` ON DELETE SET NULL, NULL | |
| `actor_type` | `VARCHAR(16)` | NOT NULL CHECK (`user`,`agent`,`system`) | |
| `action` | `VARCHAR(64)` | NOT NULL | e.g., `proposal.approved`, `dataset.uploaded` |
| `resource_type` | `VARCHAR(48)` | NOT NULL | |
| `resource_id` | `VARCHAR(64)` | NULL | |
| `request_id` | `VARCHAR(64)` | NULL | |
| `ip_address` | `VARCHAR(64)` | NULL | |
| `details_json` | `JSONB` | NOT NULL | Redacted context (no secrets/raw PII rows) |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | INDEX |

---

## 3. Indexing & Integrity Strategy

- Composite indexes:
  - `(workspace_id, created_at DESC)` on `datasets`, `agent_runs`, `automation_proposals`, `reports`, `audit_logs`.
  - `(workspace_id, status)` on `automation_proposals`, `agent_runs`.
  - `(status, run_after)` on `jobs` for `FOR UPDATE SKIP LOCKED` polling.
- **Append-only enforcement:** `audit_logs` and `approval_decisions` expose no `UPDATE`/`DELETE` service methods; database role permissions in production may further revoke `UPDATE`/`DELETE`.
- **LangGraph Checkpointer:** Uses `langgraph-checkpoint-postgres` managed tables created via setup hook during app/migration bootstrap.
