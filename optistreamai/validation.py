"""Deterministic data-validation rules.

Streaming events are validated against a fixed rule pack before entering the
analytics pipeline. Each rule is explainable and produces a precise reason on
failure. Rules run in order; the first failure rejects the record.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Severity

BUFFER_MAX_MS = 15_000
SKEW_MAX_MS = 120_000   # |received_at - timestamp| tolerance
GAP_MAX_MS = 300_000    # max gap from previous event of the same stream


@dataclass
class RawEvent:
    event_id: str
    stream_id: str
    timestamp: int | None      # event time, epoch ms
    received_at: int           # ingestion time, epoch ms
    event_type: str | None
    plays: int | None
    buffer_ms: float
    latency_ms: float


@dataclass
class ValidationFailure:
    event_id: str
    stream_id: str
    ts: int
    rule_id: str
    issue_type: str
    severity: Severity
    reason: str


@dataclass
class ValidationResult:
    total: int
    valid: int
    rejected: int
    failures: list[ValidationFailure]


def validate_batch(events: list[RawEvent]) -> ValidationResult:
    """Run the rule pack across a batch of raw events (order matters)."""
    seen_ids: set[str] = set()
    last_ts_by_stream: dict[str, int] = {}
    failures: list[ValidationFailure] = []
    valid = 0

    for e in events:
        rule = _first_violation(e, seen_ids, last_ts_by_stream)
        if rule is None:
            valid += 1
        else:
            rule_id, issue_type, severity, reason = rule
            ts = e.timestamp if e.timestamp is not None else e.received_at
            failures.append(
                ValidationFailure(e.event_id, e.stream_id, ts, rule_id,
                                  issue_type, severity, reason)
            )
        # update context (track ids/timestamps regardless of outcome)
        seen_ids.add(e.event_id)
        if e.timestamp is not None:
            last_ts_by_stream[e.stream_id] = e.timestamp

    return ValidationResult(len(events), valid, len(failures), failures)


def _first_violation(e: RawEvent, seen_ids: set[str],
                     last_ts: dict[str, int]):
    # REQUIRED_FIELDS (critical)
    if (not e.stream_id or e.timestamp is None or not e.event_type
            or e.plays is None):
        return ("REQUIRED_FIELDS", "Missing required field", "critical",
                "Required field missing (stream_id, timestamp, event_type or plays)")
    # NEGATIVE_PLAYS (high)
    if e.plays is not None and e.plays < 0:
        return ("NEGATIVE_PLAYS", "Negative plays", "high",
                f"plays={e.plays} is negative (must be >= 0)")
    # BUFFER_RANGE (medium)
    if e.buffer_ms < 0 or e.buffer_ms > BUFFER_MAX_MS:
        return ("BUFFER_RANGE", "Out-of-range buffer_ms", "medium",
                f"buffer_ms={e.buffer_ms} outside accepted range [0, {BUFFER_MAX_MS}]")
    # DUPLICATE_EVENT (medium)
    if e.event_id in seen_ids:
        return ("DUPLICATE_EVENT", "Duplicate event", "medium",
                f"event_id {e.event_id} already ingested (duplicate)")
    # TIMESTAMP_SKEW (high)
    if e.timestamp is not None:
        skew = abs(e.received_at - e.timestamp)
        gap = e.timestamp - last_ts.get(e.stream_id, e.timestamp)
        if skew > SKEW_MAX_MS or gap > GAP_MAX_MS:
            return ("TIMESTAMP_SKEW", "Timestamp gap/skew", "high",
                    f"timestamp skew/gap exceeds tolerance (skew {round(skew/1000)}s)")
    return None


RULE_SUMMARY = [
    ("REQUIRED_FIELDS", "Missing required field", "critical"),
    ("NEGATIVE_PLAYS", "Negative plays", "high"),
    ("BUFFER_RANGE", "Out-of-range buffer_ms", "medium"),
    ("DUPLICATE_EVENT", "Duplicate event", "medium"),
    ("TIMESTAMP_SKEW", "Timestamp gap/skew", "high"),
]
