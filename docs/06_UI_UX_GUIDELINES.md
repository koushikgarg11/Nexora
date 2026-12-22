# 06 — Nexora AI UI/UX Design Guidelines

| Field | Value |
| :--- | :--- |
| Aesthetic Direction | Premium Enterprise SaaS — Dark Navy & Graphite Command Center |
| Frontend Stack | React, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query |
| Charting | Hybrid: **Recharts** (KPI sparklines, dashboard charts) + **Plotly JSON spec renderer** (dynamic BI & forecast intervals) |
| Icons | `lucide-react` (consistent 1.5px/1.75px stroke) |

---

## 1. Color System & Design Tokens

```css
:root {
  /* Surfaces */
  --bg-canvas: #070B14;       /* Deep midnight navy */
  --bg-surface: #0D1322;      /* Sidebar & primary cards */
  --bg-elevated: #131B2E;     /* Modals, popovers, table hover */
  --border-subtle: #1F2A44;   /* Hairline dividers */
  --border-strong: #2E3D5E;   /* Focus / active borders */

  /* Accents */
  --accent-blue: #3B82F6;     /* Primary actions, active nav, series A */
  --accent-blue-hover: #2563EB;
  --accent-violet: #8B5CF6;   /* AI / Agent indicators, series B */
  --accent-gradient: linear-gradient(135deg, #3B82F6 0%, #8B5CF6 100%);

  /* Typography */
  --text-primary: #F1F5F9;    /* Headings & key metrics */
  --text-secondary: #94A3B8;  /* Labels & descriptions */
  --text-muted: #64748B;      /* Timestamps, hints */

  /* Semantic Status */
  --status-success: #10B981;  /* Approved, healthy, quality >= 80 */
  --status-warning: #F59E0B;  /* Pending approval, medium risk, quality 50-79 */
  --status-danger: #EF4444;   /* Rejected, high/critical risk, errors */
  --status-info: #38BDF8;     /* Running agent, info notifications */
}
```

---

## 2. Typography & Spacing

- **Font Family:** `Inter` (UI & body), `JetBrains Mono` (IDs, JSON previews, numeric alignment with `tabular-nums`).
- **Scale:**
  - Page Title: `24px / 600` (`tracking-tight`)
  - Section Title: `16px / 600`
  - Card Metric (KPI): `28px / 700` (`tabular-nums`)
  - Body: `14px / 400` (`leading-relaxed`)
  - Table Header / Micro-label: `11px–12px / 600` (`uppercase tracking-wider`)
- **Spacing Grid:** Strict `4px` base unit (`p-4`, `p-6`, `gap-4`, `gap-6`). Card border radius `12px`; button/input radius `8px`.

---

## 3. Layout Architecture

- **Public Auth Shell** (`/login`, `/register`): Split layout — sleek brand/capability overview panel on the left, clean centered auth card on the right (stacks on mobile).
- **App Shell** (all authenticated screens):
  - **Collapsible Left Sidebar** (`240px` expanded / `68px` collapsed on desktop; slide-over drawer on mobile `< 1024px`).
  - **Top Header Bar** (`60px` height): Workspace switcher dropdown, active LLM provider pill (e.g., `Gemini · gemini-2.5-flash`), global notifications bell, pending approvals badge, user menu.
  - **Main Content Area:** Max width `1440px`, generous breathing room, responsive CSS grids.

---

## 4. Screen & Route Map (13 Core Screens)

| Route | Screen | Core Elements & States |
| :--- | :--- | :--- |
| `/login` | Login | Email/password form, error banner, link to register |
| `/register` | Register | Full name, email, password strength hints, workspace onboarding redirect |
| `/dashboard` | Executive Dashboard | 4 real KPI cards, revenue/trend Recharts chart, recent agent runs, pending approvals summary, empty state prompting first CSV upload |
| `/ai-workspace` | AI Workspace | Dataset selector, multi-agent objective input, live SSE step timeline, evidence-backed answer cards with clickable `query_id` chips & dynamic charts (NOT a generic chat bubble clone) |
| `/datasets` | Datasets | Drag-and-drop CSV/XLSX uploader with limits callout (25 MB / 250k rows), dataset table with quality score badge, format, row count, actions (Explore, Delete) |
| `/datasets/:datasetId/explorer` | Data Explorer | Quality score gauge, column profiling cards (type, missing %, unique, outliers), correlation matrix heatmap, paginated raw preview table, version switcher |
| `/analytics` | Analytics & BI | Natural-language BI bar, interactive `QueryPlan` builder toggle, saved analytical queries list, dynamic Plotly/Recharts chart canvas |
| `/forecasting` | Forecasting | Date/target column selectors, horizon & frequency controls, baseline vs. ARIMA/ETS metrics table (MAE/RMSE/MAPE), confidence-interval chart, explicit insufficient-data diagnostic banner |
| `/agents` | AI Agents | 7 specialist agent status cards, run history table, slide-over step inspector showing input/output JSON, tokens, latency, and estimated cost |
| `/automation` | Automation | Proposed & historical workflows, allowlisted action catalog reference, status filters |
| `/approvals` | Approvals Center | Priority queue of `pending_approval` items with risk badge, business reason, payload diff/preview, expiration countdown, Approve/Reject modal with rationale input |
| `/reports` | Reports | Report builder form (dataset + agent run), report library, structured preview drawer, PDF & Excel download buttons |
| `/settings` | Settings | Tabs: Account, Workspace Members, LLM Provider (`openai`/`gemini`/`anthropic`, masked BYOK, Test Connection), Audit Logs (owner only) |

---

## 5. Required Component States & Guardrails

Every data-driven screen **must** implement all four states:
1. **Loading:** Skeleton shimmer matching card/table geometry (no bare full-screen spinners).
2. **Empty:** Actionable empty state explaining what to do next (e.g., *"Upload a CSV or XLSX dataset to unlock profiling and KPIs"*).
3. **Error:** Inline error banner with human-readable message, `request_id` for debugging, and Retry button.
4. **Dev Fixture Banner:** When `VITE_USE_DEV_FIXTURES=true` (strictly local dev in Phase 2), display a visible amber banner: `"DEV FIXTURE DATA — Not connected to live backend"`.

## 6. Accessibility & Responsiveness
- Minimum `4.5:1` contrast for primary and secondary text against dark navy surfaces.
- Never rely on color alone for status (pair badges with icon + label: e.g., `High Risk`, `Approved`, `Rejected`).
- Visible focus rings (`ring-2 ring-blue-500/60`) on all interactive controls.
- Tables scroll horizontally inside bordered containers on narrow viewports (`375px`).
- All destructive actions (delete dataset, delete workspace, reject/approve proposal) require explicit confirmation dialogs.
