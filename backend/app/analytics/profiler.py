"""Deterministic dataset profiler, quality scorer, and Parquet sidecar serializer."""
import gzip
import io
import math
import time
import warnings
from typing import Any

import numpy as np
import pandas as pd

_PYARROW_AVAILABLE: bool | None = None


def _try_import_pyarrow() -> tuple[Any, Any] | None:
    """Lazy-loads PyArrow so environments blocking its native DLL fall back cleanly to gzip-CSV."""
    global _PYARROW_AVAILABLE
    if _PYARROW_AVAILABLE is False:
        return None
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq

        _PYARROW_AVAILABLE = True
        return pa, pq
    except (ImportError, OSError):
        _PYARROW_AVAILABLE = False
        return None


def _safe_float(value: Any, decimals: int = 4) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num):
        return None
    return round(num, decimals)


def _coerce_numeric_series(series: pd.Series) -> pd.Series | None:
    """Attempts numeric parsing including currency symbols/commas if >=85% non-null values convert."""
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    non_null = series.dropna()
    if len(non_null) == 0:
        return None
    if not pd.api.types.is_object_dtype(series) and not pd.api.types.is_string_dtype(series):
        return None
    cleaned = non_null.astype(str).str.strip().str.replace(r"[$,€£,\s]", "", regex=True)
    # Strip trailing %? Leave percentages as string unless pure numeric.
    converted = pd.to_numeric(cleaned, errors="coerce")
    if converted.notna().mean() >= 0.85:
        full_cleaned = series.astype(str).str.strip().str.replace(r"[$,€£,\s]", "", regex=True)
        return pd.to_numeric(full_cleaned, errors="coerce").where(series.notna(), np.nan)
    return None


def _coerce_datetime_series(series: pd.Series) -> pd.Series | None:
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    non_null = series.dropna()
    if len(non_null) == 0 or pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        return None
    col_name_lower = str(series.name or "").lower()
    hint = any(k in col_name_lower for k in ("date", "time", "timestamp", "created", "updated", "month", "year"))
    sample = non_null.astype(str).head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed_sample = pd.to_datetime(sample, errors="coerce")
    threshold = 0.75 if hint else 0.90
    if parsed_sample.notna().mean() >= threshold:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return pd.to_datetime(series, errors="coerce")
    return None


def _infer_frequency(dt_series: pd.Series) -> str:
    unique_dates = pd.Series(dt_series.dropna().unique()).sort_values()
    if len(unique_dates) < 3:
        return "irregular"
    median_days = unique_dates.diff().dropna().dt.total_seconds().median() / 86400.0
    if 0.8 <= median_days <= 1.5:
        return "D"
    if 6.0 <= median_days <= 8.0:
        return "W"
    if 27.0 <= median_days <= 32.0:
        return "M"
    if 85.0 <= median_days <= 95.0:
        return "Q"
    if 360.0 <= median_days <= 370.0:
        return "Y"
    return "irregular"


def build_parquet_bytes(df: pd.DataFrame) -> tuple[bytes, dict[str, str]]:
    """Normalizes columns into a clean PyArrow-compatible Parquet sidecar."""
    normalized = pd.DataFrame(index=df.index)
    schema_map: dict[str, str] = {}

    for col in df.columns:
        s = df[col]
        if pd.api.types.is_bool_dtype(s):
            normalized[col] = s.astype("boolean")
            schema_map[col] = "boolean"
        elif pd.api.types.is_datetime64_any_dtype(s):
            normalized[col] = s
            schema_map[col] = "datetime"
        elif pd.api.types.is_numeric_dtype(s):
            normalized[col] = pd.to_numeric(s, errors="coerce")
            schema_map[col] = "numeric"
        else:
            dt = _coerce_datetime_series(s)
            if dt is not None:
                normalized[col] = dt
                schema_map[col] = "datetime"
            else:
                num = _coerce_numeric_series(s)
                if num is not None:
                    normalized[col] = num
                    schema_map[col] = "numeric"
                else:
                    normalized[col] = s.where(s.notna(), None).astype("string")
                    schema_map[col] = "string"

    pyarrow_mod = _try_import_pyarrow()
    if pyarrow_mod is not None:
        pa, pq = pyarrow_mod
        table = pa.Table.from_pandas(normalized, preserve_index=False)
        buf = io.BytesIO()
        pq.write_table(table, buf, compression="snappy")
        return buf.getvalue(), schema_map

    # Portable fallback (gzipped UTF-8 CSV) when PyArrow native library is unavailable.
    csv_buf = io.BytesIO()
    with gzip.GzipFile(fileobj=csv_buf, mode="wb") as gz:
        gz.write(normalized.to_csv(index=False).encode("utf-8"))
    return csv_buf.getvalue(), schema_map


def profile_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    """Computes full deterministic data profile & documented 0-100 Data Quality Score."""
    start = time.perf_counter()
    row_count = int(len(df))
    col_count = int(len(df.columns))
    total_cells = max(1, row_count * col_count)

    missing_cells = int(df.isna().sum().sum())
    missing_cell_ratio = missing_cells / total_cells
    duplicate_row_count = int(df.duplicated().sum())

    columns_profile: list[dict[str, Any]] = []
    date_columns: list[dict[str, Any]] = []
    warnings_list: list[dict[str, Any]] = []
    numeric_frame: dict[str, pd.Series] = {}

    outlier_ratio_sum = 0.0
    numeric_col_count = 0
    hygiene_penalties = 0.0

    for col in df.columns:
        s = df[col]
        missing_count = int(s.isna().sum())
        missing_pct = round((missing_count / max(1, row_count)) * 100.0, 2)
        unique_count = int(s.nunique(dropna=True))

        inferred_type = "categorical"
        outlier_count = 0
        col_entry: dict[str, Any] = {
            "name": col,
            "inferred_type": inferred_type,
            "missing_count": missing_count,
            "missing_pct": missing_pct,
            "unique_count": unique_count,
            "outlier_count": 0,
        }

        # Check boolean first
        if pd.api.types.is_bool_dtype(s):
            inferred_type = "boolean"
            col_entry["inferred_type"] = inferred_type
        else:
            dt = _coerce_datetime_series(s)
            if dt is not None:
                inferred_type = "datetime"
                col_entry["inferred_type"] = inferred_type
                valid_dt = dt.dropna()
                if len(valid_dt) > 0:
                    min_dt = valid_dt.min().strftime("%Y-%m-%d")
                    max_dt = valid_dt.max().strftime("%Y-%m-%d")
                    freq = _infer_frequency(valid_dt)
                    col_entry["min"] = min_dt
                    col_entry["max"] = max_dt
                    date_columns.append({"column": col, "min": min_dt, "max": max_dt, "frequency": freq})
            else:
                num = _coerce_numeric_series(s)
                if num is not None:
                    inferred_type = "numeric"
                    col_entry["inferred_type"] = inferred_type
                    valid_num = num.dropna()
                    if len(valid_num) > 0:
                        q1 = float(valid_num.quantile(0.25))
                        q3 = float(valid_num.quantile(0.75))
                        iqr = q3 - q1
                        if iqr > 0:
                            lower = q1 - 1.5 * iqr
                            upper = q3 + 1.5 * iqr
                            outlier_count = int(((valid_num < lower) | (valid_num > upper)).sum())
                        col_entry.update(
                            {
                                "outlier_count": outlier_count,
                                "mean": _safe_float(valid_num.mean(), 2),
                                "median": _safe_float(valid_num.median(), 2),
                                "std": _safe_float(valid_num.std(ddof=1) if len(valid_num) > 1 else 0.0, 2),
                                "min": _safe_float(valid_num.min(), 2),
                                "max": _safe_float(valid_num.max(), 2),
                                "p25": _safe_float(q1, 2),
                                "p75": _safe_float(q3, 2),
                                "iqr": _safe_float(iqr, 2),
                            }
                        )
                        numeric_frame[col] = num
                        numeric_col_count += 1
                        outlier_ratio_sum += outlier_count / max(1, len(valid_num))
                        if outlier_count > 0:
                            warnings_list.append(
                                {
                                    "severity": "warning",
                                    "column": col,
                                    "message": f"{outlier_count} IQR outlier(s) detected outside [{round(q1 - 1.5 * iqr, 2)}, {round(q3 + 1.5 * iqr, 2)}].",
                                }
                            )
                else:
                    # Categorical vs free text heuristic
                    non_null_str = s.dropna().astype(str)
                    avg_len = float(non_null_str.str.len().mean()) if len(non_null_str) > 0 else 0.0
                    inferred_type = "text" if avg_len > 48 or unique_count > max(100, row_count * 0.7) else "categorical"
                    col_entry["inferred_type"] = inferred_type
                    vc = non_null_str.str.strip().value_counts().head(10)
                    col_entry["top_values"] = [
                        {"value": str(k), "count": int(v), "pct": round((int(v) / max(1, row_count)) * 100.0, 2)}
                        for k, v in vc.items()
                    ]

        if missing_pct >= 20.0:
            warnings_list.append(
                {"severity": "critical", "column": col, "message": f"High missingness ({missing_pct:.1f}% missing)."}
            )
        elif missing_pct >= 5.0:
            warnings_list.append(
                {"severity": "warning", "column": col, "message": f"Moderate missingness ({missing_pct:.1f}% missing)."}
            )

        if unique_count <= 1 and row_count > 1:
            hygiene_penalties += 3.0
            warnings_list.append(
                {"severity": "info", "column": col, "message": "Constant or all-null column adds no analytical variance."}
            )
        if col.startswith("column_"):
            hygiene_penalties += 2.0

        columns_profile.append(col_entry)

    if duplicate_row_count > 0:
        dup_pct = (duplicate_row_count / max(1, row_count)) * 100.0
        warnings_list.append(
            {
                "severity": "warning" if dup_pct >= 5.0 else "info",
                "message": f"{duplicate_row_count:,} duplicate row(s) detected ({dup_pct:.2f}% of dataset).",
            }
        )

    if date_columns:
        dc = date_columns[0]
        warnings_list.append(
            {
                "severity": "info",
                "column": dc["column"],
                "message": f"Detected date range {dc['min']} to {dc['max']} (frequency: {dc['frequency']}).",
            }
        )

    # Pearson correlation matrix across numeric columns (cap at 15 cols for payload hygiene)
    corr_cols = list(numeric_frame.keys())[:15]
    corr_matrix: list[list[float]] = []
    if len(corr_cols) >= 2:
        num_df = pd.DataFrame({c: numeric_frame[c] for c in corr_cols})
        corr_df = num_df.corr(method="pearson").fillna(0.0)
        corr_matrix = [[_safe_float(v, 3) or 0.0 for v in row] for row in corr_df.to_numpy()]
    elif len(corr_cols) == 1:
        corr_matrix = [[1.0]]

    # Documented Data Quality Score (0-100):
    # - Completeness: 45 pts
    # - Duplicate uniqueness: 20 pts
    # - Outlier health: 15 pts
    # - Schema hygiene: 20 pts
    completeness_score = 45.0 * (1.0 - min(1.0, missing_cell_ratio))
    dup_ratio = duplicate_row_count / max(1, row_count)
    uniqueness_score = 20.0 * (1.0 - min(1.0, dup_ratio * 2.0))
    avg_outlier_ratio = (outlier_ratio_sum / numeric_col_count) if numeric_col_count > 0 else 0.0
    outlier_score = 15.0 * (1.0 - min(1.0, avg_outlier_ratio * 5.0))
    hygiene_score = max(0.0, 20.0 - hygiene_penalties)
    quality_score = round(min(100.0, max(0.0, completeness_score + uniqueness_score + outlier_score + hygiene_score)), 2)

    duration_ms = int((time.perf_counter() - start) * 1000)
    return {
        "quality_score": quality_score,
        "row_count": row_count,
        "column_count": col_count,
        "duplicate_row_count": duplicate_row_count,
        "missing_cell_ratio": round(missing_cell_ratio, 5),
        "date_columns": date_columns,
        "columns": columns_profile,
        "correlations": {"columns": corr_cols, "matrix": corr_matrix},
        "warnings": warnings_list,
        "profile_duration_ms": duration_ms,
        "quality_rubric": {
            "completeness": round(completeness_score, 2),
            "uniqueness": round(uniqueness_score, 2),
            "outlier_health": round(outlier_score, 2),
            "schema_hygiene": round(hygiene_score, 2),
        },
    }


def read_parquet_preview(parquet_bytes: bytes, *, limit: int = 50, offset: int = 0) -> dict[str, Any]:
    if parquet_bytes[:2] == b"\x1f\x8b":
        # Gzipped CSV fallback sidecar
        with gzip.GzipFile(fileobj=io.BytesIO(parquet_bytes), mode="rb") as gz:
            full_df = pd.read_csv(io.BytesIO(gz.read()))
        total_rows = int(len(full_df))
        df = full_df.iloc[offset : offset + limit]
        col_names = [str(c) for c in full_df.columns]
    else:
        pyarrow_mod = _try_import_pyarrow()
        if pyarrow_mod is None:
            raise RuntimeError("PyArrow is required to read native Parquet sidecars in this environment.")
        _, pq = pyarrow_mod
        table = pq.read_table(io.BytesIO(parquet_bytes))
        total_rows = int(table.num_rows)
        sliced = table.slice(offset, limit)
        df = sliced.to_pandas()
        col_names = [str(c) for c in table.column_names]

    rows: list[dict[str, Any]] = []
    for rec in df.to_dict(orient="records"):
        clean: dict[str, Any] = {}
        for k, v in rec.items():
            if pd.isna(v):
                clean[str(k)] = None
            elif isinstance(v, pd.Timestamp):
                clean[str(k)] = v.strftime("%Y-%m-%d")
            elif isinstance(v, (np.floating, float)):
                clean[str(k)] = _safe_float(v, 4)
            elif isinstance(v, (np.integer,)):
                clean[str(k)] = int(v)
            elif isinstance(v, (np.bool_,)):
                clean[str(k)] = bool(v)
            else:
                clean[str(k)] = str(v) if not isinstance(v, (int, bool, str)) else v
        rows.append(clean)

    return {
        "columns": col_names,
        "rows": rows,
        "total_rows": total_rows,
        "limit": limit,
        "offset": offset,
    }
