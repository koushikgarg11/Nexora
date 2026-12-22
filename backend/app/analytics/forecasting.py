"""Deterministic time-series validation, baseline benchmarking, and statistical forecasting."""
import math
import warnings
from typing import Any, Literal

import numpy as np
import pandas as pd

MIN_OBSERVATIONS = 8
FREQ_ALIASES = {"D": "D", "W": "W", "M": "ME", "Q": "QE", "Y": "YE"}
FREQ_PERIODS = {"D": 7, "W": 4, "M": 12, "Q": 4, "Y": 1}

ForecastFreq = Literal["D", "W", "M", "Q", "Y"]


def _safe_num(val: Any, decimals: int = 2) -> float | None:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return round(f, decimals) if math.isfinite(f) else None


def _compute_metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float | None]:
    errors = actual - predicted
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(errors**2)))
    non_zero = np.abs(actual) > 1e-9
    mape = float(np.mean(np.abs(errors[non_zero] / actual[non_zero])) * 100.0) if np.any(non_zero) else None
    return {
        "mae": _safe_num(mae, 2),
        "rmse": _safe_num(rmse, 2),
        "mape": _safe_num(mape, 2),
    }


def _try_import_arima() -> Any | None:
    try:
        from statsmodels.tsa.arima.model import ARIMA  # type: ignore[import-not-found]

        return ARIMA
    except (ImportError, OSError):
        return None


def _fit_forecast_values(
    train: np.ndarray,
    steps: int,
    *,
    seasonal_period: int,
) -> tuple[str, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[str]]:
    """Fits ARIMA when statsmodels loads cleanly; otherwise falls back to damped linear-trend + residual intervals."""
    assumptions: list[str] = []
    arima_cls = _try_import_arima()
    if arima_cls is not None and len(train) >= 10:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                model = arima_cls(train, order=(1, 1, 1))
                fitted = model.fit()
                fc = fitted.get_forecast(steps=steps)
                mean = np.asarray(fc.predicted_mean, dtype=float)
                ci80 = np.asarray(fc.conf_int(alpha=0.20), dtype=float)
                ci95 = np.asarray(fc.conf_int(alpha=0.05), dtype=float)
                assumptions.append("Fitted ARIMA(1,1,1) via statsmodels with analytical prediction intervals.")
                return "arima", mean, ci80[:, 0], ci80[:, 1], ci95[:, 0], ci95[:, 1], assumptions
        except Exception as exc:
            assumptions.append(f"ARIMA fit fallback triggered ({type(exc).__name__}); used linear damped trend.")

    # Pure-NumPy damped linear trend fallback (deterministic & portable)
    x = np.arange(len(train), dtype=float)
    slope, intercept = np.polyfit(x, train, 1)
    fitted_vals = intercept + slope * x
    resid_std = float(np.std(train - fitted_vals, ddof=1)) if len(train) > 2 else float(np.std(train) + 1.0)
    resid_std = max(resid_std, 1e-6)
    future_x = np.arange(len(train), len(train) + steps, dtype=float)
    # Mildly damp the trend over longer horizons to prevent runaway extrapolation
    damp = np.array([0.9**i for i in range(1, steps + 1)])
    base = fitted_vals[-1]
    mean = base + np.cumsum(np.full(steps, slope) * damp)
    scale = np.sqrt(np.arange(1, steps + 1, dtype=float))
    ci80_low = mean - 1.2816 * resid_std * scale
    ci80_high = mean + 1.2816 * resid_std * scale
    ci95_low = mean - 1.9600 * resid_std * scale
    ci95_high = mean + 1.9600 * resid_std * scale
    model_label = "seasonal_naive" if (len(train) >= seasonal_period and seasonal_period > 1 and abs(slope) < 1e-6) else "ets"
    assumptions.append("Used deterministic damped linear-trend smoothing with empirical residual-based intervals.")
    return model_label, mean, ci80_low, ci80_high, ci95_low, ci95_high, assumptions


def run_time_series_forecast(
    df: pd.DataFrame,
    *,
    date_column: str,
    target_column: str,
    frequency: ForecastFreq = "M",
    horizon: int = 4,
) -> dict[str, Any]:
    if date_column not in df.columns:
        return {
            "status": "failed",
            "selected_model": "naive",
            "metrics": {"mae": None, "rmse": None, "mape": None},
            "series": [],
            "assumptions": [],
            "limitations": [f"Date column '{date_column}' not found in dataset."],
        }
    if target_column not in df.columns:
        return {
            "status": "failed",
            "selected_model": "naive",
            "metrics": {"mae": None, "rmse": None, "mape": None},
            "series": [],
            "assumptions": [],
            "limitations": [f"Target column '{target_column}' not found in dataset."],
        }

    work = df[[date_column, target_column]].copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        work[date_column] = pd.to_datetime(work[date_column], errors="coerce")
    work[target_column] = pd.to_numeric(work[target_column], errors="coerce")
    work = work.dropna(subset=[date_column, target_column])

    if work.empty:
        return {
            "status": "insufficient_data",
            "selected_model": "naive",
            "metrics": {"mae": None, "rmse": None, "mape": None},
            "series": [],
            "assumptions": [],
            "limitations": ["No valid date/numeric observations remain after dropping missing rows."],
        }

    pandas_freq = FREQ_ALIASES.get(frequency, "ME")
    ts = work.set_index(date_column)[target_column].resample(pandas_freq).sum()
    missing_periods = int((ts == 0).sum())
    n_obs = len(ts)

    if n_obs < MIN_OBSERVATIONS:
        return {
            "status": "insufficient_data",
            "selected_model": "naive",
            "metrics": {"mae": None, "rmse": None, "mape": None},
            "series": [
                {"date": idx.strftime("%Y-%m-%d"), "actual": _safe_num(val, 2)}
                for idx, val in ts.items()
            ],
            "assumptions": [f"Aggregated to '{frequency}' frequency yielding {n_obs} period(s)."],
            "limitations": [
                f"Insufficient observations ({n_obs} found; minimum {MIN_OBSERVATIONS} required for reliable holdout evaluation)."
            ],
        }

    values = ts.to_numpy(dtype=float)
    holdout = max(2, min(horizon, n_obs // 4))
    train, test = values[:-holdout], values[-holdout:]
    seasonal_period = FREQ_PERIODS.get(frequency, 12)

    # Baseline benchmark (naive last-value or seasonal naive when enough history exists)
    if len(train) >= seasonal_period and seasonal_period > 1:
        baseline_name = "seasonal_naive"
        baseline_pred = np.array([train[-seasonal_period + (i % seasonal_period)] for i in range(holdout)], dtype=float)
    else:
        baseline_name = "naive"
        baseline_pred = np.full(holdout, train[-1], dtype=float)
    baseline_metrics = _compute_metrics(test, baseline_pred)

    # Evaluate statistical model on holdout
    model_name, eval_pred, *_eval_ci, eval_assumptions = _fit_forecast_values(
        train, holdout, seasonal_period=seasonal_period
    )
    model_metrics = _compute_metrics(test, eval_pred)

    # Pick whichever has lower MAE on holdout
    use_model = (
        model_metrics["mae"] is not None
        and baseline_metrics["mae"] is not None
        and model_metrics["mae"] <= baseline_metrics["mae"]
    )
    if use_model:
        selected_model, fc_mean, ci80_lo, ci80_hi, ci95_lo, ci95_hi, final_assumptions = _fit_forecast_values(
            values, horizon, seasonal_period=seasonal_period
        )
        chosen_metrics = model_metrics
    else:
        selected_model = baseline_name
        chosen_metrics = baseline_metrics
        fc_mean = (
            np.array([values[-seasonal_period + (i % seasonal_period)] for i in range(horizon)], dtype=float)
            if baseline_name == "seasonal_naive"
            else np.full(horizon, values[-1], dtype=float)
        )
        spread = max(float(np.std(test - baseline_pred, ddof=1)) if len(test) > 1 else abs(values[-1]) * 0.1, 1e-6)
        scale = np.sqrt(np.arange(1, horizon + 1, dtype=float))
        ci80_lo = fc_mean - 1.2816 * spread * scale
        ci80_hi = fc_mean + 1.2816 * spread * scale
        ci95_lo = fc_mean - 1.9600 * spread * scale
        ci95_hi = fc_mean + 1.9600 * spread * scale
        final_assumptions = [
            f"Selected {baseline_name} baseline because it achieved lower holdout MAE than statistical candidate ({model_name})."
        ]

    last_idx = ts.index[-1]
    future_index = pd.date_range(start=last_idx, periods=horizon + 1, freq=pandas_freq)[1:]

    series_out: list[dict[str, Any]] = [
        {"date": idx.strftime("%Y-%m-%d"), "actual": _safe_num(val, 2)}
        for idx, val in ts.items()
    ]
    for i, fdate in enumerate(future_index):
        series_out.append(
            {
                "date": fdate.strftime("%Y-%m-%d"),
                "forecast": _safe_num(fc_mean[i], 2),
                "ci_80_low": _safe_num(ci80_lo[i], 2),
                "ci_80_high": _safe_num(ci80_hi[i], 2),
                "ci_95_low": _safe_num(ci95_lo[i], 2),
                "ci_95_high": _safe_num(ci95_hi[i], 2),
            }
        )

    assumptions = [
        f"Aggregated {len(work):,} rows to {n_obs} '{frequency}' period(s); holdout size = {holdout}.",
        *final_assumptions,
        *(eval_assumptions[:1] if use_model and not final_assumptions else []),
    ]
    limitations = [
        "Forecast intervals widen with horizon length; treat outer periods as directional guidance.",
        "Exogenous variables (holidays, price changes, marketing campaigns) are not modeled in univariate forecasting.",
    ]
    if missing_periods > 0:
        limitations.append(f"{missing_periods} zero/empty period(s) detected in resampled series.")

    return {
        "status": "completed",
        "selected_model": selected_model,
        "metrics": {
            **chosen_metrics,
            "baseline_model": baseline_name,
            "baseline_mae": baseline_metrics["mae"],
            "baseline_rmse": baseline_metrics["rmse"],
        },
        "series": series_out,
        "assumptions": assumptions,
        "limitations": limitations,
    }
