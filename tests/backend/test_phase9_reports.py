import io
from pathlib import Path

from openpyxl import load_workbook

from app.core.config import get_settings
from app.reporting.exporters import neutralize_excel_cell, render_xlsx_report
from app.storage.factory import get_storage_backend
from conftest import auth_headers, register_and_login

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"


def test_excel_formula_neutralization():
    assert neutralize_excel_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert neutralize_excel_cell("+SUM(1,2)") == "'+SUM(1,2)"
    assert neutralize_excel_cell("@evil") == "'@evil"
    assert neutralize_excel_cell("Safe text") == "Safe text"

    xlsx_bytes = render_xlsx_report(
        {
            "report_id": "rpt-sec",
            "title": "=HYPERLINK(\"http://evil\")",
            "created_at": "2026-12-22T00:00:00Z",
            "executive_summary": "+SUM(A1:A2)",
            "sections": [],
            "kpi_table": [{"metric": "Test", "value": "-100", "source": "s1"}],
            "assumptions": [],
            "limitations": [],
        }
    )
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb["Executive Summary"]
    assert str(ws["B2"].value).startswith("'")


def test_report_generation_pdf_xlsx_download_and_isolation(client, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "storage"))
    get_settings.cache_clear()
    get_storage_backend.cache_clear()

    _, owner_tok = register_and_login(client, "rpt.owner@nexora.example.com", "Report Owner")
    _, eve_tok = register_and_login(client, "rpt.eve@nexora.example.com", "Report Eve")
    ws_id = client.post("/api/v1/workspaces", json={"name": "Report WS"}, headers=auth_headers(owner_tok)).json()["id"]

    ds = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(owner_tok),
        files={"file": ("sales_clean.csv", (SAMPLE_DIR / "sales_clean.csv").read_bytes(), "text/csv")},
    ).json()

    rpt_res = client.post(
        f"/api/v1/workspaces/{ws_id}/reports",
        headers=auth_headers(owner_tok),
        json={"title": "FY2026 Executive Sales Report", "dataset_version_id": ds["current_version_id"]},
    )
    assert rpt_res.status_code == 201, rpt_res.text
    rpt = rpt_res.json()
    assert rpt["status"] == "ready"
    assert set(rpt["formats_available"]) == {"pdf", "xlsx"}

    # Download valid PDF
    pdf = client.get(f"/api/v1/reports/{rpt['id']}/download?format=pdf", headers=auth_headers(owner_tok))
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF-")

    # Download valid Excel workbook
    xlsx = client.get(f"/api/v1/reports/{rpt['id']}/download?format=xlsx", headers=auth_headers(owner_tok))
    assert xlsx.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx.content))
    assert "Executive Summary" in wb.sheetnames
    assert "Key Metrics" in wb.sheetnames

    # Cross-user download blocked
    assert client.get(f"/api/v1/reports/{rpt['id']}/download?format=pdf", headers=auth_headers(eve_tok)).status_code == 404
    assert client.get(f"/api/v1/reports/{rpt['id']}", headers=auth_headers(eve_tok)).status_code == 404
