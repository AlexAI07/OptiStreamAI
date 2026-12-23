"""Checks for the bring-your-own-CSV command."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from optistreamai.check_csv import check, load_series, main

SAMPLE = Path(__file__).parents[1] / "examples" / "sample_hourly.csv"


def daily(n=70, seed=0):
    idx = pd.date_range("2026-09-01", periods=n)
    week = np.array([1.0, 1.1, 1.1, 1.05, 0.9, 0.5, 0.45])[idx.dayofweek]
    noise = np.random.default_rng(seed).normal(0, 0.05, n)
    return pd.Series(1000 * week * np.exp(noise), index=idx)


def write(tmp_path, times, values):
    p = tmp_path / "x.csv"
    pd.DataFrame({"t": times, "v": values}).to_csv(p, index=False)
    return p


def test_sample_file_flags_only_the_known_drop(tmp_path):
    assert main([str(SAMPLE), "--time", "timestamp", "--value", "events",
                 "--out", str(tmp_path)]) == 0
    r = pd.read_csv(tmp_path / "validated.csv", parse_dates=["time"], index_col="time")
    bad = r[r.status == "anomaly"].index
    # the drop starts at 10:00 and a flag needs 3 consecutive points
    assert bad[0] == pd.Timestamp("2026-11-04 12:00")
    assert bad[-1] == pd.Timestamp("2026-11-04 17:00")
    assert (tmp_path / "chart.html").exists()


def test_daily_drop_is_flagged_and_next_day_is_not():
    s = daily()
    s.iloc[-7] *= 0.3
    r = check(s)
    assert len(r) == 14
    assert r.status.iloc[-7] == "anomaly"
    assert r.status.iloc[-6] == "ok"


def test_missing_rows_are_reported(tmp_path):
    s = daily().drop(pd.Timestamp("2026-11-05"))
    r = check(load_series(write(tmp_path, s.index, s.values), "t", "v"))
    assert r.status[pd.Timestamp("2026-11-05")] == "missing"


def test_compact_dates_and_duplicate_times(tmp_path):
    s = daily()
    p = write(tmp_path, list(s.index.strftime("%Y%m%d")) * 2, list(s.values) * 2)
    with pytest.raises(ValueError, match="--agg"):
        load_series(p, "t", "v")
    back = load_series(p, "t", "v", agg="sum")
    assert np.allclose(back, 2 * s) and back.index[0] == s.index[0]


def test_split_works_with_time_zones():
    s = daily().tz_localize("UTC")
    assert len(check(s, split="2026-11-01")) == 9


@pytest.mark.parametrize("times,values,message", [
    (pd.date_range("2026-01-01", periods=20), range(20), "history"),
    (pd.date_range("2026-01-01", periods=9, freq="7D"), range(9), "interval"),
    (["2026-01-01", "oops", "2026-01-03"], [1, 2, 3], "valid times"),
    (pd.date_range("2026-01-01", periods=3), ["1", "n/a?", "3"], "not numbers"),
    (pd.date_range("2026-01-01", periods=3), [1, -2, 3], "negative"),
])
def test_unusable_files_give_a_clear_error(tmp_path, capsys, times, values, message):
    p = write(tmp_path, times, list(values))
    assert main([str(p), "--time", "t", "--value", "v", "--out", str(tmp_path)]) == 2
    assert message in capsys.readouterr().err
