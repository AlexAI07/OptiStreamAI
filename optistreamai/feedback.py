"""Feedback loop & model improvement: turn incidents into QA feedback items with
a lifecycle timeline. Whether retraining is required depends on the anomaly type.
"""
from __future__ import annotations

from .anomaly_profiles import ANOMALY_PROFILES
from .models import Anomaly, FeedbackItem, Incident, TimelineEvent

MINUTE_MS = 60_000

OWNERS = [
    "A. Petrova (QA)",
    "M. Chen (Data QA)",
    "R. Gomez (DTE)",
    "S. Ahmed (MLOps)",
    "L. Novak (QA)",
]

RETRAIN_TYPES = {
    "Schema drift",
    "Duplicate event",
    "Missing ad beacon",
    "CDN cache miss",
}

_REACHED = {
    "open-review": 2,
    "awaiting-retrain": 4,
    "rule-updated": 4,
    "closed": 5,
}


def _owner_for(inc_id: str) -> str:
    h = 0
    for ch in inc_id:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return OWNERS[h % len(OWNERS)]


def _status_for(incident: Incident, retrain: bool) -> str:
    s = incident.status
    if s in ("open", "investigating"):
        return "open-review"
    if s == "mitigated":
        return "awaiting-retrain" if retrain else "rule-updated"
    return "awaiting-retrain" if retrain else "closed"  # resolved


def _timeline(incident: Incident, status: str) -> list[TimelineEvent]:
    steps = [
        ("Anomaly opened", 0),
        ("QA assigned", 6),
        ("Root cause identified", 18),
        ("Retrain / rule-pack request", 32),
        ("Loop closed", 48),
    ]
    done = _REACHED[status]
    out = []
    for idx, (label, offset) in enumerate(steps):
        state = "done" if idx < done else ("active" if idx == done else "pending")
        out.append(TimelineEvent(label, incident.opened_at + offset * MINUTE_MS, state))
    return out


def build_feedback(incidents: list[Incident],
                   anomalies_by_id: dict[str, Anomaly]) -> list[FeedbackItem]:
    items: list[FeedbackItem] = []
    for inc in incidents:
        cands = [anomalies_by_id[a] for a in inc.anomaly_ids if a in anomalies_by_id]
        dom = sorted(cands, key=lambda a: a.score, reverse=True)[0] if cands else None
        typ = dom.type if dom else "Schema drift"
        profile = ANOMALY_PROFILES[typ]
        retrain = typ in RETRAIN_TYPES
        status = _status_for(inc, retrain)
        items.append(FeedbackItem(
            id=f"FB-{inc.id.replace('INC-', '')}",
            incident_id=inc.id,
            stream_id=inc.stream_id,
            owner=_owner_for(inc.id),
            root_cause=profile.root_cause,
            resolution=profile.remediation,
            model_update_required=retrain,
            model_update=(f'Retrain anomaly model + update rule pack for "{typ}"'
                          if retrain else
                          "No model change - rule thresholds confirmed"),
            status=status,
            timeline=_timeline(inc, status),
            updated_at=inc.resolved_at or inc.opened_at,
        ))
    return items
