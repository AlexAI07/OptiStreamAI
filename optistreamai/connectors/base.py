"""Source-agnostic helpers: turn RawEvent streams into per-stream feature frames,
then into a full Dataset via the existing analysis pipeline.

Used by the Pub/Sub, Kafka, file, and webhook paths (anything that yields
RawEvent objects). The expected RawEvent schema is defined in
``optistreamai.validation.RawEvent``.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..pipeline import Dataset, analyze_frames
from ..streams import STREAMS
from ..validation import RawEvent, validate_batch

MINUTE_MS = 60_000


def aggregate_raw_to_frames(
    events: list[RawEvent], now: int, points: int = 180
) -> dict[str, pd.DataFrame]:
    """Bucket raw events into one feature row per stream per minute.

    Produces the columns pipeline.analyze_frames needs: ts, plays, buffer_ms,
    latency_ms, errors, ad_beacon_rate, lag, events, reject_rate.
    """
    start = now - (points - 1) * MINUTE_MS
    stream_ids = [s.id for s in STREAMS]

    # per-bucket reject counts from the deterministic validator
    vres = validate_batch(events)
    rejects: dict[tuple[str, int], int] = {}
    for f in vres.failures:
        b = _bucket(f.ts, start, points)
        if b is not None:
            rejects[(f.stream_id, b)] = rejects.get((f.stream_id, b), 0) + 1

    # accumulators per (stream, bucket)
    agg: dict[str, dict[int, dict]] = {s: {} for s in stream_ids}
    for e in events:
        if not e.stream_id or e.timestamp is None or e.stream_id not in agg:
            continue
        b = _bucket(e.timestamp, start, points)
        if b is None:
            continue
        cell = agg[e.stream_id].setdefault(
            b, {"plays": 0, "events": 0, "errors": 0, "ad_start": 0,
                "ad_complete": 0, "buffer": [], "latency": [], "lag": []})
        cell["events"] += 1
        if e.event_type == "play":
            cell["plays"] += 1
        elif e.event_type == "error":
            cell["errors"] += 1
        elif e.event_type == "ad_start":
            cell["ad_start"] += 1
        elif e.event_type == "ad_complete":
            cell["ad_complete"] += 1
        cell["buffer"].append(float(e.buffer_ms))
        cell["latency"].append(float(e.latency_ms))
        cell["lag"].append(max(0.0, (e.received_at - e.timestamp) / 1000.0))

    frames: dict[str, pd.DataFrame] = {}
    for sid in stream_ids:
        rows = []
        for b in range(points):
            ts = start + b * MINUTE_MS
            cell = agg[sid].get(b)
            if cell and cell["events"]:
                ad_total = cell["ad_start"]
                ad_rate = (cell["ad_complete"] / ad_total) if ad_total else np.nan
                rej = rejects.get((sid, b), 0)
                rows.append({
                    "ts": ts,
                    "plays": cell["plays"],
                    "buffer_ms": float(np.mean(cell["buffer"])),
                    "latency_ms": float(np.mean(cell["latency"])),
                    "errors": cell["errors"],
                    "ad_beacon_rate": ad_rate,
                    "lag": float(np.mean(cell["lag"])),
                    "events": cell["events"],
                    "reject_rate": rej / cell["events"],
                })
            else:
                rows.append({"ts": ts, "plays": np.nan, "buffer_ms": np.nan,
                             "latency_ms": np.nan, "errors": np.nan,
                             "ad_beacon_rate": np.nan, "lag": np.nan,
                             "events": np.nan, "reject_rate": np.nan})
        frames[sid] = _fill_gaps(pd.DataFrame(rows))
    return frames


def _bucket(ts: int, start: int, points: int) -> int | None:
    b = round((ts - start) / MINUTE_MS)
    return b if 0 <= b < points else None


def _fill_gaps(df: pd.DataFrame) -> pd.DataFrame:
    """Interpolate/fill empty minute buckets so detectors get a continuous series.
    Tolerant of optional columns (events/reject_rate may be added later)."""
    df = df.copy()
    candidates = ["plays", "buffer_ms", "latency_ms", "errors",
                  "ad_beacon_rate", "lag", "events", "reject_rate"]
    present = [c for c in candidates if c in df.columns]
    for c in present:
        df[c] = df[c].interpolate(limit_direction="both")
    defaults = {"plays": 0, "buffer_ms": 400, "latency_ms": 90, "errors": 0,
                "ad_beacon_rate": 0.985, "lag": 4, "events": 0, "reject_rate": 0.003}
    df = df.fillna(value={k: v for k, v in defaults.items() if k in df.columns})
    for c in ("plays", "events", "errors"):
        if c in df.columns:
            df[c] = df[c].clip(lower=0).round().astype(int)
    if "ad_beacon_rate" in df.columns:
        df["ad_beacon_rate"] = df["ad_beacon_rate"].clip(0.0, 1.0)
    return df


def build_dataset_from_raw_events(
    events: list[RawEvent], now: int, points: int = 180, source: str = "raw"
) -> Dataset:
    """Full Dataset from any RawEvent source (Pub/Sub, Kafka, files, webhooks)."""
    frames = aggregate_raw_to_frames(events, now, points)
    return analyze_frames(frames, now, None, events, source=source)
