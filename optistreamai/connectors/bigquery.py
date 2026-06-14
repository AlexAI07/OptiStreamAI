"""Google BigQuery connector.

Aggregates a streaming-events table into one feature row per stream per minute,
then runs the analysis pipeline. The BigQuery SDK is imported lazily; pass a
custom ``run_query`` callable to test the mapping offline (no GCP needed).

Expected source table (rename in the query to match yours):
    project.dataset.streaming_events(
        event_id STRING, stream_id STRING, event_timestamp TIMESTAMP,
        event_type STRING, plays INT64, buffer_ms FLOAT64, latency_ms FLOAT64)
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from ..pipeline import Dataset, analyze_frames
from ..streams import STREAMS
from .base import _fill_gaps

MINUTE_MS = 60_000


def default_query(table: str, hours: int) -> str:
    """Minute-level aggregation query. ``table`` = `project.dataset.events`."""
    return f"""
SELECT
  UNIX_MILLIS(TIMESTAMP_TRUNC(event_timestamp, MINUTE)) AS ts_ms,
  stream_id,
  COUNTIF(event_type = 'play')                          AS plays,
  AVG(buffer_ms)                                        AS buffer_ms,
  AVG(latency_ms)                                       AS latency_ms,
  COUNTIF(event_type = 'error')                         AS errors,
  SAFE_DIVIDE(COUNTIF(event_type = 'ad_complete'),
              NULLIF(COUNTIF(event_type = 'ad_start'), 0)) AS ad_beacon_rate,
  COUNT(*)                                              AS events
FROM `{table}`
WHERE event_timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {hours} HOUR)
GROUP BY ts_ms, stream_id
ORDER BY ts_ms
"""


def frames_from_long_df(df: pd.DataFrame, now: int, points: int = 180
                        ) -> dict[str, pd.DataFrame]:
    """Pivot a long (ts_ms, stream_id, metrics) frame into per-stream frames."""
    start = now - (points - 1) * MINUTE_MS
    grid = [start + i * MINUTE_MS for i in range(points)]
    frames: dict[str, pd.DataFrame] = {}
    for s in STREAMS:
        sub = df[df["stream_id"] == s.id].copy()
        sub["bucket"] = ((sub["ts_ms"] - start) / MINUTE_MS).round().astype(int)
        sub = sub[(sub["bucket"] >= 0) & (sub["bucket"] < points)]
        by_bucket = sub.set_index("bucket")
        rows = []
        for i, ts in enumerate(grid):
            if i in by_bucket.index:
                r = by_bucket.loc[i]
                rows.append({
                    "ts": ts,
                    "plays": float(r["plays"]),
                    "buffer_ms": float(r["buffer_ms"]),
                    "latency_ms": float(r["latency_ms"]),
                    "errors": float(r["errors"]),
                    "ad_beacon_rate": float(r["ad_beacon_rate"]) if pd.notna(r.get("ad_beacon_rate")) else np.nan,
                    "lag": float(r["lag"]) if "lag" in r and pd.notna(r["lag"]) else np.nan,
                    "events": float(r["events"]) if "events" in r else np.nan,
                })
            else:
                rows.append({"ts": ts, "plays": np.nan, "buffer_ms": np.nan,
                             "latency_ms": np.nan, "errors": np.nan,
                             "ad_beacon_rate": np.nan, "lag": np.nan,
                             "events": np.nan})
        frames[s.id] = _fill_gaps(pd.DataFrame(rows))
    return frames


def build_dataset_from_bigquery(
    table: str,
    now: int,
    hours: int = 3,
    points: int = 180,
    run_query: Callable[[str], pd.DataFrame] | None = None,
    project: str | None = None,
    credentials=None,
) -> Dataset:
    """Build a Dataset from a BigQuery events table.

    table:     "project.dataset.streaming_events"
    run_query: optional callable(sql) -> DataFrame (inject for tests). When None,
               a google.cloud.bigquery.Client is created (lazy import).
    """
    sql = default_query(table, hours)
    if run_query is None:
        run_query = _make_bq_runner(project, credentials)
    df = run_query(sql)
    if "ts_ms" not in df.columns or "stream_id" not in df.columns:
        raise ValueError("query result must include ts_ms and stream_id columns")
    frames = frames_from_long_df(df, now, points)
    return analyze_frames(frames, now, None, None, source="bigquery")


def _make_bq_runner(project, credentials):
    def runner(sql: str) -> pd.DataFrame:
        from google.cloud import bigquery  # lazy import
        client = bigquery.Client(project=project, credentials=credentials)
        return client.query(sql).to_dataframe(create_bqstorage_client=False)
    return runner
