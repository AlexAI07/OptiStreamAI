"""Runtime smoke test for the OptiStreamAI engine (no UI).

Run: python scripts/smoke.py
Verifies the full pipeline with real ARIMA + IsolationForest and prints a summary.
"""
from __future__ import annotations

import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

from optistreamai.pipeline import build_dataset  # noqa: E402

failures = 0


def check(name: str, cond: bool):
    global failures
    if not cond:
        failures += 1
        print("  FAIL:", name)


now = int(time.time() * 1000)
ds = build_dataset(now)

check("5 streams", len(ds.frames) == 5)
for sid, df in ds.frames.items():
    check(f"{sid} has 180 rows", len(df) == 180)
    nums = df[["plays", "valid_events", "rejected_events", "buffer_ms",
               "latency_ms", "errors", "throughput", "lag", "quality_score",
               "forecast", "lower", "upper", "anomaly_score", "ad_beacon_rate"]]
    check(f"{sid} no NaN/Inf", bool(np.isfinite(nums.to_numpy(dtype=float)).all()))
    check(f"{sid} quality 38..100",
          bool((df["quality_score"].between(38, 100)).all()))
    check(f"{sid} anomaly_score 0..1",
          bool((df["anomaly_score"].between(0, 1)).all()))

check("anomalies detected", len(ds.anomalies) > 0)
check("anomalies have contributions",
      all(len(a.feature_contributions) > 0 for a in ds.anomalies))
check("issues produced", len(ds.issues) > 0)
check("validation rejected some", ds.raw_validation["rejected"] > 0)
check("validation covered >=3 rule types",
      len({i.issue_type for i in ds.issues if i.source == "validation"}) >= 3)
check("incidents correlated", len(ds.incidents) > 0)
check("every anomaly mapped to incident",
      all(a.incident_id for a in ds.anomalies))
check("feedback per incident", len(ds.feedback) == len(ds.incidents))
check("feedback timelines populated",
      all(len(f.timeline) == 5 for f in ds.feedback))

print("\n==== OptiStreamAI (Python) smoke test ====")
print("ARIMA backend     :", ds.arima_backend)
print("streams           :", len(ds.frames))
print("rows per stream   :", len(next(iter(ds.frames.values()))))
print("anomalies         :", len(ds.anomalies))
print("  by severity     :", dict(Counter(a.severity for a in ds.anomalies)))
print("  by model        :", dict(Counter(a.model for a in ds.anomalies)))
print("  by type         :", dict(Counter(a.type for a in ds.anomalies)))
print("issues            :", len(ds.issues),
      dict(Counter(i.source for i in ds.issues)))
print("raw validation    :", ds.raw_validation)
print("incidents         :", len(ds.incidents))
print("feedback items    :", len(ds.feedback))
print("==========================================")
print("\nALL CHECKS PASSED" if failures == 0 else f"\n{failures} CHECK(S) FAILED")
sys.exit(1 if failures else 0)
