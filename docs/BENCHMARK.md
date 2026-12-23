# Research benchmark: detecting silent data faults in streaming KPIs

This guide is for researchers and students who want to evaluate the
OptiStreamAI method independently. Everything here runs offline on a laptop
and uses only synthetic data.

## The question

Streaming services turn client events (plays, ad impressions, heartbeats)
into KPIs. When events are lost, duplicated, delayed or stuck in a pipeline,
the KPIs keep flowing and look plausible. Can a day-ahead trend forecast,
trained on history, catch these faults earlier and more reliably than
standard rules, at an equal false alarm budget?

## The method under test

`optistreamai/trend.py` (`DayAheadTrend`):

1. Fit a model of log(1 + KPI) on history: Fourier terms for the daily shape,
   a weekend indicator and weekend-specific daily terms, with ARMA(1,1)
   errors (statsmodels SARIMAX).
2. At the start of each day, update the model state with everything observed
   so far (no refit) and forecast the whole day.
3. Score each point by its relative deviation from the forecast.
4. Raise an anomaly when the deviation stays above the threshold (default 10
   percent) for 3 consecutive points (15 minutes).

Because the forecast is fixed for the day, it does not absorb a fault as it
develops. This is the main difference from the earlier one-step-ahead ARIMA
mode (`arima_one_step` below), which adapts within minutes and therefore
misses gradual leaks and long level shifts.

## Quick start

```bash
pip install -r requirements.txt
python -m optistreamai.bench.faultgen --out data/bench --seed 1   # labeled dataset
python -m optistreamai.bench.run --data data/bench --out results  # benchmark
python -m pytest -q tests                                          # checks
```

`run` can also generate the data in memory: `python -m optistreamai.bench.run --seed 1`.
A full run takes about 1 to 2 minutes on a laptop. Use `--only` to run a
subset of detectors, for example `--only seasonal_profile optistreamai_trend`.

## The dataset

`optistreamai/bench/faultgen.py` writes three files:

| File | Contents |
| --- | --- |
| `kpis.csv` | `ts, stream_id, kpi, value, label, fault_id, split`. One row per stream per 5 minutes. |
| `faults.csv` | One row per injected fault: `fault_id, stream_id, type, start_idx, end_idx, magnitude, start_ts, end_ts`. |
| `meta.json` | Seed, every generator parameter, split boundaries and fault definitions. |

Defaults: 5 streams, 28 days at 5-minute resolution (40,320 points). Each
stream has a daily viewing curve, a weekend lift, slow drift, white noise
and autocorrelated noise. Splits:

| Split | Days | Use |
| --- | --- | --- |
| `fit` | 14 | Clean history for fitting detectors. |
| `calib` | 7 | Clean week for choosing thresholds. |
| `test` | 7 | One fault of each type per stream, labeled. |

Fault types (all parameters are in `FAULT_RANGES`):

| Type | What happens | Duration | Magnitude |
| --- | --- | --- | --- |
| `drop` | Level falls suddenly | 1 to 6 h | 10 to 50 percent |
| `leak` | Loss grows linearly from 0 | 6 to 24 h | 15 to 40 percent at the end |
| `duplicate` | Events counted twice | 1 to 6 h | +10 to 50 percent |
| `delay` | Events arrive late, backlog lands in the last hour | 1.5 to 4 h | 30 to 80 percent late |
| `stuck` | KPI repeats its last value | 1 to 4 h | n/a |
| `gap` | No data | 0.5 to 2 h | 100 percent |

Change the scenario with flags such as `--streams`, `--test-days`,
`--faults-per-type`, `--noise` and `--ar-noise`. Every output is fully
determined by the seed and flags.

## Protocol

Applied identically to every detector (`optistreamai/bench/run.py`):

1. Fit on `fit`.
2. Score `calib` and `test` causally (no look-ahead).
3. Calibrate: choose the lowest threshold that raises no alarm on the clean
   `calib` week, with the same 3-point persistence rule. Every method gets
   the same false alarm budget.
4. Apply to `test` and score against the labels.

The OptiStreamAI detector is also reported with its fixed operating rule (10
percent, no calibration) as `optistreamai_trend_fixed_10pct`.

## Baselines

| Name | Method |
| --- | --- |
| `static_threshold` | Mean plus or minus k standard deviations of history (fixed min/max rule) |
| `rolling_zscore` | Z-score against the trailing 1-hour mean and standard deviation |
| `seasonal_profile` | Relative deviation from the median of the same time of day over the previous 7 days |
| `arima_one_step` | ARIMA(2,1,2) one-step-ahead forecast error (the earlier OptiStreamAI mode) |
| `isolation_forest` | scikit-learn IsolationForest on value, time of day, weekday and first difference |
| `ablation_trend_no_arma` | The OptiStreamAI trend with the ARMA error terms removed |

## Metrics

- **Faults caught (event recall):** share of faults with at least one alarm
  inside the fault window.
- **Median delay:** minutes from fault start to first alarm.
- **False alarms per stream-day:** alarm episodes that do not overlap any
  fault window (plus a 1-hour recovery grace period).
- **Point precision, recall, F1:** per 5-minute point.
- Recall per fault type.

## Reference results (synthetic, seeds 1 to 3, 90 faults)

| Detector | Faults caught | False alarms per stream-day | Point F1 |
| --- | --- | --- | --- |
| `static_threshold` | 26/90 (29%) | 0.10 | 0.15 |
| `rolling_zscore` | 3/90 (3%) | 0.12 | 0.00 |
| `seasonal_profile` | 75/90 (83%) | 0.16 | 0.59 |
| `arima_one_step` | 31/90 (34%) | 0.15 | 0.06 |
| `isolation_forest` | 6/90 (7%) | 0.21 | 0.01 |
| `optistreamai_trend` | 82/90 (91%) | 0.53 | 0.54 |
| `optistreamai_trend_fixed_10pct` | 87/90 (97%) | 1.31 | 0.58 |
| `ablation_trend_no_arma` | 87/90 (97%) | 0.10 | 0.79 |

Reproduce with `python -m optistreamai.bench.run --seed N` for N = 1, 2, 3.
Small differences can appear across library versions.

What these numbers say, and do not say:

- A day-ahead seasonal trend catches far more faults than fixed thresholds,
  rolling statistics, one-step ARIMA or IsolationForest on this data.
- A simple seasonal profile (same time of day, last 7 days) is a strong
  baseline. Any claim of advantage should be measured against it.
- On this data, the ARMA error terms raise false alarms after a fault,
  because the day-ahead forecast starts from a disturbed state. The seasonal
  regression alone (`ablation_trend_no_arma`) does best. Whether this holds
  on real data is an open question.
- The data generator was written by the same author as the method. Results
  on synthetic data are a sanity check, not evidence of real-world
  performance. See the NAB results below for real data.

## Real data: Numenta Anomaly Benchmark (NAB)

`optistreamai/bench/nab.py` runs the same detectors on public, labeled,
real-world series from [NAB](https://github.com/numenta/NAB) (MIT
license). The series were chosen before any results were seen, as the ones
most like streaming audience KPIs (event counts or demand with a daily
cycle): NYC taxi passengers (30-minute counts, 5 windows) and tweet volume
for 10 companies (5-minute counts, 33 windows). 38 labeled windows in total.

```bash
git clone --depth 1 https://github.com/numenta/NAB.git
python -m optistreamai.bench.nab --nab-root NAB --out results/nab
```

Protocol: data before the first labeled window is treated as clean. Its
last day calibrates the threshold (no alarm allowed, 3-point persistence)
and the rest is fit history. A window counts as detected if any alarm falls
inside it. Alarm episodes outside all windows are false alarms. This is a
simpler score than the official NAB scoreboard.

Reference results (about 4 minutes on a laptop):

| Detector | Windows detected | False alarms per series-day |
| --- | --- | --- |
| `static_threshold` | 35/38 (92%) | 1.97 |
| `rolling_zscore` | 29/38 (76%) | 0.73 |
| `seasonal_profile` | 30/38 (79%) | 0.98 |
| `arima_one_step` | 33/38 (87%) | 2.67 |
| `isolation_forest` | 33/38 (87%) | 2.04 |
| `optistreamai_trend` | 35/38 (92%) | 1.81 |
| `ablation_trend_no_arma` | 35/38 (92%) | 1.70 |

At an equal false alarm rate (threshold swept per series using the labels,
an upper bound used only to compare methods):

| Detector | at 0.25 per day | at 0.5 per day | at 1.0 per day |
| --- | --- | --- | --- |
| `static_threshold` | 30/38 | 33/38 | 36/38 |
| `rolling_zscore` | 23/38 | 27/38 | 36/38 |
| `seasonal_profile` | 25/38 | 32/38 | 34/38 |
| `arima_one_step` | 27/38 | 35/38 | 36/38 |
| `isolation_forest` | 33/38 | 36/38 | 38/38 |
| `optistreamai_trend` | 25/38 | 32/38 | 37/38 |
| `ablation_trend_no_arma` | 28/38 | 33/38 | 37/38 |

What this shows:

- On these real series the trend detector is not better than standard
  methods. At equal false alarm rates, IsolationForest and a static threshold
  catch the most windows.
- Most NAB anomalies in these series are large spikes (news events, a
  marathon, a snowstorm). Almost any method catches a large spike. The
  trend method is built for silent, sustained shifts (partial drops, slow
  leaks, duplicates), which NAB rarely contains. NAB therefore tests a
  different problem from the one OptiStreamAI targets.
- One calibration day is short for real data, so every method raises more
  false alarms on NAB than on the synthetic data.
- The trend detector raises its first alarm somewhat earlier in the window
  (median position 0.19 versus 0.26 to 0.30 for the others), a small effect
  on 38 windows.
- A fair test of the method's purpose needs real KPI data with labeled
  pipeline faults, or real series with faults injected as in `faultgen`.

## Real data with injected faults (pre-registered)

`optistreamai/bench/nab_injected.py` injects the six `faultgen` fault types
into the same 11 NAB series and scores detection at equal false alarm
rates. The plan was committed before the run:
[plan](preregistration/2026-12-02_injected_faults_on_nab.md),
[results](preregistration/2026-12-02_injected_faults_on_nab_RESULTS.md).

```bash
python -m optistreamai.bench.nab_injected --nab-root NAB --seeds 1 2 3
```

Result: the hypothesis that the trend detector beats the baselines was not
supported. At 0.5 false alarms per day it caught 11 percent of 198 faults,
against 17 percent for a rolling z-score. All methods caught few faults
because the tweet series have many natural spikes.

A follow-up pre-registered test made every method direction-aware (an
upward deviation must be 3 times larger than a downward one to score the
same), with `--directional`:
[plan](preregistration/2026-12-02_direction_aware_on_nab.md),
[results](preregistration/2026-12-02_direction_aware_on_nab_RESULTS.md).
It raised the trend detector from 21 to 37 of 198 faults, and most
baselines by a similar amount. The best baseline (rolling z-score, 42)
still caught more, so the trend detector showed no advantage.

## Suggested student projects

1. Run `nab_injected` on steadier audience-style KPIs, where a seasonal
   trend should matter more than on spiky tweet volume.
2. Add stronger baselines (Prophet, STL with robust residuals, matrix
   profile, a small neural forecaster) as `Detector` subclasses.
3. Study the ARMA effect: refit schedules, robust state updates that skip
   flagged points, or a longer recovery grace period.
4. Multi-KPI detection: inject faults that affect only some KPIs (for example
   ad completions but not plays) and test cross-KPI consistency checks.
5. Sensitivity: how small a drop or leak can each method detect at a fixed
   false alarm budget?

## Adding a detector

```python
from optistreamai.bench.detectors import Detector, ALL

class MyDetector(Detector):
    name = "my_detector"
    def scores(self, live):          # self.history holds the fit split
        ...                          # return one score per live point, higher = worse

ALL.append(MyDetector)
```
