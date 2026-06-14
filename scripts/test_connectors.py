"""Offline tests for the connectors (no GCP required).

Covers:
  - the generic RawEvent -> frames -> Dataset path (Pub/Sub / Kafka / files),
  - the BigQuery mapping using an injected fake query (no network),
  - Pub/Sub message parsing.

Run: python scripts/test_connectors.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from optistreamai.connectors.base import build_dataset_from_raw_events  # noqa: E402
from optistreamai.connectors.bigquery import build_dataset_from_bigquery  # noqa: E402
from optistreamai.connectors.pubsub import parse_message  # noqa: E402
from optistreamai.generators import generate_raw_events  # noqa: E402
from optistreamai.streams import STREAMS  # noqa: E402

failures = 0
MINUTE = 60_000


def check(name, cond):
    global failures
    if not cond:
        failures += 1
        print("  FAIL:", name)
    else:
        print("  OK  :", name)


def dataset_is_sane(ds):
    if len(ds.frames) != 5:
        return False
    for df in ds.frames.values():
        cols = ["plays", "quality_score", "anomaly_score", "forecast",
                "lower", "upper", "valid_events", "rejected_events"]
        if not np.isfinite(df[cols].to_numpy(dtype=float)).all():
            return False
        if not df["anomaly_score"].between(0, 1).all():
            return False
        if not df["quality_score"].between(38, 100).all():
            return False
    return True


now = int(time.time() * 1000)

# 1) RawEvent path (Pub/Sub / Kafka / files)
raw = generate_raw_events(now)
ds_raw = build_dataset_from_raw_events(raw, now, source="pubsub")
check("raw-events path builds 5 sane frames", dataset_is_sane(ds_raw))
check("raw-events source label", ds_raw.source == "pubsub")
check("raw-events ran ARIMA/IF (has incidents or anomalies list)",
      isinstance(ds_raw.anomalies, list))


# 2) BigQuery path with an injected fake query (no network)
def fake_query(_sql: str) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    points = 90
    start = now - (points - 1) * MINUTE
    rows = []
    for s in STREAMS:
        for i in range(points):
            base = s.baseline_plays
            spike = 4.0 if (s.id == "eu-live" and 40 <= i <= 50) else 1.0
            rows.append({
                "ts_ms": start + i * MINUTE,
                "stream_id": s.id,
                "plays": max(0, int(base * 0.01 + rng.normal(0, 3))),
                "buffer_ms": float(420 * spike + rng.normal(0, 20)),
                "latency_ms": float(90 + rng.normal(0, 8)),
                "errors": int(max(0, rng.normal(2, 1) * spike)),
                "ad_beacon_rate": float(np.clip(0.98 + rng.normal(0, 0.01), 0, 1)),
                "events": int(base * 0.05 + rng.normal(0, 5)),
            })
    return pd.DataFrame(rows)


ds_bq = build_dataset_from_bigquery("proj.dataset.events", now,
                                    run_query=fake_query)
check("bigquery mapping builds 5 sane frames", dataset_is_sane(ds_bq))
check("bigquery source label", ds_bq.source == "bigquery")


# 3) Pub/Sub message parsing
import json  # noqa: E402

msg = json.dumps({
    "event_id": "evt-1", "stream_id": "us-east-hvod",
    "timestamp": now, "received_at": now + 500, "event_type": "play",
    "plays": 1, "buffer_ms": 410, "latency_ms": 88,
}).encode("utf-8")
ev = parse_message(msg)
check("parse_message maps fields",
      ev.event_id == "evt-1" and ev.stream_id == "us-east-hvod"
      and ev.event_type == "play" and ev.plays == 1 and ev.timestamp == now)

print("\n==== connector tests ====")
print("raw->frames anomalies :", len(ds_raw.anomalies),
      "| incidents:", len(ds_raw.incidents))
print("bigquery anomalies    :", len(ds_bq.anomalies),
      "| incidents:", len(ds_bq.incidents), "| backend:", ds_bq.arima_backend)
print("=========================")
print("\nALL CONNECTOR TESTS PASSED" if failures == 0
      else f"\n{failures} CONNECTOR TEST(S) FAILED")
sys.exit(1 if failures else 0)
