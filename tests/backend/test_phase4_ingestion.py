import io
import zipfile
from pathlib import Path

import pandas as pd
from conftest import auth_headers, register_and_login

from app.analytics.profiler import profile_dataframe
from app.storage.factory import get_storage_backend

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"


def _setup_workspace(client, tmp_path, monkeypatch, email="analyst@nexora.example.com"):
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path / "storage"))
    from app.core.config import get_settings

    get_settings.cache_clear()
    get_storage_backend.cache_clear()
    _, token = register_and_login(client, email, "Data Analyst")
    ws_id = client.post(
        "/api/v1/workspaces",
        json={"name": "Analytics Workspace"},
        headers=auth_headers(token),
    ).json()["id"]
    return token, ws_id


def test_upload_clean_csv_profile_preview_and_delete_cleanup(client, tmp_path, monkeypatch):
    token, ws_id = _setup_workspace(client, tmp_path, monkeypatch)
    csv_bytes = (SAMPLE_DIR / "sales_clean.csv").read_bytes()

    res = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("sales_clean.csv", csv_bytes, "text/csv")},
        data={"name": "Clean Sales 2025-2026"},
    )
    assert res.status_code == 201, res.text
    ds = res.json()
    assert ds["status"] == "ready"
    assert ds["file_format"] == "csv"
    assert ds["row_count"] == 1095
    assert ds["column_count"] == 9
    assert ds["quality_score"] >= 90

    # Profile endpoint matches exact ground truth
    prof_res = client.get(f"/api/v1/datasets/{ds['id']}/profile", headers=auth_headers(token))
    assert prof_res.status_code == 200
    prof = prof_res.json()
    assert prof["duplicate_row_count"] == 0
    assert prof["date_columns"][0]["column"] == "order_date"
    assert prof["date_columns"][0]["frequency"] == "D"
    rev_col = next(c for c in prof["columns"] if c["name"] == "revenue")
    assert rev_col["inferred_type"] == "numeric"
    assert rev_col["mean"] is not None
    assert "revenue" in prof["correlations"]["columns"]

    # Reproducibility check
    df = pd.read_csv(io.BytesIO(csv_bytes))
    expected_rev_mean = round(float(df["revenue"].mean()), 2)
    assert rev_col["mean"] == expected_rev_mean

    # Paginated Parquet preview works
    prev = client.get(f"/api/v1/datasets/{ds['id']}/preview?limit=5&offset=10", headers=auth_headers(token))
    assert prev.status_code == 200
    body = prev.json()
    assert body["total_rows"] == 1095
    assert len(body["rows"]) == 5
    assert body["offset"] == 10

    # Cross-user isolation blocks profile & preview
    _, outsider = register_and_login(client, "outsider@nexora.example.com", "Eve")
    assert client.get(f"/api/v1/datasets/{ds['id']}/profile", headers=auth_headers(outsider)).status_code == 404
    assert client.get(f"/api/v1/datasets/{ds['id']}/preview", headers=auth_headers(outsider)).status_code == 404

    # Delete removes both metadata & stored raw/parquet files
    storage_files_before = list((tmp_path / "storage").rglob("*"))
    assert any(p.is_file() for p in storage_files_before)
    del_res = client.delete(f"/api/v1/datasets/{ds['id']}", headers=auth_headers(token))
    assert del_res.status_code == 204
    storage_files_after = [p for p in (tmp_path / "storage").rglob("*") if p.is_file()]
    assert storage_files_after == []


def test_upload_dirty_xlsx_detects_duplicates_missing_and_outliers(client, tmp_path, monkeypatch):
    token, ws_id = _setup_workspace(client, tmp_path, monkeypatch, email="xlsx@nexora.example.com")
    xlsx_bytes = (SAMPLE_DIR / "sales_dirty.xlsx").read_bytes()

    res = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("sales_dirty.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert res.status_code == 201, res.text
    ds = res.json()
    assert ds["file_format"] == "xlsx"
    assert ds["quality_score"] < 90

    prof = client.get(f"/api/v1/datasets/{ds['id']}/profile", headers=auth_headers(token)).json()
    assert prof["duplicate_row_count"] == 1
    rev_col = next(c for c in prof["columns"] if c["name"] == "revenue")
    assert rev_col["missing_count"] == 1
    assert rev_col["outlier_count"] == 1


def test_mixed_types_currency_parsed_as_numeric(client, tmp_path, monkeypatch):
    token, ws_id = _setup_workspace(client, tmp_path, monkeypatch, email="mixed@nexora.example.com")
    csv_bytes = (SAMPLE_DIR / "mixed_types.csv").read_bytes()

    res = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("mixed_types.csv", csv_bytes, "text/csv")},
    )
    assert res.status_code == 201, res.text
    ds = res.json()
    prof = client.get(f"/api/v1/datasets/{ds['id']}/profile", headers=auth_headers(token)).json()
    amount_col = next(c for c in prof["columns"] if c["name"] == "amount")
    assert amount_col["inferred_type"] == "numeric"
    assert amount_col["missing_count"] == 1


def test_upload_rejects_empty_unsupported_fake_xlsx_and_zip_bomb(client, tmp_path, monkeypatch):
    token, ws_id = _setup_workspace(client, tmp_path, monkeypatch, email="sec@nexora.example.com")

    # 0-byte file
    r0 = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert r0.status_code == 400
    assert r0.json()["error"]["code"] == "EMPTY_FILE"

    # Header-only CSV
    hdr = (SAMPLE_DIR / "empty_headers_only.csv").read_bytes()
    r1 = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("empty_headers_only.csv", hdr, "text/csv")},
    )
    assert r1.status_code == 400
    assert r1.json()["error"]["code"] == "EMPTY_DATASET"

    # Unsupported extension (.xls / .exe)
    r2 = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("malware.exe", b"MZ123", "application/octet-stream")},
    )
    assert r2.status_code == 400
    assert r2.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # Fake XLSX signature
    r3 = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("fake.xlsx", b"not-a-zip-file", "application/octet-stream")},
    )
    assert r3.status_code == 400
    assert r3.json()["error"]["code"] == "INVALID_FILE_SIGNATURE"

    # High compression ratio ZIP bomb simulation
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/sheet1.xml", b"A" * (2 * 1024 * 1024))
    r4 = client.post(
        f"/api/v1/workspaces/{ws_id}/datasets/upload",
        headers=auth_headers(token),
        files={"file": ("bomb.xlsx", buf.getvalue(), "application/octet-stream")},
    )
    assert r4.status_code == 400
    assert r4.json()["error"]["code"] == "ZIP_BOMB_DETECTED"


def test_large_dataset_profiling_performance():
    n = 50_000
    df = pd.DataFrame(
        {
            "order_date": pd.date_range("2020-01-01", periods=n, freq="h"),
            "region": ["North", "South", "East", "West"] * (n // 4),
            "revenue": [100.0 + (i % 50) * 3.5 for i in range(n)],
            "units": [(i % 12) + 1 for i in range(n)],
        }
    )
    prof = profile_dataframe(df)
    assert prof["row_count"] == n
    assert prof["profile_duration_ms"] < 10_000
    assert 0 <= prof["quality_score"] <= 100
