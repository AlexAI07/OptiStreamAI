"""Labeled synthetic fault-injection dataset generator.

Produces 5-minute KPI series (default KPI: plays) for several synthetic
streams with daily and weekly seasonality and noise, then injects data
faults into the evaluation period only. Every injected fault is recorded
with its type, start, end and magnitude, and every point carries a binary
label, so detectors can be scored exactly.

All data is synthetic. Nothing here is derived from any real service.

CLI::

    python -m optistreamai.bench.faultgen --out data/bench --seed 7

Writes ``kpis.csv``, ``faults.csv`` and ``meta.json`` into ``--out``.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

STEP_MIN = 5
PER_DAY = 24 * 60 // STEP_MIN  # 288 points per day
DELAY_BACKLOG = 12  # points (1 hour) over which delayed events arrive

FAULT_TYPES = ["drop", "leak", "duplicate", "delay", "stuck", "gap"]

FAULT_DESCRIPTIONS = {
    "drop": "Sudden partial loss of events (for example an SDK or ingestion outage). Level falls by the magnitude for the duration.",
    "leak": "Gradual loss that grows linearly from 0 to the magnitude over the duration (for example a slowly spreading client defect).",
    "duplicate": "Events counted more than once. Level rises by the magnitude for the duration.",
    "delay": "A share of events arrives late. The window loses the magnitude share and the backlog lands in the final hour of the window (labeled).",
    "stuck": "The KPI repeats its last value (for example a stalled aggregation job).",
    "gap": "No data at all for the duration (zero values).",
}

# (min, max) duration in points and (min, max) magnitude per fault type
FAULT_RANGES = {
    "drop": ((12, 72), (0.10, 0.50)),       # 1 to 6 hours, 10 to 50 percent
    "leak": ((72, 288), (0.15, 0.40)),      # 6 to 24 hours
    "duplicate": ((12, 72), (0.10, 0.50)),
    "delay": ((18, 48), (0.30, 0.80)),      # 30 min to 3 h late, plus 1 h backlog
    "stuck": ((12, 48), (0.0, 0.0)),        # 1 to 4 hours
    "gap": ((6, 24), (1.0, 1.0)),           # 30 minutes to 2 hours
}


@dataclass
class GenConfig:
    seed: int = 7
    n_streams: int = 5
    fit_days: int = 14          # clean history used to fit detectors
    calib_days: int = 7         # clean week used to calibrate thresholds
    test_days: int = 7          # days with injected faults
    faults_per_type: int = 1    # per stream, in the test period
    noise: float = 0.03         # multiplicative white noise (std)
    ar_noise: float = 0.03      # multiplicative autocorrelated noise (stationary std)
    ar_phi: float = 0.9         # AR(1) coefficient of the autocorrelated noise
    start: str = "2026-01-05 00:00"  # a Monday

    @property
    def total_days(self) -> int:
        return self.fit_days + self.calib_days + self.test_days


@dataclass
class Fault:
    fault_id: str
    stream_id: str
    type: str
    start_idx: int
    end_idx: int  # inclusive
    magnitude: float
    start_ts: str = ""
    end_ts: str = ""


@dataclass
class Dataset:
    config: GenConfig
    kpis: pd.DataFrame      # ts, stream_id, kpi, value, label, fault_id, split
    faults: pd.DataFrame
    meta: dict = field(default_factory=dict)


def _ar1(n: int, phi: float, std: float, rng: np.random.Generator) -> np.ndarray:
    e = rng.normal(0.0, std * np.sqrt(1 - phi ** 2), n)
    x = np.empty(n)
    x[0] = rng.normal(0.0, std)
    for i in range(1, n):
        x[i] = phi * x[i - 1] + e[i]
    return x


def _baseline(n: int, base: float, rng: np.random.Generator, cfg: "GenConfig") -> np.ndarray:
    """Clean KPI: daily shape, weekend lift, slow drift, white and
    autocorrelated noise (real KPIs wander for hours, not only point to point)."""
    i = np.arange(n)
    tod = (i % PER_DAY) / PER_DAY
    dow = (i // PER_DAY) % 7  # 0 = Monday
    phase = rng.uniform(-0.04, 0.04)
    daily = (0.55 + 0.35 * np.sin(2 * np.pi * (tod + phase) - np.pi / 2)
             + 0.10 * np.sin(4 * np.pi * (tod + phase)))
    daily = np.clip(daily, 0.15, None)
    weekend = np.where(dow >= 5, 1.0 + rng.uniform(0.08, 0.18), 1.0)
    drift = 1.0 + rng.uniform(-0.02, 0.04) * i / n
    clean = base * daily * weekend * drift
    wobble = _ar1(n, cfg.ar_phi, cfg.ar_noise, rng)
    return clean * (1.0 + wobble + rng.normal(0.0, cfg.noise, n))


def _apply_fault(y: np.ndarray, f: Fault) -> None:
    s, e = f.start_idx, f.end_idx
    n = e - s + 1
    if f.type == "drop":
        y[s:e + 1] *= 1.0 - f.magnitude
    elif f.type == "leak":
        y[s:e + 1] *= 1.0 - f.magnitude * np.linspace(0.0, 1.0, n)
    elif f.type == "duplicate":
        y[s:e + 1] *= 1.0 + f.magnitude
    elif f.type == "delay":
        # the last hour of the labeled window is the backlog catch-up
        loss_end = e - DELAY_BACKLOG
        lost = y[s:loss_end + 1] * f.magnitude
        y[s:loss_end + 1] -= lost
        y[loss_end + 1:e + 1] += lost.sum() / DELAY_BACKLOG
    elif f.type == "stuck":
        y[s:e + 1] = y[s - 1]
    elif f.type == "gap":
        y[s:e + 1] = 0.0


def _place_faults(stream_id: str, cfg: GenConfig, rng: np.random.Generator,
                  test_start: int, n_total: int) -> list[Fault]:
    """Non-overlapping faults in the test period, with clean buffers."""
    types = [t for t in FAULT_TYPES for _ in range(cfg.faults_per_type)]
    rng.shuffle(types)
    faults: list[Fault] = []
    taken = np.zeros(n_total, dtype=bool)
    buffer = 24  # 2 hours clean between faults
    for k, typ in enumerate(types):
        (dmin, dmax), (mmin, mmax) = FAULT_RANGES[typ]
        for _ in range(500):
            dur = int(rng.integers(dmin, dmax + 1))
            s = int(rng.integers(test_start + 12, n_total - dur - buffer))
            e = s + dur - 1
            if not taken[max(0, s - buffer):e + buffer + 1].any():
                taken[s:e + 1] = True
                mag = float(round(rng.uniform(mmin, mmax), 3))
                faults.append(Fault(f"{stream_id}-f{k}", stream_id, typ, s, e, mag))
                break
    faults.sort(key=lambda f: f.start_idx)
    return faults


def generate(cfg: GenConfig | None = None) -> Dataset:
    cfg = cfg or GenConfig()
    rng = np.random.default_rng(cfg.seed)
    n = cfg.total_days * PER_DAY
    ts = pd.date_range(cfg.start, periods=n, freq=f"{STEP_MIN}min")
    fit_end = cfg.fit_days * PER_DAY
    test_start = (cfg.fit_days + cfg.calib_days) * PER_DAY
    split = np.where(np.arange(n) < fit_end, "fit",
                     np.where(np.arange(n) < test_start, "calib", "test"))

    rows, all_faults = [], []
    for k in range(cfg.n_streams):
        sid = f"stream-{k + 1:02d}"
        base = float(rng.uniform(800, 6000))  # plays per 5 minutes at the mean
        y = _baseline(n, base, rng, cfg)
        faults = _place_faults(sid, cfg, rng, test_start, n)
        label = np.zeros(n, dtype=int)
        fid = np.array([""] * n, dtype=object)
        for f in faults:
            _apply_fault(y, f)
            label[f.start_idx:f.end_idx + 1] = 1
            fid[f.start_idx:f.end_idx + 1] = f.fault_id
            f.start_ts, f.end_ts = str(ts[f.start_idx]), str(ts[f.end_idx])
        y = np.round(np.clip(y, 0, None))
        rows.append(pd.DataFrame({
            "ts": ts, "stream_id": sid, "kpi": "plays", "value": y,
            "label": label, "fault_id": fid, "split": split,
        }))
        all_faults.extend(faults)

    kpis = pd.concat(rows, ignore_index=True)
    faults_df = pd.DataFrame([asdict(f) for f in all_faults])
    meta = {
        "generator": "optistreamai.bench.faultgen",
        "config": asdict(cfg),
        "step_minutes": STEP_MIN,
        "points_per_day": PER_DAY,
        "fault_types": FAULT_DESCRIPTIONS,
        "fault_ranges": {k: {"duration_points": v[0], "magnitude": v[1]}
                         for k, v in FAULT_RANGES.items()},
        "splits": {"fit": [0, fit_end - 1], "calib": [fit_end, test_start - 1],
                   "test": [test_start, n - 1]},
        "note": "Synthetic data. Faults are injected in the test split only.",
    }
    return Dataset(cfg, kpis, faults_df, meta)


def save(ds: Dataset, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    ds.kpis.to_csv(out / "kpis.csv", index=False)
    ds.faults.to_csv(out / "faults.csv", index=False)
    (out / "meta.json").write_text(json.dumps(ds.meta, indent=2))


def load(out: Path) -> Dataset:
    meta = json.loads((Path(out) / "meta.json").read_text())
    cfg = GenConfig(**meta["config"])
    kpis = pd.read_csv(Path(out) / "kpis.csv", parse_dates=["ts"],
                       keep_default_na=False)
    faults = pd.read_csv(Path(out) / "faults.csv")
    return Dataset(cfg, kpis, faults, meta)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--out", type=Path, default=Path("data/bench"))
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--streams", type=int, default=5)
    p.add_argument("--fit-days", type=int, default=14)
    p.add_argument("--calib-days", type=int, default=7)
    p.add_argument("--test-days", type=int, default=7)
    p.add_argument("--faults-per-type", type=int, default=1)
    p.add_argument("--noise", type=float, default=0.03)
    p.add_argument("--ar-noise", type=float, default=0.03)
    a = p.parse_args(argv)
    cfg = GenConfig(seed=a.seed, n_streams=a.streams, fit_days=a.fit_days,
                    calib_days=a.calib_days, test_days=a.test_days,
                    faults_per_type=a.faults_per_type, noise=a.noise,
                    ar_noise=a.ar_noise)
    ds = generate(cfg)
    save(ds, a.out)
    print(f"wrote {len(ds.kpis)} points, {len(ds.faults)} faults to {a.out}")


if __name__ == "__main__":
    main()
