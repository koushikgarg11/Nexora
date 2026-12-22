from pathlib import Path
from typing import Any, TypeVar

import pandas as pd
import pytest
from cryptography.fernet import Fernet
from pydantic import BaseModel

from app.agents.state import (
    BIAnalystOutput,
    BIQueryPlanDraft,
    DataAnalystOutput,
    OrchestratorPlanOutput,
    OrchestratorSynthesisOutput,
)
from app.analytics.query_plan import QueryMetric, QueryPlan, execute_query_plan
from app.core.config import get_settings
from app.core.errors import AppError
from app.llm.base import LLMProviderError, ProviderName, StructuredLLMResult
from app.llm.factory import ResolvedLLMConfig
from app.storage.factory import get_storage_backend
from conftest import auth_headers, register_and_login

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"
T = TypeVar("T", bound=BaseModel)


class MockStructuredProvider:
    def __init__(self, provider_name: ProviderName = "gemini", *, fail_schema: bool = False) -> None:
        self.provider_name = provider_name
        self.fail_schema = fail_schema
        self.calls: list[str] = []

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
        self.calls.append(response_schema.__name__)
        if self.fail_schema:
            raise LLMProviderError("Mocked upstream failure", provider=self.provider_name)

        if response_schema is OrchestratorPlanOutput:
            obj = OrchestratorPlanOutput(
                intent="sales_diagnostics",
                selected_agents=["data_analyst", "bi_analyst"],
                reasoning_summary="Dataset attached; run quality analysis and regional KPI aggregation.",
            )
        elif response_schema is DataAnalystOutput:
            prof = user_payload["dataset_profile"]
            obj = DataAnalystOutput(
                quality_summary=f"Quality score is {prof['quality_score']}.",
                key_issues=[],
                anomaly_observations=["No critical missingness observed."],
                readiness_for_bi=True,
                readiness_for_forecasting=bool(prof.get("date_columns")),
                recommended_cleaning_steps=["Review IQR outliers before mean-sensitive modeling."],
            )
        elif response_schema is BIQueryPlanDraft:
            obj = BIQueryPlanDraft(
                question="Total revenue by region",
                rationale="Break down revenue deterministically across regions.",
                query_plans=[
                    QueryPlan(
                        metrics=[QueryMetric(column="revenue", agg="sum", alias="total_revenue")],
                        group_by=["region"],
                        order_by=[{"field": "total_revenue", "direction": "desc"}],
                        limit=10,
                        chart_hint="bar",
                        chart_title="Revenue by Region",
                    )
                ],
            )
        elif response_schema is BIAnalystOutput:
            q_ids = [r["analytical_query_id"] for r in user_payload.get("analytical_results", []) if "analytical_query_id" in r]
            obj = BIAnalystOutput(
                answer_summary="Computed regional revenue deterministically via QueryPlan.",
                drivers=["North America leads total revenue."],
                analytical_query_ids=q_ids,
                caveats=["Analysis reflects uploaded snapshot only."],
            )
        elif response_schema is OrchestratorSynthesisOutput:
            q_ids = user_payload.get("analytical_query_ids", [])
            obj = OrchestratorSynthesisOutput(
                executive_answer="Multi-agent diagnostic completed using grounded QueryPlan evidence.",
                key_findings=[
                    {
                        "text": "Regional revenue breakdown verified.",
                        "evidence_id": q_ids[0] if q_ids else "none",
                        "evidence_type": "query",
                    }
                ],
                confidence="high",
                limitations=["Mocked LLM response used for deterministic unit testing."],
                next_steps=["Proceed to Forecasting Agent for next quarter."],
            )
        else:
            raise AssertionError(f"Unexpected schema: {response_schema}")

        return StructuredLLMResult(
            parsed=obj,  # type: ignore[arg-type]
            provider=self.provider_name,
            model=model,
            input_tokens=200,
            output_tokens=100,
            estimated_cost_usd=0.0005,
            latency_ms=42,
        )


def test_llm_config_encryption_masking_and_provider_switching(client, monkeypatch):
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    get_settings.cache_clear()

    _, owner_token = register_and_login(client, "owner.llm@nexora.example.com", "Owner LLM")
    bob, bob_token = register_and_login(client, "bob.llm@nexora.example.com", "Bob Viewer")

    ws_id = client.post(
        "/api/v1/workspaces",
        json={"name": "LLM Config WS"},
        headers=auth_headers(owner_token),
    ).json()["id"]
    client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": bob["email"], "role": "viewer"},
        headers=auth_headers(owner_token),
    )

    # Viewer cannot mutate LLM config
    secret_key = "sk-test-super-secret-value-9f3a"
    assert (
        client.put(
            f"/api/v1/workspaces/{ws_id}/llm-config",
            json={"provider": "openai", "model_name": "gpt-4.1-mini", "api_key": secret_key},
            headers=auth_headers(bob_token),
        ).status_code
        == 403
    )

    # Owner switches across openai -> anthropic -> gemini; plaintext key never returned
    for prov, model in [("openai", "gpt-4.1-mini"), ("anthropic", "claude-sonnet-4-5"), ("gemini", "gemini-2.5-flash")]:
        res = client.put(
            f"/api/v1/workspaces/{ws_id}/llm-config",
            json={"provider": prov, "model_name": model, "api_key": secret_key, "temperature": 0.2},
            headers=auth_headers(owner_token),
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["provider"] == prov
        assert data["model_name"] == model
        assert data["has_custom_key"] is True
        assert data["key_hint"] == "...9f3a"
        assert secret_key not in res.text


def test_query_plan_rejects_unknown_columns():
    df = pd.DataFrame({"region": ["North"], "revenue": [100.0]})
    bad_plan = QueryPlan(metrics=[QueryMetric(column="drop_table_users", agg="sum", alias="bad")])
    with pytest.raises(AppError) as exc:
        execute_query_plan(df, bad_plan, dataset_version_id="v1")
    assert exc.value.code == "INVALID_QUERY_COLUMN"


@pytest.mark.parametrize("provider_name,model_name", [("gemini", "gemini-2.5-flash"), ("openai", "gpt-4.1-mini"), ("anthropic", "claude-sonnet-4-5")])
def test_multi_agent_workflow_works_across_all_providers(client, tmp_path, monkeypatch, provider_name, model_name):
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "storage"))
    get_settings.cache_clear()
    get_storage_backend.cache_clear()

    mock_provider = MockStructuredProvider(provider_name=provider_name)
    monkeypatch.setattr(
        "app.api.v1.endpoints.agents.resolve_workspace_llm",
        lambda _db, _ws_id: ResolvedLLMConfig(
            provider=mock_provider,
            provider_name=provider_name,
            model_name=model_name,
            temperature=0.1,
            max_tokens=4096,
            timeout_seconds=30,
        ),
    )

    email = f"agent.{provider_name}@nexora.example.com"
    _, token = register_and_login(client, email, "Agent Tester")
    ws_id = client.post(
        "/api/v1/workspaces",
        json={"name": f"WS {provider_name}"},
        headers=auth_headers(token),
    ).json()["id"]

    csv_bytes = (SAMPLE_DIR / "sales_clean.csv").read_bytes()
    ds = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("sales_clean.csv", csv_bytes, "text/csv")},
    ).json()

    run_res = client.post(
        f"/api/v1/workspaces/{ws_id}/runs",
        headers=auth_headers(token),
        json={"objective": "Analyze sales quality and revenue by region.", "dataset_id": ds["id"]},
    )
    assert run_res.status_code == 201, run_res.text
    run = run_res.json()
    assert run["status"] == "completed"
    assert run["provider_used"] == provider_name
    assert run["model_used"] == model_name
    assert len(run["analytical_query_ids"]) == 1
    assert run["total_input_tokens"] == 1000  # 5 LLM calls x 200
    assert run["total_output_tokens"] == 500  # 5 LLM calls x 100
    assert run["estimated_cost_usd"] > 0
    assert [s["agent_name"] for s in run["steps"]] == ["orchestrator", "data_analyst", "bi_analyst", "orchestrator"]
    assert run["chart_spec"]["title"] == "Revenue by Region"

    # Verify cross-user isolation on run retrieval
    _, eve_token = register_and_login(client, f"eve.{provider_name}@nexora.example.com", "Eve")
    assert client.get(f"/api/v1/runs/{run['id']}", headers=auth_headers(eve_token)).status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws_id}/runs", headers=auth_headers(eve_token)).status_code == 404
