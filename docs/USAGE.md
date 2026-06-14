# Usage Guide

How to operate the app. Screenshots are from the running app
(`docs/screenshots/`).

## Start

```bash
streamlit run app.py
```

Open <http://localhost:8501>. The sidebar shows the brand, the active data
**source** (mock by default), scenario controls, and the filter rail.

## Navigation and filters

The sidebar lists the five modules. The filter rail applies to every view:

- **Date Range:** 1h / 3h / 6h / 24h (default 6h).
- **Platform:** Web / Mobile / CTV / Roku (or all).
- **Region:** US-East / US-West / EU / LATAM / Global (or all).
- **Stream Type:** HVOD / Live / FAST / AVOD / Premium (or all).

Filters combine with AND; **Reset filters** restores defaults. Scenario controls:
**Regenerate** (new random scenario, re-runs ARIMA + IsolationForest), **Reset**
(deterministic baseline), and **Live clock** (auto-refresh every 5s).

## Dashboard

![Dashboard](screenshots/dashboard.png)

KPIs: Valid Events, Rejected Events, Anomaly Rate (share of minutes with score
>= 0.6), Data Latency (avg last 5 min), Active Streams. Below: the Data Quality
Score chart (target line at 90), per-stream health, and a Recent Data Issues
table. Select an issue row to reveal a **Resolve** button.

## Ingestion Monitoring

![Ingestion](screenshots/ingestion.png)

KPIs: Active Streams, Avg Throughput (ev/s), Avg Lag (with within-SLA hint),
Error Rate. Plus the throughput chart, a per-stream health table, and a live
ingestion log (`OK` / `INFO` / `WARN` / `CRIT`). Rising lag and a cluster of
`WARN`/`CRIT` lines for one stream is the usual first signal.

## Anomaly Detection Console

![Anomaly Detection](screenshots/anomaly.png)

KPIs: Anomalies (range), Critical, Model Confidence (`round(86 + avg_score*12)`,
capped 99%), Streams Affected. Toggle the chart between **Anomaly Score** (max
IsolationForest score with a 0.6 threshold line) and **ARIMA Forecast** (observed
plays vs forecast with the 95% confidence band for the focused stream). Select an
anomaly row to load the detail panel: severity, model, status, summary,
root-cause hypothesis, signal (metric/observed/expected/band/score), and
**feature contributions**. Actions: Mark investigating / Mark resolved.

Reading the outputs:

- **Anomaly score (0..1):** higher is more anomalous; >= 0.6 high, >= 0.8 critical.
- **Model:** `ARIMA` (forecast/band) or `IsolationForest` (multivariate).
- **Feature contributions:** the top feature usually points at the cause: high
  `latency_ms` -> CDN cache miss; `ingest_lag` -> ETL delay; `error_count` ->
  schema drift; low `ad_beacon` -> missing ad beacons; `buffer_ms` -> buffering
  spike.

## Incident Correlation Center

![Incidents](screenshots/incidents.png)

KPIs: Open Incidents, Critical, Avg Duration, MTTR. The correlation map shows the
selected incident's impacted layers (Data Source -> Ingestion -> Validation ->
ML Model -> API -> Dashboard). Select an incident for the root-cause panel
(suspected cause, related code change, remediation, status actions) and the
correlated-events table (the anomalies grouped into it).

## Feedback Loop & Model Improvement

![Feedback](screenshots/feedback.png)

KPIs: Open Reviews, Awaiting Retrain, Rule / Model Updates, Closed Loops. Select a
feedback item for the lifecycle timeline (anomaly opened -> QA assigned -> root
cause -> retrain/rule request -> closed), the resolution, the model-update
decision, and three actions: **Schedule retrain**, **Update rule pack**, **Mark
resolved** (also resolves the linked incident).

## Example end-to-end workflow

1. **Detect an ingestion spike.** On Ingestion, watch Avg Lag and the log for a
   stream trending bad (for example LATAM FAST with an ETL delay).
2. **Review the anomaly.** On Anomaly Detection, select it; confirm score and
   feature contributions (high `ingest_lag` confirms ETL delay).
3. **Open the correlated incident.** On Incidents, select the incident; the map
   shows Ingestion + Validation impacted; the table lists grouped anomalies.
4. **Identify the root cause.** Read the panel: ETL backlog delaying events;
   related code change; remediation (scale Dataflow, drain backlog).
5. **Add QA feedback.** On Feedback, open the matching item; review the timeline.
6. **Schedule retraining or update the rule pack,** then Mark resolved to close
   the loop (also resolves the incident).

## Connecting real data

Set `OPTISTREAM_SOURCE` (and the related variables) before launching to read from
BigQuery or Pub/Sub. See [CONNECTING_SOURCES.md](CONNECTING_SOURCES.md). The
active source is shown in the sidebar; on failure the app falls back to generated
data with a warning.
