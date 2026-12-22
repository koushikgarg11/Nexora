from pathlib import Path
from typing import Any, TypeVar

import pandas as pd
from pydantic import BaseModel

from app.analytics.query_plan import QueryMetric, QueryPlan
from app.api.v1.endpoints.bi import _AnswerNarrative, _SingleQueryDraft
from app.core.config import get_settings
from app.llm.base import StructuredLLMResult
from app.llm.factory import ResolvedLLMConfig
from app.storage.factory import get_storage_backend
from conftest import auth_headers, register_and_login

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"
T = TypeVar("T", bound=BaseModel)


class _BIMockLLM:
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
        if response_schema is _SingleQueryDraft:
            obj = _SingleQueryDraft(
                rationale="Group revenue by region.",
                query_plan=QueryPlan(
                    metrics=[QueryMetric(column="revenue", agg="sum", alias="total_revenue")],
                    group_by=["region"],
                    order_by=[{"field": "total_revenue", "direction": "desc"}],
                    chart_hint="bar",
                    chart_title="Revenue by Region",
                ),
            )
        elif response_schema is _AnswerNarrative:
            res = user_payload["analytical_results"][0]
            top = res["rows"][0]
            obj = _AnswerNarrative(
                answer_summary=f"{top['region']} leads with ${top['total_revenue']:,.2f} [{res['analytical_query_id']}]."
            )
        else:
            raise AssertionError(f"Unexpected schema {response_schema}")

        return StructuredLLMResult(
            parsed=obj,  # type: ignore[arg-type]
            provider="gemini",
            model=model,
            input_tokens=120,
            output_tokens=60,
            estimated_cost_usd=0.0001,
            latency_ms=10,
        )


def test_direct_query_plan_kpis_bi_ask_and_isolation(client, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "storage"))
    get_settings.cache_clear()
    get_storage_backend.cache_clear()

    _, token = register_and_login(client, "bi@nexora.example.com", "BI User")
    ws_id = client.post("/api/v1/workspaces", json={"name": "BI WS"}, headers=auth_headers(token)).json()["id"]

    # Empty workspace returns empty KPIs (no fake metrics)
    assert client.get(f"/api/v1/workspaces/{ws_id}/kpis", headers=auth_headers(token)).json() == []

    csv_bytes = (SAMPLE_DIR / "sales_clean.csv").read_bytes()
    ds = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("sales_clean.csv", csv_bytes, "text/csv")},
    ).json()

    # Exact Pandas ground truth comparison
    df = pd.read_csv(SAMPLE_DIR / "sales_clean.csv")
    expected_total = round(float(df["revenue"].sum()), 2)
    expected_by_region = df.groupby("region")["revenue"].sum().sort_values(ascending=False)

    # Real KPIs
    kpis = client.get(f"/api/v1/workspaces/{ws_id}/kpis", headers=auth_headers(token)).json()
    rev_kpi = next(k for k in kpis if k["id"] == "kpi-revenue")
    assert round(rev_kpi["numeric_value"], 2) == expected_total

    # Direct QueryPlan execution
    qp_res = client.post(
        f"/api/v1/datasets/{ds['id']}/query-plan",
        headers=auth_headers(token),
        json={
            "metrics": [{"column": "revenue", "agg": "sum", "alias": "total_revenue"}],
            "group_by": ["region"],
            "order_by": [{"field": "total_revenue", "direction": "desc"}],
            "chart_hint": "bar",
        },
    )
    assert qp_res.status_code == 201, qp_res.text
    rows = qp_res.json()["rows"]
    assert rows[0]["region"] == expected_by_region.index[0]
    assert round(rows[0]["total_revenue"], 2) == round(float(expected_by_region.iloc[0]), 2)

    # Conversational BI Ask with mocked LLM cites exact query ID
    monkeypatch.setattr(
        "app.api.v1.endpoints.bi.resolve_workspace_llm",
        lambda _db, _ws_id: ResolvedLLMConfig(
            provider=_BIMockLLM(),
            provider_name="gemini",
            model_name="gemini-2.5-flash",
            temperature=0.1,
            max_tokens=4096,
            timeout_seconds=30,
        ),
    )
    ask_res = client.post(
        f"/api/v1/workspaces/{ws_id}/bi/ask",
        headers=auth_headers(token),
        json={"dataset_id": ds["id"], "question": "Which region has the highest revenue?"},
    )
    assert ask_res.status_code == 201, ask_res.text
    asked = ask_res.json()
    assert asked["id"] in asked["answer_summary"]
    assert asked["chart_spec"]["type"] == "bar"

    # History & tenant isolation
    assert client.get(f"/api/v1/workspaces/{ws_id}/queries", headers=auth_headers(token)).json()["total"] == 2
    _, eve = register_and_login(client, "eve.bi@nexora.example.com", "Eve")
    assert client.get(f"/api/v1/workspaces/{ws_id}/queries", headers=auth_headers(eve)).status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws_id}/kpis", headers=auth_headers(eve)).status_code == 404
