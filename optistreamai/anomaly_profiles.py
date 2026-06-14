"""Knowledge base mapping each anomaly type to the metric it perturbs, the
affected pipeline layers, a root-cause hypothesis, a (mock) related code change,
and recommended remediation. Drives detection labels, correlation, and the
root-cause / remediation panels."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AnomalyProfile:
    type: str
    model: str  # "ARIMA" | "IsolationForest"
    metric: str
    layers: tuple[str, ...]
    root_cause: str
    related_code_change: str
    remediation: str


ANOMALY_PROFILES: dict[str, AnomalyProfile] = {
    "CDN cache miss": AnomalyProfile(
        "CDN cache miss", "IsolationForest", "latency_ms",
        ("Data Source", "Ingestion"),
        "Edge CDN cache-miss surge is forcing origin re-fetches, raising latency and buffering.",
        "cdn-config@1487 (TTL lowered for VOD manifests)",
        "Warm/purge affected CDN cache, restore manifest TTL, and fail traffic over to the secondary POP.",
    ),
    "ETL delay": AnomalyProfile(
        "ETL delay", "ARIMA", "lag",
        ("Ingestion", "Validation"),
        "Dataflow ETL backlog is delaying event availability in BigQuery, inflating ingestion lag.",
        "etl-pipeline@2231 (windowing/trigger change)",
        "Scale Dataflow workers, drain the backlog, and verify BigQuery slot reservations.",
    ),
    "Timestamp gap": AnomalyProfile(
        "Timestamp gap", "ARIMA", "plays",
        ("Data Source", "Validation"),
        "A dropped event batch / client clock skew created a gap in the event timeline.",
        "sdk-clock@884 (client event-time handling)",
        "Enable server-side event time, backfill the missing window, and alert the producer team.",
    ),
    "Duplicate event": AnomalyProfile(
        "Duplicate event", "IsolationForest", "plays",
        ("Ingestion", "Validation"),
        "At-least-once delivery retries are emitting duplicate events, inflating play counts.",
        "consumer-dedup@1190 (ack/retry refactor)",
        "Enable idempotency keys and a dedup window in the Pub/Sub consumer; reconcile affected KPIs.",
    ),
    "Missing ad beacon": AnomalyProfile(
        "Missing ad beacon", "IsolationForest", "ad_beacon_rate",
        ("Data Source", "API"),
        "Ad SDK is not firing impression beacons, threatening ad-delivery compliance and revenue.",
        "ad-sdk@1322 (VAST beacon refactor)",
        "Validate VAST tags, confirm ad SDK init order, and notify ad-ops of impacted inventory.",
    ),
    "Buffering spike": AnomalyProfile(
        "Buffering spike", "IsolationForest", "buffer_ms",
        ("Data Source", "Ingestion"),
        "A bitrate-ladder/encoder change is causing rebuffering and dropping concurrent plays.",
        "abr-ladder@1556 (new rendition set)",
        "Roll back the bitrate ladder, check origin egress, and monitor rebuffer-ratio recovery.",
    ),
    "Regional outage": AnomalyProfile(
        "Regional outage", "ARIMA", "plays",
        ("Data Source", "API", "Ingestion"),
        "A regional POP / API gateway outage has collapsed plays and spiked errors.",
        "gateway@1601 (canary rollout)",
        "Fail over the affected region, roll back the gateway canary, and open an SRE incident bridge.",
    ),
    "Schema drift": AnomalyProfile(
        "Schema drift", "IsolationForest", "errors",
        ("Validation", "ML Model"),
        "A producer changed the event schema (new/renamed field), spiking validation rejections.",
        "event-schema@1720 (field rename)",
        "Update the schema contract and validation rule pack; coordinate a producer rollback.",
    ),
}
