# Results: OptiStreamAI fault types injected into real NAB series

Plan: [2026-12-02_injected_faults_on_nab.md](2026-12-02_injected_faults_on_nab.md),
committed before any run (commit e2dc482). Run on 2026-12-02 with
`python -m optistreamai.bench.nab_injected --nab-root NAB --seeds N` for
N = 1, 2, 3. No deviations from the plan.

## Outcome

**H1 is not supported.** At the primary operating point (0.5 false alarms
per series-day) `optistreamai_trend` caught 21 of 198 injected faults (11%).
The best baseline, `rolling_zscore`, caught 33 (17%). The trend detector did
not beat the baselines at any of the three false alarm levels.

## Results (pooled over 3 seeds, 198 faults)

Primary metric: faults caught at 0.5 false alarms per series-day (threshold swept per series with the labels, same for every method).

| Detector | at 0.25 per day | at 0.5 per day (primary) | at 1.0 per day | Calibrated: caught | Calibrated: false alarms per day |
| --- | --- | --- | --- | --- | --- |
| static_threshold | 16/198 (8%) | 25/198 (13%) | 42/198 (21%) | 40/198 (20%) | 1.89 |
| rolling_zscore | 15/198 (8%) | 33/198 (17%) | 58/198 (29%) | 31/198 (16%) | 0.71 |
| seasonal_profile | 10/198 (5%) | 25/198 (13%) | 51/198 (26%) | 47/198 (24%) | 0.98 |
| arima_one_step | 13/198 (7%) | 21/198 (11%) | 36/198 (18%) | 67/198 (34%) | 2.56 |
| isolation_forest | 10/198 (5%) | 21/198 (11%) | 43/198 (22%) | 43/198 (22%) | 1.97 |
| optistreamai_trend | 10/198 (5%) | 21/198 (11%) | 44/198 (22%) | 51/198 (26%) | 1.76 |
| ablation_trend_no_arma | 16/198 (8%) | 28/198 (14%) | 45/198 (23%) | 47/198 (24%) | 1.64 |

Recall by fault type at 0.5 false alarms per day:

| Detector | delay | drop | duplicate | gap | leak | stuck |
| --- | --- | --- | --- | --- | --- | --- |
| static_threshold | 9% | 9% | 21% | 12% | 21% | 3% |
| rolling_zscore | 33% | 15% | 3% | 12% | 33% | 3% |
| seasonal_profile | 21% | 3% | 15% | 12% | 18% | 6% |
| arima_one_step | 9% | 6% | 18% | 9% | 18% | 3% |
| isolation_forest | 12% | 6% | 18% | 6% | 15% | 6% |
| optistreamai_trend | 6% | 9% | 18% | 3% | 21% | 6% |
| ablation_trend_no_arma | 6% | 12% | 21% | 12% | 24% | 9% |

Seeds 1, 2, 3. 11 NAB series, one fault of each type per series per seed. NAB-labeled windows ignored. Persistence 3 points.

By data source, faults caught at 0.5 false alarms per day:

| Source | Faults | static | rolling z | seasonal | ARIMA 1-step | IsolationForest | optistreamai_trend | no-ARMA ablation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| NYC taxi | 18 | 7 | 3 | 2 | 3 | 7 | 4 | 8 |
| Twitter volume (10 series) | 180 | 18 | 30 | 23 | 18 | 14 | 17 | 20 |

## Interpretation

- Every method catches few faults at low false alarm levels on these
  series. Even full data gaps are caught only 3 to 12 percent of the time.
  The tweet series contain many large natural spikes outside the NAB
  windows. Keeping false alarms at 0.5 per day forces every threshold above
  those spikes, and a drop to zero or a 20 percent leak then sits below the
  threshold.
- All detectors here score deviations in both directions. Most pipeline
  faults push a KPI down (drops, leaks, gaps, delays), while natural events
  push it up. A detector that treats downward and upward deviations
  differently may do much better, but that was not part of this plan. It
  needs its own pre-registration before it is tested.
- Twitter volume is spiky social activity, not a steady audience KPI. On the
  one series that behaves like a demand KPI (NYC taxi), the seasonal trend
  without ARMA terms caught the most (8 of 18), but 18 faults is far too few
  to draw a conclusion.
- Together with the earlier synthetic and NAB runs, the honest summary is:
  the trend method does well on clean seasonal data, but the current
  version shows no advantage on noisy real series. Evidence on real
  streaming KPIs with real faults is still missing.
