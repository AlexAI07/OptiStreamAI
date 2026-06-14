# Connecting Data Sources

This build ships **real connectors**. By default the app uses generated
telemetry (`OPTISTREAM_SOURCE=mock`); set the source via environment variables to
read from BigQuery, Pub/Sub, or any source that yields raw events.

Connector code: `optistreamai/connectors/`. The GCP SDKs are imported lazily, so
the base app runs without them. Install extras with
`pip install -r requirements-connectors.txt`.

## How a source plugs in

Every source ends up as **per-stream feature frames** that the existing analysis
pipeline (`optistreamai/pipeline.analyze_frames`) turns into anomalies,
incidents, and feedback using the real ARIMA + IsolationForest detectors.

```mermaid
flowchart LR
  SRC["Source (BigQuery / Pub-Sub / Kafka / files)"] --> M["map to RawEvent or aggregated rows"]
  M --> F["per-stream feature frames"]
  F --> A["analyze_frames() (ARIMA + IsolationForest)"]
  A --> D["Dataset (anomalies, incidents, feedback)"]
  D --> UI["Streamlit UI"]
```

Required feature-frame columns (per `pipeline.REQUIRED_FRAME_COLUMNS`):
`ts, plays, buffer_ms, latency_ms, errors, ad_beacon_rate, lag`. Optional:
`events`, `reject_rate` (the pipeline fills these if absent).

## Canonical event schema (`RawEvent`)

For raw-event sources (Pub/Sub, Kafka, files). Defined in
`optistreamai/validation.py`.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `event_id` | str | yes | duplicate detection |
| `stream_id` | str | yes | must match a `STREAMS[].id` |
| `timestamp` | int or null | yes | event time, epoch ms |
| `received_at` | int | yes | ingestion time, epoch ms (lag/skew) |
| `event_type` | str or null | yes | play, pause, heartbeat, error, ad_start, ad_complete |
| `plays` | int or null | yes | must be >= 0 |
| `buffer_ms` | float | yes | range [0, 15000] |
| `latency_ms` | float | yes | used for latency metric |

Example JSON message:

```json
{"event_id":"evt-1","stream_id":"us-east-hvod","timestamp":1750000000000,
 "received_at":1750000000500,"event_type":"play","plays":1,
 "buffer_ms":410,"latency_ms":88}
```

## BigQuery

- **Code:** `optistreamai/connectors/bigquery.py`
- **Status:** implemented; offline-tested via an injected fake query in
  `scripts/test_connectors.py`. The live path needs your GCP project and
  credentials (not tested against live GCP here).
- **Expected source table** (rename in the query to match yours):
  `project.dataset.streaming_events(event_id, stream_id, event_timestamp,
  event_type, plays, buffer_ms, latency_ms)`.
- **Aggregation query** (`default_query`): one row per minute per stream with
  `plays`, `avg(buffer_ms)`, `avg(latency_ms)`, `errors`, `ad_beacon_rate`,
  `events`.

Enable it:

```powershell
$env:OPTISTREAM_SOURCE = "bigquery"
$env:OPTISTREAM_BQ_TABLE = "my-project.streaming.events"
$env:OPTISTREAM_BQ_HOURS = "3"
$env:GOOGLE_APPLICATION_CREDENTIALS = "C:\keys\sa.json"
streamlit run app.py
```

Programmatic use (and how the offline test injects a fake client):

```python
from optistreamai.connectors.bigquery import build_dataset_from_bigquery
ds = build_dataset_from_bigquery("proj.dataset.events", now_ms, hours=3)
# tests pass run_query=lambda sql: a_dataframe   # no network
```

- **Auth:** service-account JSON via `GOOGLE_APPLICATION_CREDENTIALS`, or any
  Application Default Credentials. The client is created server-side only.
- **Data flow:** query -> `frames_from_long_df` (pivot to per-stream frames) ->
  `analyze_frames` -> dashboards.

## Google Pub/Sub

- **Code:** `optistreamai/connectors/pubsub.py`
- **Status:** implemented; `parse_message` is offline-tested. The pull path needs
  a real subscription.
- **Message body:** JSON matching `RawEvent` (see schema above), UTF-8.

Enable it:

```powershell
$env:OPTISTREAM_SOURCE = "pubsub"
$env:OPTISTREAM_PUBSUB_PROJECT = "my-project"
$env:OPTISTREAM_PUBSUB_SUBSCRIPTION = "telemetry-sub"
$env:GOOGLE_APPLICATION_CREDENTIALS = "C:\keys\sa.json"
streamlit run app.py
```

- **Behavior:** pulls up to `max_messages`, parses each to `RawEvent`, acks, then
  aggregates to minute buckets (`base.aggregate_raw_to_frames`) and analyzes.
- **Auth:** service account with `roles/pubsub.subscriber`.

## Kafka, Cloud Storage, files, webhooks

Any source that produces `RawEvent` objects uses the generic path directly:

```python
from optistreamai.connectors.base import build_dataset_from_raw_events
events = my_loader()                 # list[RawEvent] from Kafka / GCS / CSV / webhook
ds = build_dataset_from_raw_events(events, now_ms, source="kafka")
```

- **Kafka:** add a `kafkajs`/`confluent-kafka` consumer that yields `RawEvent`.
- **Cloud Storage / files:** parse NDJSON/CSV lines into `RawEvent`.
- **Webhooks:** accept `RawEvent` (or arrays) on an HTTP endpoint and buffer them.

These paths are not wired to a sidebar option yet, but `build_dataset_from_raw_events`
is the single entry point; aggregation and detection are shared with Pub/Sub.

## What the connectors compute

`base.aggregate_raw_to_frames` buckets events per stream per minute and derives:
`plays` (count of play events), `buffer_ms`/`latency_ms` (means), `errors`
(count), `ad_beacon_rate` (ad_complete / ad_start), `lag` (mean
received_at - timestamp), `events` (count), and `reject_rate` (from the
deterministic validator). Empty minutes are interpolated so the detectors get a
continuous series.

## Summary

| Source | Implemented | Tested offline | Needs GCP creds | Entry point |
| --- | --- | --- | --- | --- |
| Mock (generated) | yes (default) | yes | no | `pipeline.build_dataset` |
| BigQuery | yes | yes (fake query) | yes (live) | `connectors.bigquery.build_dataset_from_bigquery` |
| Pub/Sub | yes | parse only | yes (live) | `connectors.pubsub.build_dataset_from_pubsub` |
| Raw events (Kafka/files/webhook) | yes | yes | no | `connectors.base.build_dataset_from_raw_events` |
