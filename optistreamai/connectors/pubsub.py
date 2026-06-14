"""Google Pub/Sub connector.

Pulls a batch of messages from a subscription, parses each JSON body into a
RawEvent, and builds a Dataset via the generic raw-event path. The Pub/Sub SDK
is imported lazily; ``parse_message`` is pure and unit-testable offline.

Expected message body (JSON, UTF-8):
    {"event_id","stream_id","timestamp","received_at","event_type","plays",
     "buffer_ms","latency_ms"}
``timestamp`` / ``received_at`` are epoch milliseconds.
"""
from __future__ import annotations

import json

from ..pipeline import Dataset
from ..validation import RawEvent
from .base import build_dataset_from_raw_events


def parse_message(data: bytes, received_at_fallback: int | None = None) -> RawEvent:
    """Parse a Pub/Sub message body (bytes) into a RawEvent."""
    obj = json.loads(data.decode("utf-8"))
    ts = obj.get("timestamp")
    return RawEvent(
        event_id=str(obj.get("event_id", "")),
        stream_id=str(obj.get("stream_id", "")),
        timestamp=int(ts) if ts is not None else None,
        received_at=int(obj.get("received_at", received_at_fallback or (ts or 0))),
        event_type=obj.get("event_type"),
        plays=obj.get("plays"),
        buffer_ms=float(obj.get("buffer_ms", 0)),
        latency_ms=float(obj.get("latency_ms", 0)),
    )


def pull_raw_events(project: str, subscription: str, max_messages: int = 5000,
                    timeout: float = 10.0, client=None) -> list[RawEvent]:
    """Pull up to ``max_messages`` messages and ack them. Lazy SDK import."""
    if client is None:
        from google.cloud import pubsub_v1  # lazy import
        client = pubsub_v1.SubscriberClient()
    sub_path = client.subscription_path(project, subscription)
    events: list[RawEvent] = []
    ack_ids: list[str] = []
    remaining = max_messages
    while remaining > 0:
        resp = client.pull(request={"subscription": sub_path,
                                    "max_messages": min(1000, remaining)},
                           timeout=timeout)
        if not resp.received_messages:
            break
        for m in resp.received_messages:
            try:
                events.append(parse_message(m.message.data))
            except Exception:
                pass
            ack_ids.append(m.ack_id)
        remaining -= len(resp.received_messages)
    if ack_ids:
        client.acknowledge(request={"subscription": sub_path, "ack_ids": ack_ids})
    return events


def build_dataset_from_pubsub(project: str, subscription: str, now: int,
                              max_messages: int = 5000, points: int = 180,
                              client=None) -> Dataset:
    events = pull_raw_events(project, subscription, max_messages, client=client)
    return build_dataset_from_raw_events(events, now, points, source="pubsub")
