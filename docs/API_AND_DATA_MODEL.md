# API and Data Model

There is **no HTTP API**. The UI consumes the engine's Python functions and
dataclasses directly. This documents the data model and the engine's public
"API" (the functions the UI and connectors call).

Types are in `optistreamai/models.py` and `optistreamai/validation.py`.

## Literals

```python
Severity        = "critical" | "high" | "medium" | "low"
StreamStatus    = "healthy" | "degraded" | "critical" | "offline"
DetectorModel   = "ARIMA" | "IsolationForest"
AnomalyStatus   = "open" | "investigating" | "resolved"
IncidentStatus  = "open" | "investigating" | "mitigated" | "resolved"
FeedbackStatus  = "open-review" | "awaiting-retrain" | "rule-updated" | "closed"
IssueStatus     = "open" | "investigating" | "resolved"
LogLevel        = "INFO" | "WARN" | "CRIT" | "OK"

ANOMALY_TYPES   = [CDN cache miss, ETL delay, Timestamp gap, Duplicate event,
                   Missing ad beacon, Buffering spike, Regional outage, Schema drift]
INCIDENT_LAYERS = [Data Source, Ingestion, Validation, ML Model, API, Dashboard]
```

## Dataclasses

```python
@dataclass(frozen=True)
class Stream:
    id: str; name: str; region: str; type: str; platform: str; baseline_plays: int

@dataclass
class FeatureContribution:
    feature: str; contribution: float        # 0..1

@dataclass
class Anomaly:
    id: str; ts: int; stream_id: str; type: str; model: DetectorModel
    score: float; severity: Severity; status: AnomalyStatus
    summary: str; root_cause_hypothesis: str
    feature_contributions: list[FeatureContribution]
    metric: str; observed: float; expected: float; lower: float; upper: float
    incident_id: str | None = None

@dataclass
class DataIssue:
    id: str; ts: int; severity: Severity; issue_type: str; stream_id: str
    root_cause: str; status: IssueStatus; source: "validation" | "anomaly"

@dataclass
class Incident:
    id: str; title: str; stream_id: str; severity: Severity; status: IncidentStatus
    opened_at: int; layers: list[str]; anomaly_ids: list[str]; alert_count: int
    suspected_cause: str; related_code_change: str; remediation: str
    resolved_at: int | None = None

@dataclass
class TimelineEvent:
    label: str; ts: int; state: "done" | "active" | "pending"

@dataclass
class FeedbackItem:
    id: str; incident_id: str; stream_id: str; owner: str
    root_cause: str; resolution: str
    model_update_required: bool; model_update: str
    status: FeedbackStatus; timeline: list[TimelineEvent]; updated_at: int

@dataclass
class LogEntry:
    id: str; ts: int; level: LogLevel; stream_id: str; message: str
```

## Telemetry event (`RawEvent`) and validation result

```python
@dataclass
class RawEvent:
    event_id: str; stream_id: str
    timestamp: int | None; received_at: int
    event_type: str | None; plays: int | None
    buffer_ms: float; latency_ms: float

@dataclass
class ValidationResult:
    total: int; valid: int; rejected: int
    failures: list[ValidationFailure]   # event_id, stream_id, ts, rule_id, issue_type, severity, reason
```

## Feature frame (per stream, per minute)

A pandas DataFrame. Required columns (`pipeline.REQUIRED_FRAME_COLUMNS`):
`ts, plays, buffer_ms, latency_ms, errors, ad_beacon_rate, lag`. Optional (filled
if absent): `events, reject_rate`. After `analyze_frames`, each frame also has:
`forecast, lower, upper, anomaly_score, valid_events, rejected_events,
throughput, quality_score`.

## Dataset (engine output)

```python
@dataclass
class Dataset:
    frames: dict[str, pd.DataFrame]   # stream_id -> series
    anomalies: list[Anomaly]
    issues: list[DataIssue]
    incidents: list[Incident]
    feedback: list[FeedbackItem]
    logs: list[LogEntry]
    raw_validation: dict              # {total, valid, rejected}
    arima_backend: str                # "arima" or "expsmoothing"
    generated_at: int
    source: str                       # "mock" | "bigquery" | "pubsub" | "raw"
```

## Engine functions

```python
# pipeline.py
build_dataset(now: int, seed: int = 20260614) -> Dataset
analyze_frames(frames, now, episodes_by_stream=None, raw_events=None,
               source="mock") -> Dataset
ensure_frame_columns(df) -> pd.DataFrame

# validation.py
validate_batch(events: list[RawEvent]) -> ValidationResult

# detection.py
arima_forecast(series, order=(2,1,2), alpha=0.05) -> Forecast  # predicted/lower/upper/backend
class IsolationForestDetector:
    fit(features: pd.DataFrame) -> self
    score(features: pd.DataFrame) -> np.ndarray            # 0..1 per row
    contributions(row: pd.Series) -> list[tuple[str, float]]

# correlation.py
correlate_incidents(anomalies, now) -> (list[Incident], dict[anomaly_id, incident_id])

# feedback.py
build_feedback(incidents, anomalies_by_id: dict[str, Anomaly]) -> list[FeedbackItem]

# metrics.py
filtered_streams(filters) -> list[Stream]
slice_points(df, now, range) -> pd.DataFrame
aggregate_series(frames, stream_ids) -> pd.DataFrame
stream_status(df) -> StreamStatus
fmt_num / fmt_time / fmt_duration / pct
```

## Connector functions

```python
# connectors/base.py
aggregate_raw_to_frames(events, now, points=180) -> dict[str, pd.DataFrame]
build_dataset_from_raw_events(events, now, points=180, source="raw") -> Dataset

# connectors/bigquery.py
default_query(table, hours) -> str
frames_from_long_df(df, now, points=180) -> dict[str, pd.DataFrame]
build_dataset_from_bigquery(table, now, hours=3, points=180,
                            run_query=None, project=None, credentials=None) -> Dataset

# connectors/pubsub.py
parse_message(data: bytes, received_at_fallback=None) -> RawEvent
pull_raw_events(project, subscription, max_messages=5000, timeout=10.0, client=None) -> list[RawEvent]
build_dataset_from_pubsub(project, subscription, now, max_messages=5000, points=180, client=None) -> Dataset
```

## Example objects

```python
Anomaly(id="ANM-0003", ts=1750000000000, stream_id="latam-fast",
        type="ETL delay", model="ARIMA", score=0.71, severity="high",
        status="open", summary="Ingestion lag 21s on LATAM FAST ...",
        root_cause_hypothesis="Dataflow ETL backlog ...",
        feature_contributions=[FeatureContribution("ingest_lag", 0.62)],
        metric="lag", observed=21, expected=4, lower=3800, upper=4400)
```

## How the UI consumes it

`ui/state.current_dataset()` returns a cached `Dataset` (mock or connector based
on `OPTISTREAM_SOURCE`). Views read `ds.frames` / `ds.anomalies` / etc., apply
filters with `metrics.py`, and render. User actions write status overrides into
`st.session_state`; `state.anomalies_view/incidents_view/feedback_view/issues_view`
apply them at render so they persist across reruns (until the session ends).
