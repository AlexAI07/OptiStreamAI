"""Core domain model (dataclasses + literals).

Mirrors the shapes used across generation, services, and the Streamlit UI.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Severity = Literal["critical", "high", "medium", "low"]
StreamStatus = Literal["healthy", "degraded", "critical", "offline"]
DetectorModel = Literal["ARIMA", "IsolationForest"]
AnomalyStatus = Literal["open", "investigating", "resolved"]
IncidentStatus = Literal["open", "investigating", "mitigated", "resolved"]
FeedbackStatus = Literal["open-review", "awaiting-retrain", "rule-updated", "closed"]
IssueStatus = Literal["open", "investigating", "resolved"]
LogLevel = Literal["INFO", "WARN", "CRIT", "OK"]

ANOMALY_TYPES = [
    "CDN cache miss",
    "ETL delay",
    "Timestamp gap",
    "Duplicate event",
    "Missing ad beacon",
    "Buffering spike",
    "Regional outage",
    "Schema drift",
]

INCIDENT_LAYERS = [
    "Data Source",
    "Ingestion",
    "Validation",
    "ML Model",
    "API",
    "Dashboard",
]


@dataclass(frozen=True)
class Stream:
    id: str
    name: str
    region: str
    type: str
    platform: str
    baseline_plays: int


@dataclass
class FeatureContribution:
    feature: str
    contribution: float  # 0..1


@dataclass
class Anomaly:
    id: str
    ts: int  # epoch ms
    stream_id: str
    type: str
    model: DetectorModel
    score: float  # 0..1
    severity: Severity
    status: AnomalyStatus
    summary: str
    root_cause_hypothesis: str
    feature_contributions: list[FeatureContribution]
    metric: str
    observed: float
    expected: float
    lower: float
    upper: float
    incident_id: str | None = None


@dataclass
class DataIssue:
    id: str
    ts: int
    severity: Severity
    issue_type: str
    stream_id: str
    root_cause: str
    status: IssueStatus
    source: Literal["validation", "anomaly"]


@dataclass
class Incident:
    id: str
    title: str
    stream_id: str
    severity: Severity
    status: IncidentStatus
    opened_at: int
    layers: list[str]
    anomaly_ids: list[str]
    alert_count: int
    suspected_cause: str
    related_code_change: str
    remediation: str
    resolved_at: int | None = None


@dataclass
class TimelineEvent:
    label: str
    ts: int
    state: Literal["done", "active", "pending"]


@dataclass
class FeedbackItem:
    id: str
    incident_id: str
    stream_id: str
    owner: str
    root_cause: str
    resolution: str
    model_update_required: bool
    model_update: str
    status: FeedbackStatus
    timeline: list[TimelineEvent]
    updated_at: int


@dataclass
class LogEntry:
    id: str
    ts: int
    level: LogLevel
    stream_id: str
    message: str


# Series columns produced by the generator / detectors (one row per minute):
SERIES_COLUMNS = [
    "ts",
    "plays",
    "valid_events",
    "rejected_events",
    "buffer_ms",
    "latency_ms",
    "errors",
    "ad_beacon_rate",
    "throughput",
    "lag",
    "quality_score",
    "forecast",
    "lower",
    "upper",
    "anomaly_score",
]


def severity_from_score(score: float) -> Severity:
    if score >= 0.8:
        return "critical"
    if score >= 0.6:
        return "high"
    if score >= 0.4:
        return "medium"
    return "low"
