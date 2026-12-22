# 08 — Nexora AI Testing & Quality Assurance Plan

| Field | Value |
| :--- | :--- |
| Backend Test Runner | `pytest` + `pytest-asyncio` + `pytest-cov` + `httpx` |
| Frontend Test Runner | `Vitest` + React Testing Library |
| End-to-End Testing | `Playwright` (desktop `1440x900` + mobile `390x844`) |
| Coverage Target (MVP) | ≥ 80% backend core services/analytics/security; critical UI flows covered |

---

## 1. Test Pyramid & Categories

| Category | Scope | Key Assertions | Tooling |
| :--- | :--- | :--- | :--- |
| **Unit** | Profiler math, quality score, `QueryPlan` validator, forecasting error metrics, LLM output parsing, Fernet encryption, formula neutralization | Exact numeric accuracy, boundary handling, schema rejection | `pytest` |
| **Integration (API + DB)** | Auth lifecycle, refresh rotation, RBAC, workspace isolation, CSV/XLSX upload → Parquet → profile, transactional approvals, report exports | Real PostgreSQL (or isolated test DB), HTTP status codes, error envelope, DB constraints | `pytest` + `httpx` |
| **Agent Evaluation** | All 7 agents with mocked deterministic LLM adapters + optional live smoke test | Routing correctness, valid structured outputs, zero fabricated numbers/URLs, graceful fallback on provider errors | `pytest` (golden fixtures) |
| **Security & Isolation** | IDOR across 2 users/workspaces, viewer privilege denial, oversized/zip-bomb files, prompt injection, duplicate approval replay, expired proposals | Zero unauthorized access, zero unapproved executions, masked secrets | `pytest` |
| **Frontend Component** | Auth forms, upload validation, approval modal, empty/loading/error states, dev fixture banner | Accessible roles, disabled states, error rendering | `Vitest` |
| **End-to-End (E2E)** | Full user journey (Phase 12 flow) from register → upload → profile → BI Q&A → forecast → report PDF/XLSX → approve/reject → audit logs | Desktop + mobile responsiveness, zero console errors, zero 5xx responses | `Playwright` |
| **Performance** | 100k-row CSV profiling, paginated previews, concurrent approval requests | Profiling < 10 s, preview < 300 ms, exactly 1 execution under race | `pytest` benchmark |

---

## 2. Standard Sample Datasets (`tests/sample_data/`)

Created in Phase 4 and reused across all later phases:
1. **`sales_clean.csv`** — 24 months of daily/monthly multi-region sales (`order_date`, `region`, `product_sku`, `category`, `units_sold`, `unit_price`, `revenue`, `cost`, `customer_id`). Powers BI Q&A, forecasting, and E2E demo.
2. **`sales_dirty.xlsx`** — Multi-sheet workbook with missing values, duplicate rows, inconsistent date strings, extreme outliers, and leading-space categories. Tests quality scoring & outlier detection.
3. **`mixed_types.csv`** — Columns mixing numeric strings, currency symbols, booleans, and null tokens (`N/A`, `-`, `""`). Tests safe type inference.
4. **`empty_headers_only.csv`** — Header row with 0 data rows, and a 0-byte file test. Tests graceful validation errors.
5. **`short_series.csv`** — Only 4 monthly rows. Tests forecasting `insufficient_data` guardrails.
6. **`large_sales_100k.csv`** — Generated deterministically by test fixture script (not committed raw if large). Tests chunked profiling memory and latency.
7. **`formula_injection.csv`** — Contains `=SUM(1,1)` and `@CMD` cells to verify Excel export sanitization.

---

## 3. Golden Acceptance Checks by Phase

| Phase | Gate Checks |
| :--- | :--- |
| **Phase 2 (Frontend)** | `npm run build` & `tsc --noEmit` succeed; all 13 routes render without console errors |
| **Phase 3 (Backend)** | `alembic upgrade head` & downgrade/upgrade clean; register, login, refresh rotation, logout, cross-user 403/404 pass |
| **Phase 4 (Analytics)** | Reproducible profiling metrics match hand-computed Pandas/NumPy ground truth across clean, dirty, mixed, empty, large files |
| **Phase 5 (Core Agents)** | Swapping `openai` ↔ `gemini` ↔ `anthropic` adapter config requires 0 agent code changes; cost/tokens recorded |
| **Phase 6 (Advanced Agents)** | Forecasting rejects short series; Research handles missing key cleanly; Automation creates only allowlisted proposals |
| **Phase 7 (Conversational BI)** | Unknown columns/raw SQL rejected; every numeric claim maps to an `analytical_queries.id` |
| **Phase 8 (HITL Automation)** | Approval executes once; second call returns conflict/idempotent result; rejected & expired proposals never execute; audit log complete |
| **Phase 9 (Reporting)** | Valid non-empty PDF & XLSX downloaded with correct headers; cross-user download denied |
| **Phase 10 (QA Audit)** | Coverage report generated; severity-classified issues register; **0 unresolved Critical/High issues** |

---

## 4. Defect Severity Classification
- **Critical (Blocker):** Cross-tenant data leak, unapproved action execution, secret exposure, arbitrary code execution, broken auth, data corruption.
- **High:** Core user journey broken, inaccurate KPI/forecast math, missing migration, silent swallowed errors.
- **Medium:** Non-critical UI glitch, degraded mobile layout, suboptimal error message, slow query above target.
- **Low:** Minor styling inconsistency, copy typo, nice-to-have refactor.

No release may be marked **production ready** with any open Critical or High defect.
