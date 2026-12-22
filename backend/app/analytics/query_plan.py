"""Safe, parameterized QueryPlan validator and deterministic DataFrame executor (zero raw SQL)."""
import gzip
import hashlib
import io
import json
import math
import time
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from app.analytics.profiler import _try_import_pyarrow
from app.core.errors import AppError

AllowedAgg = Literal["sum", "mean", "median", "min", "max", "count", "nunique", "std"]
AllowedOp = Literal["eq", "neq", "gt", "gte", "lt", "lte", "in", "contains", "is_null", "not_null"]


class QueryMetric(BaseModel):
    column: str
    agg: AllowedAgg
    alias: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")


class QueryFilter(BaseModel):
    column: str
    op: AllowedOp
    value: Any = None


class QueryOrderBy(BaseModel):
    field: str
    direction: Literal["asc", "desc"] = "desc"


class QueryPlan(BaseModel):
    metrics: list[QueryMetric] = Field(min_length=1, max_length=8)
    group_by: list[str] = Field(default_factory=list, max_length=3)
    filters: list[QueryFilter] = Field(default_factory=list, max_length=10)
    order_by: list[QueryOrderBy] = Field(default_factory=list, max_length=3)
    limit: int = Field(default=20, ge=1, le=200)
    chart_hint: Literal["bar", "line", "area", "scatter"] = "bar"
    chart_title: str | None = Field(default=None, max_length=140)


def load_dataframe_from_sidecar(sidecar_bytes: bytes) -> pd.DataFrame:
    if sidecar_bytes[:2] == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=io.BytesIO(sidecar_bytes), mode="rb") as gz:
            return pd.read_csv(io.BytesIO(gz.read()))
    pyarrow_mod = _try_import_pyarrow()
    if pyarrow_mod is None:
        raise AppError(
            status_code=503,
            code="PARQUET_UNAVAILABLE",
            message="PyArrow is required to read native Parquet sidecars in this environment.",
        )
    _, pq = pyarrow_mod
    return pq.read_table(io.BytesIO(sidecar_bytes)).to_pandas()


def _json_safe(val: Any) -> Any:
    if val is None or (isinstance(val, float) and not math.isfinite(val)):
        return None
    if pd.isna(val):
        return None
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating, float)):
        return round(float(val), 4)
    if isinstance(val, (np.bool_,)):
        return bool(val)
    if isinstance(val, pd.Timestamp):
        return val.strftime("%Y-%m-%d")
    return val


def validate_query_plan_against_columns(plan: QueryPlan, columns: list[str]) -> None:
    col_set = set(columns)
    for m in plan.metrics:
        if m.column not in col_set:
            raise AppError(
                status_code=400,
                code="INVALID_QUERY_COLUMN",
                message=f"Metric column '{m.column}' does not exist in dataset.",
            )
    for g in plan.group_by:
        if g not in col_set:
            raise AppError(
                status_code=400,
                code="INVALID_QUERY_COLUMN",
                message=f"Group-by column '{g}' does not exist in dataset.",
            )
    for f in plan.filters:
        if f.column not in col_set:
            raise AppError(
                status_code=400,
                code="INVALID_QUERY_COLUMN",
                message=f"Filter column '{f.column}' does not exist in dataset.",
            )


def execute_query_plan(
    df: pd.DataFrame,
    plan: QueryPlan,
    *,
    dataset_version_id: str,
) -> dict[str, Any]:
    start = time.perf_counter()
    validate_query_plan_against_columns(plan, [str(c) for c in df.columns])

    filtered = df.copy()
    for flt in plan.filters:
        s = filtered[flt.column]
        if flt.op == "eq":
            filtered = filtered[s == flt.value]
        elif flt.op == "neq":
            filtered = filtered[s != flt.value]
        elif flt.op == "gt":
            filtered = filtered[pd.to_numeric(s, errors="coerce") > float(flt.value)] if not pd.api.types.is_datetime64_any_dtype(s) else filtered[s > pd.to_datetime(flt.value)]
        elif flt.op == "gte":
            if pd.api.types.is_datetime64_any_dtype(s) or "date" in flt.column.lower():
                filtered = filtered[pd.to_datetime(s, errors="coerce") >= pd.to_datetime(flt.value)]
            else:
                filtered = filtered[pd.to_numeric(s, errors="coerce") >= float(flt.value)]
        elif flt.op == "lt":
            filtered = filtered[pd.to_numeric(s, errors="coerce") < float(flt.value)] if not pd.api.types.is_datetime64_any_dtype(s) else filtered[s < pd.to_datetime(flt.value)]
        elif flt.op == "lte":
            if pd.api.types.is_datetime64_any_dtype(s) or "date" in flt.column.lower():
                filtered = filtered[pd.to_datetime(s, errors="coerce") <= pd.to_datetime(flt.value)]
            else:
                filtered = filtered[pd.to_numeric(s, errors="coerce") <= float(flt.value)]
        elif flt.op == "in":
            vals = flt.value if isinstance(flt.value, list) else [flt.value]
            filtered = filtered[s.isin(vals)]
        elif flt.op == "contains":
            filtered = filtered[s.astype(str).str.contains(str(flt.value or ""), case=False, na=False, regex=False)]
        elif flt.op == "is_null":
            filtered = filtered[s.isna()]
        elif flt.op == "not_null":
            filtered = filtered[s.notna()]

    agg_spec: dict[str, tuple[str, Any]] = {}
    for m in plan.metrics:
        if m.agg in ("sum", "mean", "median", "min", "max", "std"):
            filtered[m.column] = pd.to_numeric(filtered[m.column], errors="coerce")
        agg_spec[m.alias] = (m.column, m.agg)

    if plan.group_by:
        result_df = filtered.groupby(plan.group_by, dropna=False).agg(**agg_spec).reset_index()
    else:
        single_row: dict[str, Any] = {}
        for m in plan.metrics:
            col_s = filtered[m.column]
            single_row[m.alias] = _json_safe(getattr(col_s, m.agg)())
        result_df = pd.DataFrame([single_row])

    valid_fields = set(result_df.columns)
    sort_cols = [o.field for o in plan.order_by if o.field in valid_fields]
    sort_asc = [o.direction == "asc" for o in plan.order_by if o.field in valid_fields]
    if sort_cols:
        result_df = result_df.sort_values(by=sort_cols, ascending=sort_asc, na_position="last")

    result_df = result_df.head(plan.limit)
    rows = [{str(k): _json_safe(v) for k, v in rec.items()} for rec in result_df.to_dict(orient="records")]

    query_hash = hashlib.sha256(
        json.dumps({"v": dataset_version_id, "plan": plan.model_dump()}, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()

    x_key = plan.group_by[0] if plan.group_by else "metric"
    colors = ["#3B82F6", "#8B5CF6", "#10B981", "#F59E0B", "#38BDF8"]
    chart_data = rows if plan.group_by else [{"metric": m.alias, m.alias: rows[0][m.alias]} for m in plan.metrics]
    chart_spec = {
        "type": plan.chart_hint,
        "title": plan.chart_title or f"{', '.join(m.alias for m in plan.metrics)} by {x_key}",
        "x_key": x_key,
        "series": [
            {"key": m.alias, "label": m.alias.replace("_", " ").title(), "color": colors[idx % len(colors)]}
            for idx, m in enumerate(plan.metrics)
        ],
        "data": chart_data,
    }

    exec_ms = int((time.perf_counter() - start) * 1000)
    return {
        "query_hash": query_hash,
        "rows": rows,
        "row_count_returned": len(rows),
        "chart_spec": chart_spec,
        "execution_ms": exec_ms,
    }
