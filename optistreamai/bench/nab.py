"""Run the benchmark on real series from the Numenta Anomaly Benchmark (NAB).

NAB (https://github.com/numenta/NAB, MIT license) is a public benchmark of
real-world time series with labeled anomaly windows. This module uses the
series that look most like streaming audience KPIs: event counts or demand
with a daily cycle. The selection was fixed before any results were seen:

- ``realKnownCause/nyc_taxi.csv``: NYC taxi passengers, 30-minute counts,
  about 7 months, 5 labeled windows (marathon, holidays, a snowstorm).
- ``realTweets/Twitter_volume_*.csv``: tweet volume about 10 companies,
  5-minute counts, about 8 weeks each, 33 labeled windows in total.

Protocol per series, the same for every detector:

1. Everything before the first labeled window is treated as clean history.
   Its last day is the calibration day and the rest is fit history.
2. Detectors are fitted, then score the calibration day and the rest of the
   series causally.
3. Threshold: the lowest value with no alarm on the calibration day after the
   persistence rule (3 consecutive points), as in the synthetic benchmark.
4. A labeled window counts as detected if any alarm falls inside it. An alarm
   episode that touches no window is a false alarm.

This is not the official NAB scoring (which rewards early detection with a
sigmoid and uses application profiles). It is a simpler window recall and
false alarm count that matches the synthetic benchmark.

Usage::

    git clone --depth 1 https://github.com/numenta/NAB.git
    python -m optistreamai.bench.nab --nab-root NAB --out results/nab
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..trend import persist
from .detectors import ALL
from .metrics import runs
from .run import calibrate

SERIES = ["realKnownCause/nyc_taxi.csv"] + [
    f"realTweets/Twitter_volume_{t}.csv"
    for t in ["AAPL", "AMZN", "CRM", "CVS", "FB", "GOOG", "IBM", "KO", "PFE", "UPS"]
]


def load_series(root: Path, key: str, windows: dict) -> dict:
    df = pd.read_csv(root / "data" / key, parse_dates=["timestamp"])
    step = df["timestamp"].diff().mode()[0]
    grid = pd.date_range(df["timestamp"].iloc[0], df["timestamp"].iloc[-1], freq=step)
    s = df.set_index("timestamp")["value"].reindex(grid)
    filled = int(s.isna().sum())
    s = s.interpolate(limit_direction="both")
    ts = s.index
    period = int(pd.Timedelta("1D") / step)
    first = ts[0]
    offset = int(round((first.weekday() * 86400 + first.hour * 3600 + first.minute * 60
                        + first.second) / step.total_seconds()))
    wins = []
    for a, b in windows[key]:
        a_i = int(ts.searchsorted(pd.Timestamp(a)))
        b_i = int(ts.searchsorted(pd.Timestamp(b), side="right")) - 1
        wins.append((a_i, min(b_i, len(ts) - 1)))
    return {"key": key, "y": s.to_numpy(float), "ts": ts, "period": period,
            "offset": offset, "windows": wins, "filled": filled,
            "step_min": step.total_seconds() / 60}


def run_series(ser: dict, detectors, persist_k: int = 3) -> dict:
    y, period = ser["y"], ser["period"]
    w0 = ser["windows"][0][0]
    calib_start = w0 - period
    if calib_start < 2 * period:
        return {"skipped": f"only {w0 / period:.1f} days before the first window"}
    test = slice(w0, len(y))
    n_test = len(y) - w0
    in_win = np.zeros(n_test, bool)
    for a, b in ser["windows"]:
        in_win[a - w0:b - w0 + 1] = True
    out = {}
    for cls in detectors:
        det = cls().configure(period, ser["offset"])
        t0 = time.time()
        det.fit(y[:calib_start])
        sc = det.scores(y[calib_start:])
        thr = calibrate(sc[:period], persist_k)
        flags = persist(sc[period:] > thr, persist_k)
        hits, early = 0, []
        for a, b in ser["windows"]:
            f = np.flatnonzero(flags[a - w0:b - w0 + 1])
            if len(f):
                hits += 1
                early.append(f[0] / max(1, b - a))
        fa = sum(1 for a, b in runs(flags) if not in_win[a:b + 1].any())
        out[det.name] = {"windows": len(ser["windows"]), "detected": hits,
                         "false_alarms": fa, "test_days": n_test / period,
                         "earliness": early, "seconds": time.time() - t0,
                         "at_budget": _recall_at_budgets(sc[period:], ser, w0, in_win,
                                                         n_test / period, persist_k)}
    return out


BUDGETS = (0.25, 0.5, 1.0)  # false alarms per day


def _count(flags, ser, w0, in_win):
    hits = sum(1 for a, b in ser["windows"] if flags[a - w0:b - w0 + 1].any())
    fa = sum(1 for a, b in runs(flags) if not in_win[a:b + 1].any())
    return hits, fa


def _recall_at_budgets(sc, ser, w0, in_win, days, k):
    """Windows detected at the lowest threshold whose false alarm rate stays
    within each budget. The threshold is chosen with the labels, so this is
    an upper bound for each method (an oracle sweep), used only to compare
    methods at equal false alarm rates."""
    sc = np.nan_to_num(np.asarray(sc, float), nan=0.0)
    cands = np.unique(np.quantile(sc, np.linspace(0.5, 1.0, 400)))
    out = {}
    for budget in BUDGETS:
        best = 0
        for thr in cands:  # ascending: the first that fits the budget detects the most
            hits, fa = _count(persist(sc > thr, k), ser, w0, in_win)
            if fa / days <= budget:
                best = hits
                break
        out[str(budget)] = best
    return out


def summarize(per_series: dict) -> dict:
    res: dict[str, dict] = {}
    for key, r in per_series.items():
        if "skipped" in r:
            continue
        for name, m in r.items():
            a = res.setdefault(name, {"windows": 0, "detected": 0, "false_alarms": 0,
                                      "test_days": 0.0, "earliness": []})
            for k in ("windows", "detected", "false_alarms", "test_days"):
                a[k] += m[k]
            a["earliness"] += m["earliness"]
            for b, h in m["at_budget"].items():
                a.setdefault("at_budget", {}).setdefault(b, 0)
                a["at_budget"][b] += h
    for a in res.values():
        a["window_recall"] = a["detected"] / a["windows"] if a["windows"] else 0.0
        a["false_alarms_per_day"] = a["false_alarms"] / a["test_days"] if a["test_days"] else 0.0
        a["median_earliness"] = float(np.median(a["earliness"])) if a["earliness"] else float("nan")
        del a["earliness"]
    return res


def to_markdown(summary: dict, per_series: dict) -> str:
    lines = ["| Detector | Windows detected | False alarms per series-day | Median position of first alarm in window |",
             "| --- | --- | --- | --- |"]
    for name, a in summary.items():
        lines.append(f"| {name} | {a['detected']}/{a['windows']} ({a['window_recall']:.0%}) "
                     f"| {a['false_alarms_per_day']:.2f} | {a['median_earliness']:.2f} |")
    lines += ["", "Windows detected at an equal false alarm rate (threshold swept per series "
              "with the labels, an upper bound used only for comparison):", "",
              "| Detector | " + " | ".join(f"at {b} false alarms per day" for b in BUDGETS) + " |",
              "|" + " --- |" * (len(BUDGETS) + 1)]
    for name, a in summary.items():
        lines.append(f"| {name} | " + " | ".join(
            f"{a['at_budget'][str(b)]}/{a['windows']}" for b in BUDGETS) + " |")
    names = list(summary)
    lines += ["", "Windows detected per series:", "",
              "| Series | " + " | ".join(names) + " |", "|" + " --- |" * (len(names) + 1)]
    for key, r in per_series.items():
        if "skipped" in r:
            lines.append(f"| {key} | skipped: {r['skipped']} |")
            continue
        lines.append(f"| {key} | " + " | ".join(
            f"{r[n]['detected']}/{r[n]['windows']}, FA {r[n]['false_alarms']}" for n in names) + " |")
    lines += ["", "Position 0 means the first alarm came at the start of the labeled window, "
              "1 at its end. NAB centers windows on the labeled anomaly, so values below 0.5 "
              "mean the alarm came before the labeled point."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="OptiStreamAI benchmark on NAB series")
    p.add_argument("--nab-root", type=Path, required=True, help="path to a NAB clone")
    p.add_argument("--out", type=Path, default=Path("results/nab"))
    p.add_argument("--persist", type=int, default=3)
    p.add_argument("--series", nargs="*", default=SERIES)
    p.add_argument("--only", nargs="*", help="detector names to run (default: all)")
    a = p.parse_args(argv)
    windows = json.loads((a.nab_root / "labels" / "combined_windows.json").read_text())
    dets = [d for d in ALL if not a.only or d.name in a.only]
    per = {}
    for key in a.series:
        ser = load_series(a.nab_root, key, windows)
        per[key] = run_series(ser, dets, a.persist)
        print(f"  {key} done", flush=True)
    summary = summarize(per)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "results.json").write_text(json.dumps({"summary": summary, "per_series": per},
                                                   indent=2, default=float))
    md = to_markdown(summary, per)
    (a.out / "results.md").write_text(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
