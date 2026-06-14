# Extending OptiStreamAI

Each section lists the files to touch and a minimal example. After a change, run
`python scripts/smoke.py` then `streamlit run app.py`.

## Add a new stream

`optistreamai/streams.py` - append to `STREAMS`:

```python
Stream("apac-live", "APAC Live", "Global", "Live", "Mobile", 5000),
```

Optionally plant an episode in `optistreamai/generators.py::PLANTED`. New
region/platform/type values must also be added to the `REGIONS` / `PLATFORMS` /
`STREAM_TYPES` lists in `streams.py`.

## Add a validation rule

`optistreamai/validation.py` - add a branch to `_first_violation` (rules run in
order; first match rejects) and a row to `RULE_SUMMARY`:

```python
if e.latency_ms > 2000:
    return ("HIGH_LATENCY", "Out-of-range buffer_ms", "medium",
            f"latency_ms={e.latency_ms} exceeds 2000ms")
```

For a brand-new issue category, extend the `issue_type` strings used in
`models.DataIssue` consumers accordingly.

## Add an anomaly type

1. Add the string to `ANOMALY_TYPES` in `optistreamai/models.py`.
2. Add a matching `AnomalyProfile` to `optistreamai/anomaly_profiles.py` (model,
   metric, layers, root_cause, related_code_change, remediation).
3. Optionally add it to `RETRAIN_TYPES` in `optistreamai/feedback.py`.

## Add / swap an anomaly detector

`optistreamai/detection.py`. Keep the public shapes and callers do not change:

- ARIMA: replace the body of `arima_forecast` but return
  `Forecast(predicted, lower, upper, backend)`.
- IsolationForest: replace `IsolationForestDetector` internals but keep
  `fit(features)`, `score(features) -> 0..1 array`, and
  `contributions(row) -> [(feature, weight)]`.

To add an additional detector, write a function and blend it into the decision in
`pipeline.analyze_frames` (for example `score = max(if_score, new_score)`).

## Add an incident correlation rule

`optistreamai/correlation.py` - adjust the clustering in `correlate_incidents`
(the `WINDOW_MS` comparison or the grouping key) and `_build_incident`
(layers/severity/cause). Keep ids deterministic
(`INC-<hash(stream+opened_at)>`) so user status changes persist across reruns.

## Add a dashboard widget

1. New metric: add the column to feature frames in `generators.py` (and have
   connectors produce it), aggregate it in `metrics.aggregate_series`, and add it
   to `SERIES_COLUMNS` in `models.py`.
2. New chart: add a builder in `ui/charts.py` (reuse the `C` palette and
   `_LAYOUT`).
3. Render it in a view (`views/*.py`) with `st.plotly_chart`, and add a KPI with
   `components.kpi_row`.

## Add a real connector

The engine is source-agnostic. To add a source, produce either `RawEvent`
objects or per-stream feature frames, then call the pipeline:

```python
# RawEvent source (Kafka, files, webhook, Pub/Sub)
from optistreamai.connectors.base import build_dataset_from_raw_events
ds = build_dataset_from_raw_events(my_raw_events, now_ms, source="kafka")

# Pre-aggregated source (warehouse)
from optistreamai.pipeline import analyze_frames
ds = analyze_frames(my_frames, now_ms, source="redshift")
```

To expose it in the UI, add a branch in `ui/state.get_dataset` keyed on a new
`OPTISTREAM_SOURCE` value, and read its config from env vars (mirror the BigQuery/
Pub/Sub branches). Keep heavy SDK imports lazy so the base app still runs.

BigQuery/Pub/Sub connectors already exist in `optistreamai/connectors/`; use them
as templates. Test mappings offline by injecting `run_query` (BigQuery) or
synthetic `RawEvent`s (raw path), as in `scripts/test_connectors.py`.

## Add a real notification (Slack / email)

Notifications are currently visual (ingestion log + badges). To send real alerts,
do it where incidents are created (after `correlate_incidents`), in a backend or a
scheduled job (Streamlit is request-driven and not ideal for outbound alerting):

```python
import requests, os
def notify(incident):
    requests.post(os.environ["SLACK_WEBHOOK_URL"], json={
        "text": f"[{incident.severity}] {incident.title} - {incident.remediation}"})
```

Debounce on the deterministic `incident.id` so a growing incident does not spam
the channel. Keep secrets in environment variables, never in the client.

## Persisting state

User actions live in `st.session_state` and reset when the session ends. To
persist, serialize the override maps (in `ui/state.py`) to a file or database and
rehydrate on `init_state`. For shared/multi-user state, move them to a backend.

## Checklist

- Update `optistreamai/models.py` first when the data shape changes.
- Keep engine functions pure (no Streamlit imports in `optistreamai/`).
- Run `python scripts/smoke.py`, `python scripts/test_connectors.py`, and
  `python scripts/validate_app.py`.
