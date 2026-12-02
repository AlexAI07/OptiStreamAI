"""Run the benchmark: every detector on every stream, scored on the test split.

Protocol (same for every detector):

1. Fit on the ``fit`` split (clean history).
2. Score the ``calib`` and ``test`` splits causally.
3. Calibrate: pick the lowest threshold that raises no alarm on the clean
   ``calib`` split after the persistence rule (default 3 consecutive points
   = 15 minutes). This gives every method the same false alarm budget.
4. Apply that threshold and persistence rule to the ``test`` split and score
   against the injected fault labels.

The OptiStreamAI trend detector is also reported with its fixed operating
rule (10 percent deviation, 3 consecutive points) with no calibration.

CLI::

    python -m optistreamai.bench.run --data data/bench --out results
    python -m optistreamai.bench.run --seed 7          # generate in memory
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..trend import persist
from . import faultgen
from .detectors import ALL, OptiStreamTrend
from .metrics import evaluate, summarize


def calibrate(calib_scores: np.ndarray, k: int) -> float:
    """Lowest threshold with no persistent alarm on clean calibration data."""
    s = np.nan_to_num(np.asarray(calib_scores, float), nan=0.0)
    if len(s) < k:
        return float(s.max())
    win_min = np.lib.stride_tricks.sliding_window_view(s, k).min(axis=1)
    return float(win_min.max()) * (1 + 1e-9)


def run(ds: faultgen.Dataset, persist_k: int = 3, detectors=None,
        fixed_trend_threshold: float = 0.10, verbose: bool = True) -> dict:
    detectors = detectors or ALL
    meta = ds.meta
    fit_end = meta["splits"]["fit"][1] + 1
    test_start = meta["splits"]["test"][0]
    n_calib = test_start - fit_end
    test_days = ds.config.test_days
    rows: dict[str, list[dict]] = {}
    timing: dict[str, float] = {}

    for sid, g in ds.kpis.groupby("stream_id", sort=True):
        g = g.reset_index(drop=True)
        y = g["value"].to_numpy(float)
        labels = g["label"].to_numpy()[test_start:]
        faults = ds.faults[ds.faults["stream_id"] == sid]
        for cls in detectors:
            det = cls()
            t0 = time.time()
            det.fit(y[:fit_end])
            sc = det.scores(y[fit_end:])
            timing[det.name] = timing.get(det.name, 0.0) + time.time() - t0
            thr = calibrate(sc[:n_calib], persist_k)
            flags = persist(sc[n_calib:] > thr, persist_k)
            rows.setdefault(det.name, []).append(
                evaluate(flags, labels, faults, test_start))
            if type(det) is OptiStreamTrend:
                flags = persist(sc[n_calib:] > fixed_trend_threshold, persist_k)
                key = f"optistreamai_trend_fixed_{int(fixed_trend_threshold*100)}pct"
                rows.setdefault(key, []).append(
                    evaluate(flags, labels, faults, test_start))
        if verbose:
            print(f"  {sid} done")

    results = {name: summarize(parts, test_days) for name, parts in rows.items()}
    for name in results:
        base = name.split("_fixed")[0]
        results[name]["seconds"] = round(timing.get(base, 0.0), 1)
    return {"config": meta["config"], "persist": persist_k, "results": results}


def to_markdown(out: dict) -> str:
    res = out["results"]
    types = sorted({t for r in res.values() for t in r["recall_by_type"]})
    head = ("| Detector | Faults caught | Median delay (min) | False alarms per stream-day "
            "| Point precision | Point recall | Point F1 |")
    lines = [head, "|" + " --- |" * 7]
    for name, r in res.items():
        lines.append(
            f"| {name} | {r['faults_detected']} ({r['event_recall']:.0%}) "
            f"| {r['median_delay_min']:.0f} | {r['false_alarms_per_stream_day']:.2f} "
            f"| {r['point_precision']:.2f} | {r['point_recall']:.2f} | {r['point_f1']:.2f} |")
    lines += ["", "Fault types caught (event recall):", "",
              "| Detector | " + " | ".join(types) + " |", "|" + " --- |" * (len(types) + 1)]
    for name, r in res.items():
        lines.append(f"| {name} | " + " | ".join(
            f"{r['recall_by_type'].get(t, 0):.0%}" for t in types) + " |")
    c = out["config"]
    lines += ["", f"Synthetic data, seed {c['seed']}, {c['n_streams']} streams, "
              f"{c['fit_days']} fit days, {c['calib_days']} calibration days, "
              f"{c['test_days']} test days, persistence {out['persist']} points."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="OptiStreamAI fault detection benchmark")
    p.add_argument("--data", type=Path, help="folder written by faultgen (optional)")
    p.add_argument("--seed", type=int, default=7, help="seed when generating in memory")
    p.add_argument("--streams", type=int, default=5)
    p.add_argument("--persist", type=int, default=3)
    p.add_argument("--out", type=Path, default=Path("results"))
    p.add_argument("--only", nargs="*", help="detector names to run (default: all)")
    a = p.parse_args(argv)
    ds = (faultgen.load(a.data) if a.data
          else faultgen.generate(faultgen.GenConfig(seed=a.seed, n_streams=a.streams)))
    dets = [d for d in ALL if not a.only or d.name in a.only]
    out = run(ds, persist_k=a.persist, detectors=dets)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "results.json").write_text(json.dumps(out, indent=2))
    md = to_markdown(out)
    (a.out / "results.md").write_text(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
