# Results: direction-aware scoring on injected faults in NAB series

Plan: [2026-12-02_direction_aware_on_nab.md](2026-12-02_direction_aware_on_nab.md),
committed before any run (commit 394ce55). Run on 2026-12-02 with
`python -m optistreamai.bench.nab_injected --directional --nab-root NAB --seeds N`
for N = 1, 2, 3. The 198 injected faults are identical to the earlier test
(checked). No deviations from the plan. One bug was fixed before any
results were produced: the IsolationForest sign helper called the wrapped
score and recursed. The fix is in the same commit as these results.

## Outcome

- **H2 (main) is not supported.** At 0.5 false alarms per series-day,
  direction-aware `optistreamai_trend` caught 37 of 198 faults (19%). The
  best direction-aware baseline, `rolling_zscore`, caught 42 (21%), and
  IsolationForest caught 39 (20%). The trend detector does not beat the
  baselines.
- **H3 is supported.** Direction-aware scoring raised `optistreamai_trend`
  from 21 to 37 of 198 (11% to 19%, +8 percentage points). It helped
  most methods by a similar amount, so it is a general improvement, not an
  advantage specific to OptiStreamAI.

## Results (pooled over 3 seeds, 198 faults)

Primary metric: faults caught at 0.5 false alarms per series-day (threshold swept per series with the labels, same for every method).

| Detector | at 0.25 per day | at 0.5 per day (primary) | at 1.0 per day | Calibrated: caught | Calibrated: false alarms per day |
| --- | --- | --- | --- | --- | --- |
| static_threshold_dir | 27/198 (14%) | 36/198 (18%) | 62/198 (31%) | 55/198 (28%) | 1.08 |
| rolling_zscore_dir | 31/198 (16%) | 42/198 (21%) | 59/198 (30%) | 58/198 (29%) | 1.27 |
| seasonal_profile_dir | 21/198 (11%) | 36/198 (18%) | 73/198 (37%) | 51/198 (26%) | 0.90 |
| arima_one_step_dir | 13/198 (7%) | 23/198 (12%) | 40/198 (20%) | 65/198 (33%) | 2.64 |
| isolation_forest_dir | 26/198 (13%) | 39/198 (20%) | 56/198 (28%) | 59/198 (30%) | 1.46 |
| optistreamai_trend_dir | 22/198 (11%) | 37/198 (19%) | 57/198 (29%) | 53/198 (27%) | 1.57 |
| ablation_trend_no_arma_dir | 25/198 (13%) | 37/198 (19%) | 62/198 (31%) | 61/198 (31%) | 1.54 |

Recall by fault type at 0.5 false alarms per day:

| Detector | delay | drop | duplicate | gap | leak | stuck |
| --- | --- | --- | --- | --- | --- | --- |
| static_threshold_dir | 18% | 15% | 12% | 30% | 27% | 6% |
| rolling_zscore_dir | 18% | 12% | 3% | 48% | 42% | 3% |
| seasonal_profile_dir | 27% | 9% | 12% | 30% | 24% | 6% |
| arima_one_step_dir | 9% | 15% | 12% | 12% | 18% | 3% |
| isolation_forest_dir | 27% | 12% | 0% | 33% | 30% | 15% |
| optistreamai_trend_dir | 12% | 21% | 12% | 30% | 21% | 15% |
| ablation_trend_no_arma_dir | 12% | 21% | 9% | 30% | 24% | 15% |

Seeds 1, 2, 3. 11 NAB series, one fault of each type per series per seed. NAB-labeled windows ignored. Persistence 3 points.

Change from symmetric scoring at 0.5 false alarms per day (earlier test):

| Detector | Symmetric | Direction-aware |
| --- | --- | --- |
| static_threshold | 25 | 36 |
| rolling_zscore | 33 | 42 |
| seasonal_profile | 25 | 36 |
| arima_one_step | 21 | 23 |
| isolation_forest | 21 | 39 |
| optistreamai_trend | 21 | 37 |
| ablation_trend_no_arma | 28 | 37 |

## Interpretation

- Treating drops and spikes differently is worth doing for every method on
  real data. It roughly doubled gap and leak detection for several methods.
- It does not give OptiStreamAI an edge. On these series a simple rolling
  z-score does as well or better.
- The trend detector is best on full drops and stuck values (21 and 15
  percent), but these differences rest on 33 faults per type and are not
  conclusive.
- Overall recall stays low (about one fault in five at 0.5 false alarms
  per day). Tweet volume is spiky social activity. A steadier audience KPI
  could behave very differently, which only real streaming data can show.
