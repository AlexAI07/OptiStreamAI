"""Incident correlation: group anomalies into incidents by stream + time window,
then infer affected layers, severity, suspected cause, and remediation from the
dominant anomaly."""
from __future__ import annotations

from .anomaly_profiles import ANOMALY_PROFILES
from .models import Anomaly, Incident, INCIDENT_LAYERS
from .streams import stream_name

MINUTE_MS = 60_000
WINDOW_MS = 22 * MINUTE_MS
_SEV_RANK = {"critical": 3, "high": 2, "medium": 1, "low": 0}


def _max_severity(items) -> str:
    best = "low"
    for it in items:
        if _SEV_RANK[it.severity] > _SEV_RANK[best]:
            best = it.severity
    return best


def _short_hash(s: str) -> str:
    h = 2166136261
    for ch in s:
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    return format(h, "x")[:6].upper()


def correlate_incidents(anomalies: list[Anomaly], now: int
                        ) -> tuple[list[Incident], dict[str, str]]:
    by_stream: dict[str, list[Anomaly]] = {}
    for a in anomalies:
        by_stream.setdefault(a.stream_id, []).append(a)

    incidents: list[Incident] = []
    anomaly_to_incident: dict[str, str] = {}

    for stream_id, lst in by_stream.items():
        cluster: list[Anomaly] = []

        def flush():
            if not cluster:
                return
            opened_at = min(a.ts for a in cluster)
            inc_id = f"INC-{_short_hash(f'{stream_id}-{opened_at}')}"
            incidents.append(_build_incident(inc_id, stream_id, list(cluster), now))
            for a in cluster:
                anomaly_to_incident[a.id] = inc_id

        for a in sorted(lst, key=lambda x: x.ts):
            if cluster and a.ts - cluster[-1].ts > WINDOW_MS:
                flush()
                cluster = []
            cluster.append(a)
        flush()

    incidents.sort(key=lambda i: i.opened_at, reverse=True)
    return incidents, anomaly_to_incident


def _build_incident(inc_id: str, stream_id: str, cluster: list[Anomaly],
                    now: int) -> Incident:
    dom = sorted(cluster, key=lambda a: (_SEV_RANK[a.severity], a.score),
                 reverse=True)[0]
    profile = ANOMALY_PROFILES[dom.type]

    layers = set()
    for a in cluster:
        layers.update(ANOMALY_PROFILES[a.type].layers)
    layers.add("ML Model")
    ordered_layers = [l for l in INCIDENT_LAYERS if l in layers]

    opened_at = min(a.ts for a in cluster)
    last_ts = max(a.ts for a in cluster)
    age_min = (now - last_ts) / MINUTE_MS
    resolved_at = None
    if age_min < 18:
        status = "open"
    elif age_min < 40:
        status = "investigating"
    elif age_min < 75:
        status = "mitigated"
    else:
        status = "resolved"
        resolved_at = last_ts + 12 * MINUTE_MS

    return Incident(
        id=inc_id,
        title=f"{dom.type} - {stream_name(stream_id)}",
        stream_id=stream_id,
        severity=_max_severity(cluster),
        status=status,
        opened_at=opened_at,
        resolved_at=resolved_at,
        layers=ordered_layers,
        anomaly_ids=[a.id for a in cluster],
        alert_count=len(cluster) * 3,
        suspected_cause=profile.root_cause,
        related_code_change=profile.related_code_change,
        remediation=profile.remediation,
    )
