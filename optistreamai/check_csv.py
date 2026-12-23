"""Check your own data: learn the pattern, predict the trend, validate new data.

    python -m optistreamai.check_csv your_data.csv --time timestamp --value count

The CSV needs one time column and one numeric column, at a regular interval
of one day or shorter (daily, hourly, 5-minute). The file is split in two:

1. History, which the model learns the normal pattern from.
2. New data, which is compared with the predicted trend, one day at a time.

The model is the regression with ARMA(1,1) errors from ``trend.py``. For daily
data the seasonal shape is weekly. For shorter intervals it is the daily shape
plus weekend terms. Each prediction comes with a range, and a point outside
that range for ``persist`` consecutive points is flagged as a data anomaly.
Flagged points are not used to update the model, so one anomaly does not
distort the next day's prediction.

This is a batch replay of a file. It is not connected to a live source.
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.tools.sm_exceptions import ConvergenceWarning

from .trend import DayAheadTrend, TrendConfig, persist

DAY = pd.Timedelta(days=1)
MIN_HISTORY = {"daily": 28, "intraday": 14}  # days


def load_series(path, time_col: str, value_col: str, agg: str | None = None) -> pd.Series:
    """Read a CSV into a series on a regular time grid. Gaps become NaN."""
    df = pd.read_csv(path)
    for col in (time_col, value_col):
        if col not in df.columns:
            raise ValueError(f"column '{col}' not found. Columns: {', '.join(df.columns)}")
    raw = df[time_col]
    if pd.api.types.is_numeric_dtype(raw):
        if not raw.between(19000101, 21001231).all():
            raise ValueError(f"'{time_col}' holds numbers. Use dates such as 2026-12-01 13:00")
        raw = raw.astype(int).astype(str)  # 20261201, as in GA4 exports
    times = pd.to_datetime(raw, errors="coerce")
    if times.isna().any():
        raise ValueError(f"{int(times.isna().sum())} rows in '{time_col}' are not valid times")
    values = pd.to_numeric(df[value_col], errors="coerce")
    bad = values.isna() & df[value_col].notna()
    if bad.any():
        raise ValueError(f"{int(bad.sum())} rows in '{value_col}' are not numbers "
                         f"(first: {df[value_col][bad].iloc[0]!r})")
    if (values < 0).any():
        raise ValueError(f"'{value_col}' has negative values, which this method does not support")
    s = pd.Series(values.to_numpy(float), index=pd.DatetimeIndex(times)).sort_index()
    if s.index.has_duplicates:
        if agg is None:
            raise ValueError("several rows share the same time. Add --agg sum (counts) "
                             "or --agg mean (rates), or filter the file to one series")
        g = s.groupby(level=0)
        s = g.sum(min_count=1) if agg == "sum" else g.mean()
    if len(s) < 3:
        raise ValueError("not enough rows")
    step = s.index.to_series().diff().mode().iloc[0]
    if step > DAY or DAY % step != pd.Timedelta(0):
        raise ValueError(f"unsupported interval {step}. Use daily data or an interval "
                         "that divides a day evenly, such as 1 hour or 5 minutes")
    grid = pd.date_range(s.index[0], s.index[-1], freq=step)
    if not s.index.isin(grid).all():
        raise ValueError(f"times are not on a regular {step} grid. Aggregate the data first")
    return s.reindex(grid)


def check(series: pd.Series, split=None, confidence: float = 0.99,
          persist_points: int | None = None) -> pd.DataFrame:
    """Learn from data before ``split`` and validate everything from ``split`` on.

    Returns one row per new point: actual, expected, low, high, status
    ("ok", "anomaly" or "missing").
    """
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1")
    step = series.index[1] - series.index[0]
    daily = step == DAY
    per_day = int(DAY / step)
    if split is None:
        n_new = 14 if daily else 7 * per_day
        start = max(len(series) - n_new, 0)
    else:
        cut = pd.Timestamp(split)
        if series.index.tz is not None and cut.tz is None:
            cut = cut.tz_localize(series.index.tz)
        start = int(series.index.searchsorted(cut))
    if start >= len(series):
        raise ValueError("no data on or after the split date")
    need = MIN_HISTORY["daily" if daily else "intraday"]
    if series.iloc[:start].notna().sum() < need * per_day * 0.8:
        raise ValueError(f"need about {need} days of history before the new data")
    if persist_points is None:
        persist_points = 1 if daily else min(3, max(1, per_day // 8))
    if persist_points < 1:
        raise ValueError("persist must be at least 1")

    first = series.index[0]
    if daily:
        cfg = TrendConfig(period_day=7, k_day=3, weekend_days=(), offset=first.dayofweek)
    else:
        since_midnight = int((first - first.normalize()) / step)
        cfg = TrendConfig(period_day=per_day, k_day=min(6, (per_day - 1) // 2),
                          k_weekend=min(2, (per_day - 1) // 2),
                          offset=first.dayofweek * per_day + since_midnight)
    y = series.to_numpy(float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        model = DayAheadTrend(cfg).fit(y[:start])
    res = model._res
    if not res.mle_retvals["converged"]:  # continue from where fit() stopped
        res = res.model.fit(res.params, disp=False, maxiter=2000)

    n = len(y) - start
    expected, low, high = np.empty(n), np.empty(n), np.empty(n)
    flags = np.zeros(n, bool)
    breach = np.zeros(n, bool)
    for s in range(0, n, per_day):  # predict one day, then compare it
        e = min(s + per_day, n)
        exog = model._exog(start + s, e - s)
        fc = res.get_forecast(steps=e - s, exog=exog)
        ci = np.asarray(fc.conf_int(alpha=1 - confidence))
        expected[s:e] = np.clip(np.expm1(np.asarray(fc.predicted_mean)), 0, None)
        low[s:e] = np.clip(np.expm1(ci[:, 0]), 0, None)
        high[s:e] = np.expm1(ci[:, 1])
        new = y[start + s:start + e]
        breach[s:e] = (new < low[s:e]) | (new > high[s:e])  # NaN compares False
        flags[s:e] = persist(breach[:e], persist_points)[s:e]
        seen = np.where(breach[s:e], np.nan, np.log1p(new))
        res = res.append(seen, exog=exog, refit=False)

    actual = y[start:]
    status = np.where(np.isnan(actual), "missing", np.where(flags, "anomaly", "ok"))
    return pd.DataFrame({"actual": actual, "expected": expected, "low": low,
                         "high": high, "status": status},
                        index=series.index[start:].rename("time"))


def chart(result: pd.DataFrame, path, value_col: str) -> None:
    import plotly.graph_objects as go

    bad = result[result.status == "anomaly"]
    fig = go.Figure([
        go.Scatter(x=result.index, y=result.high, line_width=0, showlegend=False,
                   hoverinfo="skip"),
        go.Scatter(x=result.index, y=result.low, line_width=0, fill="tonexty",
                   fillcolor="rgba(42,120,214,0.18)", name="Predicted range"),
        go.Scatter(x=result.index, y=result.expected, name="Predicted trend",
                   line=dict(color="#2a78d6", dash="dash")),
        go.Scatter(x=result.index, y=result.actual, name="Actual", line_color="#333"),
        go.Scatter(x=bad.index, y=bad.actual, mode="markers", name="Data anomaly",
                   marker=dict(color="#d03b3b", size=9)),
    ])
    fig.update_layout(title=f"OptiStreamAI: {value_col}, actual and predicted",
                      yaxis_title=value_col, template="plotly_white", hovermode="x unified")
    fig.write_html(path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m optistreamai.check_csv",
                                 description="Find data anomalies in your own CSV.")
    ap.add_argument("csv")
    ap.add_argument("--time", required=True, help="name of the time column")
    ap.add_argument("--value", required=True, help="name of the numeric column")
    ap.add_argument("--split", help="first date treated as new data "
                    "(default: last 14 days for daily data, last 7 days otherwise)")
    ap.add_argument("--confidence", type=float, default=0.99,
                    help="width of the predicted range, 0 to 1 (default 0.99). "
                         "Higher means fewer flags")
    ap.add_argument("--persist", type=int,
                    help="consecutive points outside the range needed to flag "
                         "(default: 1 for daily data, 3 for hourly or shorter)")
    ap.add_argument("--agg", choices=["sum", "mean"],
                    help="how to combine rows that share the same time")
    ap.add_argument("--out", default="results", help="output folder (default: results)")
    a = ap.parse_args(argv)
    try:
        series = load_series(a.csv, a.time, a.value, a.agg)
        result = check(series, a.split, a.confidence, a.persist)
    except (ValueError, OSError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 2

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    result.round(3).to_csv(out / "validated.csv")
    chart(result, out / "chart.html", a.value)

    n_hist = len(series) - len(result)
    print(f"History:  {n_hist} points, {series.index[0]} to {series.index[n_hist - 1]}")
    print(f"New data: {len(result)} points, {result.index[0]} to {result.index[-1]}")
    bad = result[result.status == "anomaly"]
    print(f"Data anomalies: {len(bad)} points. Missing: {(result.status == 'missing').sum()}")
    if len(bad):
        print(bad.drop(columns="status").round(1).head(20).to_string())
        if len(bad) > 20:
            print(f"... and {len(bad) - 20} more")
    print(f"Saved {out / 'validated.csv'} and {out / 'chart.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
