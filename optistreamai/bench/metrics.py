"""Point level and event level metrics for labeled fault detection."""
from __future__ import annotations

import numpy as np
import pandas as pd


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Contiguous True runs as (start, end) inclusive index pairs."""
    out, start = [], None
    for i, m in enumerate(mask):
        if m and start is None:
            start = i
        elif not m and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(mask) - 1))
    return out


def evaluate(flags: np.ndarray, labels: np.ndarray, faults: pd.DataFrame,
             offset: int, step_min: int = 5, grace: int = 12) -> dict:
    """Score one stream's test period.

    ``flags`` and ``labels`` cover the test period. ``faults`` has
    start_idx/end_idx in full-series coordinates and ``offset`` is the full
    series index of the first test point. A flagged run counts as a false
    alarm only if it does not overlap any fault window extended by
    ``grace`` points (recovery transients are not penalised).
    """
    flags = np.asarray(flags, bool)
    labels = np.asarray(labels, bool)
    tp = int((flags & labels).sum())
    fp = int((flags & ~labels).sum())
    fn = int((~flags & labels).sum())

    near = np.zeros(len(flags), bool)
    detected, delays, per_type = 0, [], []
    for f in faults.itertuples():
        s, e = f.start_idx - offset, f.end_idx - offset
        near[s:min(len(flags), e + grace + 1)] = True
        hits = np.flatnonzero(flags[s:e + 1])
        hit = len(hits) > 0
        detected += hit
        if hit:
            delays.append(int(hits[0]) * step_min)
        per_type.append((f.type, hit, int(hits[0]) * step_min if hit else None))

    false_alarms = sum(1 for a, b in runs(flags) if not near[a:b + 1].any())
    return {"tp": tp, "fp": fp, "fn": fn, "faults": len(faults),
            "detected": detected, "delays": delays,
            "false_alarms": false_alarms, "per_type": per_type}


def summarize(parts: list[dict], test_days: float) -> dict:
    tp = sum(p["tp"] for p in parts)
    fp = sum(p["fp"] for p in parts)
    fn = sum(p["fn"] for p in parts)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    faults = sum(p["faults"] for p in parts)
    det = sum(p["detected"] for p in parts)
    delays = [d for p in parts for d in p["delays"]]
    fa = sum(p["false_alarms"] for p in parts)
    by_type: dict[str, list[bool]] = {}
    for p in parts:
        for typ, hit, _ in p["per_type"]:
            by_type.setdefault(typ, []).append(hit)
    return {
        "event_recall": det / faults if faults else 0.0,
        "faults_detected": f"{det}/{faults}",
        "median_delay_min": float(np.median(delays)) if delays else float("nan"),
        "false_alarms_per_stream_day": fa / (len(parts) * test_days),
        "point_precision": prec, "point_recall": rec, "point_f1": f1,
        "recall_by_type": {t: sum(v) / len(v) for t, v in sorted(by_type.items())},
    }
