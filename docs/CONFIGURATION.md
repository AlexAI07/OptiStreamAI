# Configuration Guide

The app runs with zero configuration on generated data. Two kinds of settings
exist: **environment variables** (real, read at runtime to select a data source)
and **source constants** (tunables in the Python modules).

## Environment variables

Read by `ui/state.py`. All are optional; defaults keep the app on generated data.
A local `.env` file (copy from `.env.example`) is auto-loaded by `app.py`;
real environment variables take precedence over `.env`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `OPTISTREAM_SOURCE` | `mock` | Data source: `mock`, `bigquery`, or `pubsub`. |
| `OPTISTREAM_BQ_TABLE` | (none) | BigQuery table `project.dataset.events` (required when source = bigquery). |
| `OPTISTREAM_BQ_HOURS` | `3` | Lookback window for the BigQuery aggregation query. |
| `OPTISTREAM_BQ_PROJECT` | (ADC default) | GCP project for the BigQuery client. |
| `OPTISTREAM_PUBSUB_PROJECT` | (none) | GCP project (required when source = pubsub). |
| `OPTISTREAM_PUBSUB_SUBSCRIPTION` | (none) | Pub/Sub subscription id (required when source = pubsub). |
| `GOOGLE_APPLICATION_CREDENTIALS` | (none) | Path to a service-account JSON (standard GCP auth). |

If a non-mock source raises (missing var, bad auth, unreachable), the app shows a
warning and falls back to generated data. The active source is shown in the
sidebar.

Example (PowerShell):

```powershell
$env:OPTISTREAM_SOURCE = "bigquery"
$env:OPTISTREAM_BQ_TABLE = "my-project.streaming.events"
$env:GOOGLE_APPLICATION_CREDENTIALS = "C:\keys\sa.json"
streamlit run app.py
```

See [CONNECTING_SOURCES.md](CONNECTING_SOURCES.md) for the full source setup.

## Detection settings

File: `optistreamai/detection.py`

| Setting | Default | Meaning |
| --- | --- | --- |
| `arima_forecast(series, order=(2,1,2), alpha=0.05)` | order (2,1,2), alpha 0.05 | statsmodels ARIMA order and confidence level (95%). |
| exp-smoothing fallback | alpha 0.4, beta 0.15, z 1.96, window 24 | Used only if the ARIMA fit fails to converge. |
| `IsolationForestDetector` | `n_estimators=200, contamination="auto", random_state=42` | scikit-learn IsolationForest hyperparameters. |
| `FEATURE_COLUMNS` | plays_deviation, buffer_ms, latency_ms, errors, ad_beacon_miss, ingest_lag | The six features scored. |

Anomaly score is the min-max normalized `-score_samples`. Per-feature
contributions come from positive robust z-scores at each point.

## Severity thresholds

File: `optistreamai/models.py` (`severity_from_score`): `>= 0.8` critical,
`>= 0.6` high, `>= 0.4` medium, else low.

Anomaly creation threshold (in `pipeline.analyze_frames`):
`score >= 0.55 or out_of_band`, debounced by `i - last_idx >= 4`.

## Validation thresholds

File: `optistreamai/validation.py`

| Constant | Default |
| --- | --- |
| `BUFFER_MAX_MS` | `15000` |
| `SKEW_MAX_MS` | `120000` (120s) |
| `GAP_MAX_MS` | `300000` (5 min) |

Rules (in order): missing required field (critical), negative plays (high),
out-of-range buffer_ms (medium), duplicate event (medium), timestamp gap/skew
(high).

## Streams

File: `optistreamai/streams.py` (`STREAMS`).

| id | name | region | type | platform | baseline_plays |
| --- | --- | --- | --- | --- | --- |
| us-east-hvod | US-East HVOD | US-East | HVOD | Web | 9200 |
| eu-live | EU-Live | EU | Live | CTV | 6400 |
| latam-fast | LATAM FAST | LATAM | FAST | Roku | 4100 |
| mobile-avod | Mobile AVOD | Global | AVOD | Mobile | 11800 |
| ctv-premium | CTV Premium | US-West | Premium | CTV | 5200 |

Filter dimensions (`PLATFORMS`, `REGIONS`, `STREAM_TYPES`) are exported here too.

## Generated telemetry settings

File: `optistreamai/generators.py`

| Constant | Default | Meaning |
| --- | --- | --- |
| `SEED` | `20260614` | Deterministic baseline seed. |
| `POINTS` | `180` | Minutes of history per stream. |
| `PLANTED` | per-stream map | Planted anomaly episodes (type + recent). |
| raw batch | `per_stream = 110` | Raw events per stream for the validator. |

The "Regenerate" sidebar button swaps in a random seed (new scenario); "Reset"
returns to `SEED`.

## Correlation and feedback settings

- `optistreamai/correlation.py`: `WINDOW_MS = 22 * 60000`; status by latest-anomaly
  age (`<18m` open, `<40m` investigating, `<75m` mitigated, else resolved); ids
  `INC-<hash(stream+opened_at)>`.
- `optistreamai/feedback.py`: `OWNERS`, `RETRAIN_TYPES` (Schema drift, Duplicate
  event, Missing ad beacon, CDN cache miss), timeline offsets 0/6/18/32/48 min.

## UI settings

- `ui/state.py`: `get_dataset` is cached on `(seed, minute, source)`. Live clock
  uses `streamlit-autorefresh` every 5s.
- `optistreamai/metrics.py`: `RANGE_MS` (1h/3h/6h/24h); `stream_status` thresholds
  (anomaly >= 0.8 or quality < 70 -> critical; >= 0.5 or < 88 -> degraded).
- `ui/charts.py`: color palette `C`; quality chart y-range [40,100] with a 90
  reference line; anomaly-score threshold line at 0.6.

## Changing configuration safely

1. Edit the constant in the file above (not the call sites).
2. `python scripts/smoke.py` to confirm the engine still passes.
3. `streamlit run app.py` to verify the UI.
4. For data-shape changes, update `optistreamai/models.py` first.
