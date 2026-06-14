"""Aggregation, filtering, and formatting helpers shared by the UI."""
from __future__ import annotations

import pandas as pd

from .streams import STREAMS, Stream

RANGE_MS = {
    "1h": 60 * 60_000,
    "3h": 3 * 60 * 60_000,
    "6h": 6 * 60 * 60_000,
    "24h": 24 * 60 * 60_000,
}


def filtered_streams(filters: dict) -> list[Stream]:
    return [
        s for s in STREAMS
        if (filters.get("platform", "all") in ("all", s.platform))
        and (filters.get("region", "all") in ("all", s.region))
        and (filters.get("stream_type", "all") in ("all", s.type))
    ]


def in_range(ts: int, now: int, rng: str) -> bool:
    return ts >= now - RANGE_MS[rng]


def slice_points(df: pd.DataFrame, now: int, rng: str) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    return df[df["ts"] >= now - RANGE_MS[rng]]


def aggregate_series(frames: dict[str, pd.DataFrame],
                     stream_ids: list[str]) -> pd.DataFrame:
    """Combine streams by row index: counts summed, rates/scores averaged."""
    cols = [frames[s] for s in stream_ids if s in frames and not frames[s].empty]
    if not cols:
        return pd.DataFrame()
    n = min(len(c) for c in cols)
    cols = [c.iloc[len(c) - n:].reset_index(drop=True) for c in cols]
    out = pd.DataFrame()
    out["ts"] = cols[0]["ts"]
    for c in ("plays", "valid_events", "rejected_events", "errors"):
        out[c] = sum(df[c] for df in cols)
    out["throughput"] = sum(df["throughput"] for df in cols).round(1)
    for c in ("buffer_ms", "latency_ms", "lag", "ad_beacon_rate", "quality_score"):
        out[c] = (sum(df[c] for df in cols) / len(cols)).round(2)
    for c in ("forecast", "lower", "upper"):
        out[c] = sum(df[c] for df in cols)
    out["anomaly_score"] = pd.concat([df["anomaly_score"] for df in cols],
                                     axis=1).max(axis=1).round(3)
    return out


def stream_status(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return "offline"
    recent = df.tail(5)
    q = recent["quality_score"].mean()
    a = recent["anomaly_score"].max()
    if a >= 0.8 or q < 70:
        return "critical"
    if a >= 0.5 or q < 88:
        return "degraded"
    return "healthy"


def pct(n: float, d: float) -> float:
    return (n / d * 100) if d else 0.0


def fmt_num(n: float) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 10_000:
        return f"{n / 1_000:.1f}k"
    return f"{round(n):,}"


def fmt_time(ts: int) -> str:
    return pd.Timestamp(ts, unit="ms").strftime("%H:%M")


def fmt_duration(ms: float) -> str:
    minutes = round(ms / 60000)
    if minutes < 60:
        return f"{minutes}m"
    return f"{minutes // 60}h {minutes % 60}m"


SEVERITY_RANK = {"critical": 3, "high": 2, "medium": 1, "low": 0}
