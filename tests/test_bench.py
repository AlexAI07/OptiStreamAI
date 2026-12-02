"""Fast checks for the research benchmark (run with: python -m pytest -q)."""
import numpy as np

from optistreamai.bench import faultgen
from optistreamai.bench.detectors import ALL, SeasonalProfile, StaticThreshold
from optistreamai.bench.metrics import evaluate, runs
from optistreamai.bench.run import calibrate, run
from optistreamai.trend import persist

SMALL = faultgen.GenConfig(seed=3, n_streams=2, fit_days=14, calib_days=7, test_days=7)


def test_generator_is_deterministic():
    a, b = faultgen.generate(SMALL), faultgen.generate(SMALL)
    assert a.kpis.equals(b.kpis)
    assert a.faults.equals(b.faults)


def test_labels_match_fault_windows_and_test_split_only():
    ds = faultgen.generate(SMALL)
    test_start = ds.meta["splits"]["test"][0]
    assert len(ds.faults) == 2 * len(faultgen.FAULT_TYPES)
    for sid, g in ds.kpis.groupby("stream_id"):
        lab = g["label"].to_numpy()
        assert lab[:test_start].sum() == 0
        expected = np.zeros_like(lab)
        for f in ds.faults[ds.faults.stream_id == sid].itertuples():
            expected[f.start_idx:f.end_idx + 1] = 1
        assert (lab == expected).all()


def test_save_and_load_roundtrip(tmp_path):
    ds = faultgen.generate(SMALL)
    faultgen.save(ds, tmp_path)
    back = faultgen.load(tmp_path)
    assert np.allclose(back.kpis["value"], ds.kpis["value"])
    assert len(back.faults) == len(ds.faults)


def test_persist_and_runs():
    b = np.array([1, 1, 0, 1, 1, 1, 1, 0], bool)
    assert persist(b, 3).tolist() == [0, 0, 0, 0, 0, 1, 1, 0]
    assert runs(b) == [(0, 1), (3, 6)]


def test_calibration_gives_no_alarm_on_calibration_data():
    s = np.random.default_rng(0).normal(size=500)
    thr = calibrate(s, 3)
    assert not persist(s > thr, 3).any()


def test_evaluate_counts():
    import pandas as pd
    faults = pd.DataFrame([{"start_idx": 110, "end_idx": 119, "type": "drop"}])
    labels = np.zeros(50, bool)
    labels[10:20] = True
    flags = np.zeros(50, bool)
    flags[12:15] = True
    flags[40:42] = True
    r = evaluate(flags, labels, faults, offset=100)
    assert r["detected"] == 1 and r["delays"] == [10] and r["false_alarms"] == 1


def test_benchmark_runs_with_fast_detectors():
    out = run(faultgen.generate(SMALL), detectors=[StaticThreshold, SeasonalProfile],
              verbose=False)
    assert set(out["results"]) == {"static_threshold", "seasonal_profile"}
    assert len({d.name for d in ALL}) == len(ALL)


def test_nab_runner_on_a_tiny_fake_series(tmp_path):
    import json as _json

    import pandas as pd

    from optistreamai.bench import nab

    ts = pd.date_range("2026-01-05", periods=48 * 6, freq="30min")
    y = 100 + 50 * np.sin(2 * np.pi * np.arange(len(ts)) / 48)
    y[48 * 5 + 10:48 * 5 + 20] *= 0.3
    (tmp_path / "data" / "x").mkdir(parents=True)
    pd.DataFrame({"timestamp": ts, "value": y}).to_csv(tmp_path / "data/x/s.csv", index=False)
    win = {"x/s.csv": [[str(ts[48 * 5 + 5]), str(ts[48 * 5 + 30])]]}
    (tmp_path / "labels").mkdir()
    (tmp_path / "labels/combined_windows.json").write_text(_json.dumps(win))
    ser = nab.load_series(tmp_path, "x/s.csv", win)
    assert ser["period"] == 48 and ser["offset"] == 0
    out = nab.run_series(ser, [SeasonalProfile, StaticThreshold])
    assert out["seasonal_profile"]["detected"] == 1


def test_injection_places_all_types_outside_nab_windows():
    import pandas as pd

    from optistreamai.bench import nab_injected

    n = 288 * 20
    ser = {"key": "fake", "y": np.full(n, 100.0), "period": 288, "offset": 0,
           "windows": [(288 * 5, 288 * 5 + 100), (288 * 12, 288 * 12 + 100)], "step_min": 5.0,
           "ts": pd.date_range("2026-01-05", periods=n, freq="5min")}
    y, faults = nab_injected.inject(ser, seed=1, series_idx=0)
    assert sorted(f["type"] for f in faults) == sorted(faultgen.FAULT_TYPES)
    for f in faults:
        assert f["start"] > 288 * 5
        for a, b in ser["windows"]:
            assert f["end"] < a or f["start"] > b
    assert not np.allclose(y, 100.0)


def test_directional_scores_downweight_upward_deviations():
    from optistreamai.bench.detectors import directional

    hist = np.full(288 * 8, 100.0) + np.random.default_rng(0).normal(0, 1, 288 * 8)
    live = np.full(10, 100.0)
    live[2], live[5] = 70.0, 130.0
    d = directional(SeasonalProfile)().fit(hist)
    sc = d.scores(live)
    assert np.isclose(sc[2], 3 * sc[5], rtol=0.1)
    assert np.allclose(SeasonalProfile().fit(hist).scores(live), np.abs(d.signed_scores(live)))
    assert len({cls.name for cls in ALL}) == len({directional(c).name for c in ALL})
