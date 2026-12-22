from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from app.agents.advanced_agents import (
    AutomationDraftOutput,
    ForecastInterpretationOutput,
    ForecastSelectionDraft,
    ProposalDraftItem,
    ResearchQueryDraft,
    ResearchSynthesisOutput,
)
from app.agents.state import (
    BIAnalystOutput,
    BIQueryPlanDraft,
    DataAnalystOutput,
    OrchestratorPlanOutput,
    OrchestratorSynthesisOutput,
)
from app.analytics.query_plan import QueryMetric, QueryPlan
from app.core.config import get_settings
from app.llm.base import StructuredLLMResult
from app.llm.factory import ResolvedLLMConfig
from app.research.provider import ResearchHit
from app.storage.factory import get_storage_backend
from conftest import auth_headers, register_and_login

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"
T = TypeVar("T", bound=BaseModel)


class _AdvancedMockLLM:
    provider_name = "gemini"

    def generate_structured(
        self,
        *,
        system_prompt: str,  # noqa: ARG002
        user_payload: dict[str, Any],
        response_schema: type[T],
        model: str,
        temperature: float = 0.1,  # noqa: ARG002
        max_tokens: int = 4096,  # noqa: ARG002
        timeout_seconds: int = 60,  # noqa: ARG002
    ) -> StructuredLLMResult[T]:
        if response_schema is OrchestratorPlanOutput:
            obj = OrchestratorPlanOutput(
                intent="full_diagnostic",
                selected_agents=["data_analyst", "bi_analyst", "forecasting", "business_research", "automation"],
                reasoning_summary="Full pipeline requested.",
            )
        elif response_schema is DataAnalystOutput:
            obj = DataAnalystOutput(
                quality_summary="Dataset ready.",
                readiness_for_bi=True,
                readiness_for_forecasting=True,
            )
        elif response_schema is BIQueryPlanDraft:
            obj = BIQueryPlanDraft(
                question="Revenue by region",
                rationale="Aggregate revenue.",
                query_plans=[
                    QueryPlan(metrics=[QueryMetric(column="revenue", agg="sum", alias="total_revenue")], group_by=["region"])
                ],
            )
        elif response_schema is BIAnalystOutput:
            obj = BIAnalystOutput(answer_summary="Regional revenue calculated.")
        elif response_schema is ForecastSelectionDraft:
            obj = ForecastSelectionDraft(
                date_column="order_date",
                target_column="revenue",
                frequency="M",
                horizon=4,
                rationale="Monthly revenue forecast.",
            )
        elif response_schema is ForecastInterpretationOutput:
            obj = ForecastInterpretationOutput(interpretation="Forecast evaluated against baseline.")
        elif response_schema is ResearchQueryDraft:
            obj = ResearchQueryDraft(search_query="retail ecommerce trends 2027", research_objective="Market context")
        elif response_schema is ResearchSynthesisOutput:
            obj = ResearchSynthesisOutput(
                summary="Market research grounded in retrieved sources.",
                verified_highlights=["Verified trend from retrieved source."],
                hypotheses=["Seasonal promo lift hypothesis."],
            )
        elif response_schema is AutomationDraftOutput:
            obj = AutomationDraftOutput(
                proposals=[
                    ProposalDraftItem(
                        title="Alert on Q1 Forecast",
                        action_type="internal.create_notification",
                        payload_json={"severity": "info", "title": "Q1 Outlook Ready", "body": "Review forecast metrics."},
                        business_reason="Share verified outlook with ops.",
                        expected_outcome="Notifies workspace members.",
                        risk_level="low",
                    ),
                    ProposalDraftItem(
                        title="Try Disallowed Risk Downgrade",
                        action_type="internal.flag_dataset_issue",
                        payload_json={
                            "dataset_version_id": user_payload.get("dataset_version_id") or "dsv-1",
                            "issue_type": "outliers",
                            "severity": "warning",
                            "note": "Flag outliers",
                        },
                        business_reason="Review outliers.",
                        expected_outcome="Dataset flagged.",
                        risk_level="low",  # Must be raised to floor 'medium'
                    ),
                    ProposalDraftItem(
                        title="Illegal Shell Exec",
                        action_type="shell.exec",
                        payload_json={"cmd": "rm -rf /"},
                        business_reason="Should be rejected.",
                        expected_outcome="None.",
                        risk_level="critical",
                    ),
                ]
            )
        elif response_schema is OrchestratorSynthesisOutput:
            obj = OrchestratorSynthesisOutput(
                executive_answer="Completed full 6-agent diagnostic; proposals await human approval.",
                key_findings=[],
                confidence="high",
            )
        else:
            raise AssertionError(f"Unexpected schema: {response_schema}")

        return StructuredLLMResult(
            parsed=obj,  # type: ignore[arg-type]
            provider="gemini",
            model=model,
            input_tokens=100,
            output_tokens=50,
            estimated_cost_usd=0.0002,
            latency_ms=15,
        )


class _MockSearchProvider:
    provider_name = "tavily"

    def is_configured(self) -> bool:
        return True

    def search(self, query: str, *, max_results: int = 5) -> list[ResearchHit]:  # noqa: ARG002
        return [
            ResearchHit(
                provider="tavily",
                url="https://example.com/retail-outlook-2027",
                title="Retail Outlook 2027",
                snippet="Verified retail benchmark report.",
                published_date="2026-12-01",
            )
        ]


def _setup_ds(client, tmp_path, monkeypatch, email: str, filename: str):
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "storage"))
    get_settings.cache_clear()
    get_storage_backend.cache_clear()
    _, token = register_and_login(client, email, "Tester")
    ws_id = client.post("/api/v1/workspaces", json={"name": "Adv WS"}, headers=auth_headers(token)).json()["id"]
    content = (SAMPLE_DIR / filename).read_bytes()
    ds = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": (filename, content, "text/csv")},
    ).json()
    return token, ws_id, ds


def test_forecast_endpoint_clean_and_short_series(client, tmp_path, monkeypatch):
    token, ws_id, clean_ds = _setup_ds(client, tmp_path, monkeypatch, "fc1@nexora.example.com", "sales_clean.csv")
    fc_res = client.post(
        f"/api/v1/datasets/{clean_ds['id']}/forecasts",
        headers=auth_headers(token),
        json={"date_column": "order_date", "target_column": "revenue", "frequency": "M", "horizon": 4},
    )
    assert fc_res.status_code == 201, fc_res.text
    fc = fc_res.json()
    assert fc["status"] == "completed"
    assert fc["metrics"]["mae"] is not None
    assert fc["metrics"]["rmse"] is not None
    assert len([p for p in fc["series"] if p.get("forecast") is not None]) == 4

    # Cross-user isolation
    _, eve = register_and_login(client, "eve.fc@nexora.example.com", "Eve")
    assert client.get(f"/api/v1/forecasts/{fc['id']}", headers=auth_headers(eve)).status_code == 404

    # Short series must return insufficient_data without inventing predictions
    short_ds = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("short_series.csv", (SAMPLE_DIR / "short_series.csv").read_bytes(), "text/csv")},
    ).json()
    short_fc = client.post(
        f"/api/v1/datasets/{short_ds['id']}/forecasts",
        headers=auth_headers(token),
        json={"date_column": "month", "target_column": "revenue", "frequency": "M", "horizon": 3},
    )
    assert short_fc.status_code == 201
    assert short_fc.json()["status"] == "insufficient_data"
    assert all(p.get("forecast") is None for p in short_fc.json()["series"])


def test_full_advanced_langgraph_pipeline_with_research_and_automation(client, tmp_path, monkeypatch):
    token, ws_id, ds = _setup_ds(client, tmp_path, monkeypatch, "adv@nexora.example.com", "sales_clean.csv")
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
    monkeypatch.setattr("app.agents.advanced_agents.get_research_provider", lambda: _MockSearchProvider())

    run_res = client.post(
        f"/api/v1/workspaces/{ws_id}/runs",
        headers=auth_headers(token),
        json={"objective": "Full analysis, forecast, research, and automation.", "dataset_id": ds["id"]},
    )
    assert run_res.status_code == 201, run_res.text
    run = run_res.json()
    assert run["status"] == "awaiting_approval"
    assert len(run["forecast_run_ids"]) == 1
    assert len(run["research_source_ids"]) == 1
    # Only 2 allowlisted proposals saved; illegal shell.exec skipped!
    assert len(run["proposal_ids"]) == 2
    auto_step = next(s for s in run["steps"] if s["agent_name"] == "automation")
    assert len(auto_step["output_json"]["skipped_ideas"]) == 1
    assert auto_step["output_json"]["skipped_ideas"][0]["action_type"] == "shell.exec"


def test_research_gracefully_reports_unconfigured(client, tmp_path, monkeypatch):
    token, ws_id, ds = _setup_ds(client, tmp_path, monkeypatch, "unconf@nexora.example.com", "sales_clean.csv")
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
    run_res = client.post(
        f"/api/v1/workspaces/{ws_id}/runs",
        headers=auth_headers(token),
        json={"objective": "Market research check.", "dataset_id": ds["id"]},
    )
    assert run_res.status_code == 201
    res_step = next(s for s in run_res.json()["steps"] if s["agent_name"] == "business_research")
    assert res_step["output_json"]["status"] == "integration_not_configured"
    assert res_step["output_json"]["research_source_ids"] == []
