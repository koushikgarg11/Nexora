# 07 — Nexora AI Security Plan & Threat Model

| Field | Value |
| :--- | :--- |
| Security Posture | Defense-in-depth, zero trust for LLM outputs and uploaded files |
| Reference Standards | OWASP ASVS L2 (baseline controls), OWASP Top 10 for LLM Applications |
| Last Updated | `2026-12-22` |

---

## 1. Threat Model (STRIDE Summary)

| Threat Category | Concrete Scenario | Mitigation Control | Verification Test |
| :--- | :--- | :--- | :--- |
| **Spoofing** | Forged or stolen JWT; replayed refresh token | Short-lived access JWT (15m), `httpOnly; Secure; SameSite=Lax` opaque refresh token hashed (SHA-256) in DB with rotation + family reuse revocation | `test_auth_refresh_reuse_revokes_family` |
| **Tampering** | Malicious `QueryPlan` or SQL injection via natural language | Zero raw SQL generation; strict Pydantic `QueryPlan` validated against actual Parquet column names, allowlisted ops, row caps; parameterized Polars/Pandas execution | `test_query_plan_rejects_unknown_columns_and_ops` |
| **Tampering** | LLM prompt injection inside CSV cells or web snippets attempting to approve actions | Data wrapped in typed JSON delimiters; system prompts prohibit obeying instructions inside data; LLM has **no** approval endpoint or execution tool | `test_prompt_injection_cannot_approve_proposal` |
| **Repudiation** | Disputed approval/rejection or deleted dataset | Append-only `approval_decisions` and `audit_logs` with `actor_user_id`, `request_id`, `ip_address`, UTC timestamp | `test_audit_log_records_approval_and_rejection` |
| **Information Disclosure** | Cross-workspace IDOR (`GET /datasets/{other_users_id}`) | Mandatory server-side `require_workspace_role()` dependency on every route; never trust client-supplied `workspace_id` without membership lookup | `test_cross_user_dataset_and_report_access_blocked` |
| **Information Disclosure** | Leaked LLM BYOK keys or JWT secrets | Secrets via env vars only; BYOK encrypted with Fernet (`ENCRYPTION_KEY`); API returns `key_hint` only; log redaction filter | `test_llm_config_never_returns_plaintext_key` |
| **Information Disclosure** | Full raw sensitive dataset sent to external LLM | Only schema, deterministic summaries, and bounded sample rows (≤ 20) sent by default | `test_agent_payload_excludes_full_dataset` |
| **Denial of Service** | Huge upload, XLSX zip bomb, or runaway LLM requests | Size limit (25 MB), row limit (250k), column limit (200), XLSX uncompressed ratio check, per-route rate limiting (`slowapi`), LLM timeouts (60s) & max retries (2) | `test_upload_rejects_oversized_and_zip_bomb` |
| **Elevation of Privilege** | `viewer` tries to upload data or approve high-risk action | Strict role matrix enforced per route (`editor+` for writes/uploads, `approver+` for approve/reject, `owner` for members/LLM config/audit logs) | `test_viewer_cannot_approve_or_upload` |
| **Unsafe Export** | CSV/Excel formula injection (`=CMD|' /C calc'!A0`) | Prefix leading `=`, `+`, `-`, `@`, `\t`, `\r` characters with `'` on Excel exports | `test_excel_export_neutralizes_formulas` |

---

## 2. Authentication & Session Controls
- **Password Hashing:** `argon2-cffi` (Argon2id with tuned defaults) or `bcrypt` if unavailable on target platform. Minimum password length: 10 characters with breach/common-pattern check.
- **JWT Signing:** `SECRET_KEY` ≥ 256 bits of cryptographic entropy loaded from environment; app refuses to boot in `ENVIRONMENT=production` with default/short secrets.
- **Cookie Security:** `nexora_refresh` cookie sets `HttpOnly=True`, `SameSite=Lax`, `Secure=True` (in production HTTPS), `Path=/api/v1/auth`.
- **CORS:** Explicit allowlist from `CORS_ORIGINS` (never `*` when `allow_credentials=True`).

---

## 3. File Upload Hardening
1. Verify extension is `.csv` or `.xlsx` (reject `.xls`, `.xlsm`, `.exe`, `.html`, `.svg`, macros).
2. Verify MIME/magic bytes (`PK\x03\x04` for `.xlsx`; valid text/UTF-8 or Latin-1 fallback check for `.csv`).
3. Enforce streaming byte cap (`MAX_UPLOAD_SIZE_MB=25`).
4. For `.xlsx`, inspect ZIP central directory before extraction: reject if uncompressed size > 150 MB or compression ratio > 100×.
5. Generate random UUID storage keys (`datasets/{workspace_id}/{dataset_id}/{version_id}/...`); never use user-supplied filenames in filesystem or object-storage paths.
6. Enforce `MAX_UPLOAD_ROWS=250000` and `MAX_UPLOAD_COLUMNS=200`.

---

## 4. Human-in-the-Loop Action Safety Rules
1. **Allowlist Only:** Only registered handlers in `app/automation/registry.py` can be proposed or executed.
2. **No Shell / No Arbitrary SQL / No Arbitrary URLs:** Proposals cannot contain code snippets, executable commands, or arbitrary HTTP targets.
3. **Database-Verified Approval:** Execution handler verifies a joined `approval_decisions` row (`decision = 'approved'`) exists for the exact `proposal_id` before running.
4. **Expiration & Replay Protection:** Proposals expire after `expires_at` (default 7 days). Unique `idempotency_key` blocks duplicate execution across concurrent requests or retries.
5. **External Actions Disabled by Default:** Any future external webhook/email/ERP handler requires explicit env opt-in (`ENABLE_EXTERNAL_AUTOMATIONS=true`) and separate workspace authorization.

---

## 5. HTTP Security Headers & Operational Hygiene
- Add response headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Strict-Transport-Security` (production HTTPS), and CSP on static frontend.
- Redact `Authorization`, `Cookie`, `Set-Cookie`, `password`, `api_key`, `token` from structured logs.
- Run dependency vulnerability checks (`pip-audit`, `npm audit`) during Phase 10 QA.
- Zero hardcoded credentials or test API keys committed to Git.
