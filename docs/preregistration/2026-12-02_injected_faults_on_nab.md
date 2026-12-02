# Pre-registration: OptiStreamAI fault types injected into real NAB series

Written and committed on 2026-12-02, before any run of this experiment.
The commit time on GitHub is the record. Results will be reported whatever
they show, in a separate commit, with any change to this plan listed and
explained.

## Question

When the faults OptiStreamAI is designed for (partial drops, slow leaks,
duplicates, delays, stuck values, gaps) occur in real KPI-like series, does
the day-ahead trend detector catch more of them than standard methods at
the same false alarm rate?

## Hypothesis

H1: `optistreamai_trend` catches more injected faults than the best of the
five standard baselines (`static_threshold`, `rolling_zscore`,
`seasonal_profile`, `arima_one_step`, `isolation_forest`) at 0.5 false
alarms per series-day, pooled over all series and seeds.

H1 is supported only if the difference is at least 5 percentage points of
fault recall. A smaller difference in either direction is reported as no
clear difference. `ablation_trend_no_arma` is reported alongside but is not
part of H1, since the published method includes the ARMA terms.

## Data

The same 11 NAB series as the earlier NAB run (unchanged list in
`optistreamai/bench/nab.py`): `realKnownCause/nyc_taxi.csv` and the 10
`realTweets/Twitter_volume_*.csv` series. NAB commit as cloned on 2026-12-02.

## Splits

Unchanged from the NAB run. Everything before the first NAB-labeled window
is history. Its last day is calibration and the rest is fit history. The
rest of the series is the test period.

## Fault injection

- In the test period of each series, inject one fault of each of the six
  `faultgen` types per seed, using the same magnitude ranges and the same
  durations in hours as `FAULT_RANGES` (converted to points for each
  series's sampling step, at least 1 point). The delay backlog lasts 1 hour.
- Faults do not overlap each other or any NAB-labeled window, with at least
  2 hours of clean data around each.
- Seeds 1, 2 and 3. That is 11 series x 6 types x 3 seeds = 198 faults.
- Injection is applied to the real values exactly as in `faultgen`
  (multiplicative drop, linear leak, multiplicative duplicate, delay with
  backlog, repeat last value, zeros).

## Scoring

- Injected fault windows are positives. NAB-labeled windows are ignored:
  alarms inside them count neither as hits nor as false alarms, because they
  are real events, not injected faults.
- A fault is caught if any alarm falls inside its window. An alarm episode
  touching no fault window, no NAB window and no 1-hour grace period after
  a fault is a false alarm.
- Persistence rule: 3 consecutive points for every method.
- **Primary metric:** faults caught at 0.5 false alarms per series-day, with
  each method's threshold swept per series using the labels (the lowest
  threshold whose false alarm rate stays within budget). This is an upper
  bound for every method, applied equally.
- Secondary: faults caught at 0.25 and 1.0 false alarms per day, recall by
  fault type, and the calibrated protocol (threshold from the calibration
  day, no labels used) with its false alarm rate.

## What would count against the method

If any baseline matches or beats `optistreamai_trend` on the primary metric,
H1 is not supported and the write-up says so plainly.
