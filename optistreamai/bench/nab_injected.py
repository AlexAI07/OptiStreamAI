"""Inject OptiStreamAI fault types into real NAB series and compare detectors.

Pre-registered in docs/preregistration/2026-12-02_injected_faults_on_nab.md.

Real NAB series give realistic noise, seasonality and surprises. Known
faults (drops, leaks, duplicates, delays, stuck values, gaps) are injected
into their test period, away from the NAB-labeled windows, so detection can
be scored exactly. NAB-labeled windows are ignored when scoring.

Usage::

    python -m optistreamai.bench.nab_injected --nab-root NAB --seeds 1 2 3 --out results/nab_injected
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from ..trend import persist
from . import faultgen
from .detectors import ALL, directional
from .metrics import runs
from .nab import SERIES, load_series
from .run import calibrate

BUDGETS = (0.25, 0.5, 1.0)


def inject(ser: dict, seed: int, series_idx: int) -> tuple[np.ndarray, list[dict]]:
    """Return a copy of the series with one fault of each type in the test period."""
    rng = np.random.default_rng(seed * 1000 + series_idx)
    y = ser["y"].copy()
    n = len(y)
    step = ser["step_min"]
    to_pts = lambda minutes: max(1, int(round(minutes / step)))  # noqa: E731
    buffer, backlog = to_pts(120), to_pts(60)
    w0 = ser["windows"][0][0]
    taken = np.zeros(n, bool)
    for a, b in ser["windows"]:
        taken[max(0, a - buffer):b + buffer + 1] = True
    types = list(faultgen.FAULT_TYPES)
    rng.shuffle(types)
    faults = []
    for typ in types:
        (dmin, dmax), (mmin, mmax) = faultgen.FAULT_RANGES[typ]
        for _ in range(2000):
            dur = to_pts(int(rng.integers(dmin, dmax + 1)) * faultgen.STEP_MIN)
            if typ == "delay":
                dur = max(dur, backlog + 1)
            s = int(rng.integers(w0 + 1, n - dur - buffer))
            e = s + dur - 1
            if not taken[max(0, s - buffer):e + buffer + 1].any():
                taken[s:e + 1] = True
                mag = float(round(rng.uniform(mmin, mmax), 3))
                faults.append({"type": typ, "start": s, "end": e, "magnitude": mag})
                break
        else:
            raise RuntimeError(f"no room for {typ} in {ser['key']}")
    for f in faults:
        s, e, m = f["start"], f["end"], f["magnitude"]
        if f["type"] == "drop":
            y[s:e + 1] *= 1 - m
        elif f["type"] == "leak":
            y[s:e + 1] *= 1 - m * np.linspace(0, 1, e - s + 1)
        elif f["type"] == "duplicate":
            y[s:e + 1] *= 1 + m
        elif f["type"] == "delay":
            le = e - backlog
            lost = y[s:le + 1] * m
            y[s:le + 1] -= lost
            y[le + 1:e + 1] += lost.sum() / backlog
        elif f["type"] == "stuck":
            y[s:e + 1] = y[s - 1]
        elif f["type"] == "gap":
            y[s:e + 1] = 0.0
    return y, faults


def _score(flags, faults, ignore, w0, grace):
    near = ignore.copy()
    hits = []
    for f in faults:
        a, b = f["start"] - w0, f["end"] - w0
        near[a:min(len(near), b + grace + 1)] = True
        hits.append(bool(flags[a:b + 1].any()))
    fa = sum(1 for a, b in runs(flags) if not near[a:b + 1].any())
    return hits, fa


def run_one(ser: dict, y: np.ndarray, faults: list[dict], detectors, k: int = 3) -> dict:
    period, w0 = ser["period"], ser["windows"][0][0]
    calib_start = w0 - period
    n_test = len(y) - w0
    days = n_test / period
    ignore = np.zeros(n_test, bool)
    for a, b in ser["windows"]:
        ignore[a - w0:b - w0 + 1] = True
    grace = max(1, int(round(60 / ser["step_min"])))
    out = {}
    for cls in detectors:
        det = cls().configure(period, ser["offset"])
        det.fit(y[:calib_start])
        sc = np.nan_to_num(np.asarray(det.scores(y[calib_start:]), float), nan=0.0)
        test_sc = sc[period:]
        thr = calibrate(sc[:period], k)
        hits, fa = _score(persist(test_sc > thr, k), faults, ignore, w0, grace)
        res = {"calibrated": {"hits": hits, "false_alarms": fa}, "budget": {}}
        cands = np.unique(np.quantile(test_sc, np.linspace(0.5, 1.0, 400)))
        for budget in BUDGETS:
            best = [False] * len(faults)
            for t in cands:  # ascending, the first within budget catches the most
                h, f = _score(persist(test_sc > t, k), faults, ignore, w0, grace)
                if f / days <= budget:
                    best = h
                    break
            res["budget"][str(budget)] = best
        res["days"] = days
        out[det.name] = res
    return out


def aggregate(records: list[dict]) -> dict:
    agg: dict[str, dict] = {}
    for rec in records:
        types = [f["type"] for f in rec["faults"]]
        for name, r in rec["results"].items():
            a = agg.setdefault(name, {"faults": 0, "days": 0.0, "cal_hits": 0, "cal_fa": 0,
                                      "budget": {str(b): 0 for b in BUDGETS}, "by_type": {}})
            a["faults"] += len(types)
            a["days"] += r["days"]
            a["cal_hits"] += sum(r["calibrated"]["hits"])
            a["cal_fa"] += r["calibrated"]["false_alarms"]
            for b in a["budget"]:
                a["budget"][b] += sum(r["budget"][b])
            for t, h in zip(types, r["budget"]["0.5"]):
                bt = a["by_type"].setdefault(t, [0, 0])
                bt[0] += h
                bt[1] += 1
    return agg


def to_markdown(agg: dict, seeds) -> str:
    L = ["Primary metric: faults caught at 0.5 false alarms per series-day "
         "(threshold swept per series with the labels, same for every method).", "",
         "| Detector | at 0.25 per day | at 0.5 per day (primary) | at 1.0 per day "
         "| Calibrated: caught | Calibrated: false alarms per day |",
         "|" + " --- |" * 6]
    for name, a in agg.items():
        n = a["faults"]
        cells = [f"{a['budget'][str(b)]}/{n} ({a['budget'][str(b)] / n:.0%})" for b in BUDGETS]
        L.append(f"| {name} | " + " | ".join(cells) +
                 f" | {a['cal_hits']}/{n} ({a['cal_hits'] / n:.0%}) | {a['cal_fa'] / a['days']:.2f} |")
    types = sorted({t for a in agg.values() for t in a["by_type"]})
    L += ["", "Recall by fault type at 0.5 false alarms per day:", "",
          "| Detector | " + " | ".join(types) + " |", "|" + " --- |" * (len(types) + 1)]
    for name, a in agg.items():
        L.append(f"| {name} | " + " | ".join(
            f"{a['by_type'][t][0] / a['by_type'][t][1]:.0%}" for t in types) + " |")
    L += ["", f"Seeds {', '.join(map(str, seeds))}. 11 NAB series, one fault of each type "
          "per series per seed. NAB-labeled windows ignored. Persistence 3 points."]
    return "\n".join(L)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--nab-root", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    p.add_argument("--out", type=Path, default=Path("results/nab_injected"))
    p.add_argument("--only", nargs="*")
    p.add_argument("--directional", action="store_true",
                   help="use direction-aware scoring for every detector")
    a = p.parse_args(argv)
    windows = json.loads((a.nab_root / "labels" / "combined_windows.json").read_text())
    dets = [d for d in ALL if not a.only or d.name in a.only]
    if a.directional:
        dets = [directional(d) for d in dets]
    records = []
    for seed in a.seeds:
        for i, key in enumerate(SERIES):
            ser = load_series(a.nab_root, key, windows)
            y, faults = inject(ser, seed, i)
            records.append({"seed": seed, "series": key, "faults": faults,
                            "results": run_one(ser, y, faults, dets)})
            print(f"  seed {seed} {key} done", flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "records.json").write_text(json.dumps(records, indent=1, default=float))
    agg = aggregate(records)
    md = to_markdown(agg, a.seeds)
    (a.out / "results.md").write_text(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
