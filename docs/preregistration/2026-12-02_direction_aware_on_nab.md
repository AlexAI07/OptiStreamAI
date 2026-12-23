# Pre-registration: direction-aware scoring on injected faults in NAB series

Written and committed on 2026-12-02, before any run of this experiment.
Follows the injected-faults test
([plan](2026-12-02_injected_faults_on_nab.md),
[results](2026-12-02_injected_faults_on_nab_RESULTS.md)), where no method,
including OptiStreamAI, caught many faults at low false alarm rates.

## Idea

Most pipeline faults push a KPI down (drops, leaks, gaps, delays, and stuck
values on a rising curve), while natural events such as news spikes push it
up. A detector that needs a larger upward deviation than downward deviation
before it alarms should spend less of its false alarm budget on natural
spikes.

## Direction-aware scoring (applied identically to every method)

Each detector produces a signed score: negative when the value is below
what the detector expects, positive when above.

| Detector | Signed score |
| --- | --- |
| `static_threshold` | (value - history mean) / history std |
| `rolling_zscore` | (value - trailing mean) / trailing std |
| `seasonal_profile` | (value - expected) / expected |
| `arima_one_step` | (value - forecast) / forecast std |
| `optistreamai_trend`, `ablation_trend_no_arma` | (value - day-ahead trend) / trend |
| `isolation_forest` | anomaly score, negative if the value is below the median of the same time of day in the fit history, else positive |

Direction-aware score = -signed when signed < 0, and signed / 3 when
signed >= 0. An upward deviation must be 3 times larger than a downward one
to score the same. The factor 3 is fixed here and will not be tuned.

## Data, splits, injection and scoring

Exactly as in the injected-faults plan: the same 11 NAB series, the same
splits, the same injection code and seeds 1, 2 and 3 (so the same 198
faults), NAB windows ignored, 3-point persistence, threshold swept per
series with the labels.

## Hypotheses

H2 (main): with direction-aware scoring, `optistreamai_trend` catches more
injected faults than the best of the five direction-aware baselines at 0.5
false alarms per series-day, by at least 5 percentage points of recall.

H3: direction-aware scoring raises `optistreamai_trend` recall at 0.5 false
alarms per day by at least 5 percentage points over its symmetric result in
the earlier test (21 of 198).

A smaller difference in either direction is reported as no clear
difference. `ablation_trend_no_arma` is reported but not part of H2.

## Known cost

Duplicates push KPIs up, so direction-aware scoring is expected to catch
fewer duplicates. Recall by fault type will be reported.

## What would count against the method

If any direction-aware baseline matches or beats direction-aware
`optistreamai_trend` on the primary metric, H2 is not supported and the
write-up says so plainly.
