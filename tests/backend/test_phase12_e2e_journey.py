"""Phase 12 End-to-End Acceptance Journey (Register -> Upload -> Profile -> BI -> Forecast -> Report -> HITL -> Audit)."""
from pathlib import Path

from cryptography.fernet import Fernet

from app.core.config import get_settings
from app.storage.factory import get_storage_backend
from conftest import auth_headers, register_and_login
from test_phase6_advanced_agents import _AdvancedMockLLM
from app.llm.factory import ResolvedLLMConfig

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"


def test_complete_end_to_end_nexora_user_journey(client, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    get_settings.cache_clear()
    get_storage_backend.cache_clear()

    # 1. Register & Login
    _, token = register_and_login(client, "ceo@nexora.example.com", "CEO Reviewer")

    # 2. Create Workspace
    ws = client.post("/api/v1/workspaces", json={"name": "Nexora Flagship Demo", "industry": "Retail"}, headers=auth_headers(token)).json()
    ws_id = ws["id"]

    # 3. Upload real sales dataset
    ds = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("sales_clean.csv", (SAMPLE_DIR / "sales_clean.csv").read_bytes(), "text/csv")},
        data={"name": "Global Sales 2025-2026"},
    ).json()
    assert ds["row_count"] == 1095

    # 4. Data quality profile
    prof = client.get(f"/api/v1/datasets/{ds['id']}/profile", headers=auth_headers(token)).json()
    assert prof["quality_score"] >= 90

    # 5. Live KPIs + Deterministic QueryPlan
    kpis = client.get(f"/api/v1/workspaces/{ws_id}/kpis", headers=auth_headers(token)).json()
    assert any(k["id"] == "kpi-revenue" for k in kpis)
    qp = client.post(
        f"/api/v1/datasets/{ds['id']}/query-plan",
        headers=auth_headers(token),
        json={"metrics": [{"column": "revenue", "agg": "sum", "alias": "total_revenue"}], "group_by": ["region"]},
    ).json()
    assert len(qp["rows"]) == 4

    # 6. Forecast Q1
    fc = client.post(
        f"/api/v1/datasets/{ds['id']}/forecasts",
        headers=auth_headers(token),
        json={"date_column": "order_date", "target_column": "revenue", "frequency": "M", "horizon": 3},
    ).json()
    assert fc["status"] == "completed"

    # 7. Full multi-agent run generating automation proposals
    monkeypatch.setattr(
        "app.api.v1.endpoints.agents.resolve_workspace_llm",
        lambda _db, _ws_id: ResolvedLLMConfig(
            provider=_AdvancedMockLLM(),
            provider_name="gemini",
            model_name="gemini-2.5-flash",
            temperature=0.1,
            max_tokens=4096,
            timeout_seconds=30,
        ),
    )
    run = client.post(
        f"/api/v1/workspaces/{ws_id}/runs",
        headers=auth_headers(token),
        json={"objective": "Diagnose sales, forecast demand, and propose safe actions.", "dataset_id": ds["id"]},
    ).json()
    assert run["status"] == "awaiting_approval"
    assert len(run["proposal_ids"]) == 2

    # 8. Generate & Download PDF + Excel report linked to dataset & agent run
    rpt = client.post(
        f"/api/v1/workspaces/{ws_id}/reports",
        headers=auth_headers(token),
        json={"title": "Board Demo Report", "dataset_version_id": ds["current_version_id"], "agent_run_id": run["id"]},
    ).json()
    assert client.get(f"/api/v1/reports/{rpt['id']}/download?format=pdf", headers=auth_headers(token)).content.startswith(b"%PDF-")
    assert client.get(f"/api/v1/reports/{rpt['id']}/download?format=xlsx", headers=auth_headers(token)).status_code == 200

    # 9. Approve 1st proposal, reject 2nd proposal, verify duplicate execution blocked
    p1, p2 = run["proposal_ids"]
    app_p1 = client.post(f"/api/v1/proposals/{p1}/approve", json={"rationale": "Looks good"}, headers=auth_headers(token)).json()
    assert app_p1["status"] == "executed"
    assert client.post(f"/api/v1/proposals/{p1}/approve", json={}, headers=auth_headers(token)).status_code == 409

    rej_p2 = client.post(f"/api/v1/proposals/{p2}/reject", json={"rationale": "Will review manually"}, headers=auth_headers(token)).json()
    assert rej_p2["status"] == "rejected"

    # 10. Switch LLM provider config cleanly with masked key
    cfg = client.put(
        f"/api/v1/workspaces/{ws_id}/llm-config",
        headers=auth_headers(token),
        json={"provider": "anthropic", "model_name": "claude-sonnet-4-5", "api_key": "sk-ant-demo-key-7890"},
    ).json()
    assert cfg["provider"] == "anthropic"
    assert cfg["key_hint"] == "...7890"

    # 11. Verify immutable audit history covers full lifecycle
    logs = client.get(f"/api/v1/workspaces/{ws_id}/audit-logs", headers=auth_headers(token)).json()["items"]
    actions = {l["action"] for l in logs}
    assert {
        "workspace.created",
        "dataset.uploaded",
        "proposal.created",
        "proposal.approved",
        "execution.succeeded",
        "proposal.rejected",
        "report.generated",
        "report.downloaded",
        "llm_config.updated",
    }.issubset(actions)
