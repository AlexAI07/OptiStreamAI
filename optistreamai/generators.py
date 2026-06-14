"""Telemetry generation.

Produces deterministic, realistic minute-level streaming telemetry for the five
reference streams and plants a handful of anomaly episodes. The detectors in
``detection.py`` then flag those episodes, so surfaced anomalies are genuine
detector output rather than hand-typed. Also emits a raw-event batch for the
deterministic validator.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .streams import STREAMS
from .validation import RawEvent

SEED = 20260614
POINTS = 180          # minutes of history
MINUTE_MS = 60_000

# Which anomaly episodes to plant per stream (type, recent?)
PLANTED: dict[str, list[tuple[str, bool]]] = {
    "us-east-hvod": [("CDN cache miss", True), ("Duplicate event", False)],
    "eu-live": [("Regional outage", True), ("Buffering spike", False)],
    "latam-fast": [("ETL delay", True), ("Missing ad beacon", False)],
    "mobile-avod": [("Schema drift", True), ("Buffering spike", False)],
    "ctv-premium": [("Timestamp gap", True), ("CDN cache miss", False)],
}


@dataclass
class Episode:
    type: str
    start: int
    end: int


def _seasonal(i: int) -> float:
    phase = (i % 1440) / 1440
    return 0.82 + 0.18 * np.sin(phase * np.pi * 2 - np.pi / 2)


def _build_episodes(stream_id: str, rng: np.random.Generator) -> list[Episode]:
    out: list[Episode] = []
    for typ, recent in PLANTED.get(stream_id, []):
        length = int(rng.integers(7, 15))
        if recent:
            start = POINTS - int(rng.integers(length + 4, length + 23))
        else:
            start = int(rng.integers(20, POINTS - 70))
        out.append(Episode(typ, start, min(POINTS - 2, start + length)))
    return out


def _ramp(i: int, ep: Episode) -> float:
    span = max(1, ep.end - ep.start)
    return float(np.sin(((i - ep.start) / span) * np.pi))  # 0..1..0


def build_feature_frames(
    now: int, seed: int = SEED
) -> tuple[dict[str, pd.DataFrame], dict[str, list[Episode]]]:
    """Return per-stream raw feature frames and the planted episodes."""
    rng = np.random.default_rng(seed)
    frames: dict[str, pd.DataFrame] = {}
    episodes_by_stream: dict[str, list[Episode]] = {}

    for stream in STREAMS:
        episodes = _build_episodes(stream.id, rng)
        episodes_by_stream[stream.id] = episodes
        base_latency = 70 + rng.uniform(0, 50)
        base_buffer = 380 + rng.uniform(0, 220)
        base_lag = 3 + rng.uniform(0, 2.5)

        rows = []
        for i in range(POINTS):
            plays = stream.baseline_plays * _seasonal(i) * (1 + rng.normal(0, 0.03))
            buffer = base_buffer * (1 + rng.normal(0, 0.08))
            latency = base_latency * (1 + rng.normal(0, 0.07))
            errors = max(0.0, rng.normal(stream.baseline_plays * 0.0012, 4))
            ad_beacon = 0.985 - abs(rng.normal(0, 0.004))
            lag = base_lag * (1 + rng.normal(0, 0.12))
            reject_rate = 0.0025 + abs(rng.normal(0, 0.001))

            for ep in episodes:
                if i < ep.start or i > ep.end:
                    continue
                w = _ramp(i, ep)
                t = ep.type
                if t == "CDN cache miss":
                    latency *= 1 + 1.9 * w
                    buffer *= 1 + 1.3 * w
                    errors *= 1 + 1.4 * w
                elif t == "ETL delay":
                    lag *= 1 + 5.5 * w
                    latency *= 1 + 0.5 * w
                elif t == "Timestamp gap":
                    plays *= 1 - 0.5 * w
                    ad_beacon -= 0.05 * w
                    reject_rate += 0.01 * w
                elif t == "Duplicate event":
                    plays *= 1 + 0.5 * w
                    reject_rate += 0.02 * w
                elif t == "Missing ad beacon":
                    ad_beacon -= 0.42 * w
                elif t == "Buffering spike":
                    buffer *= 1 + 3.0 * w
                    plays *= 1 - 0.16 * w
                elif t == "Regional outage":
                    plays *= 1 - 0.78 * w
                    errors *= 1 + 7 * w
                    latency *= 1 + 0.9 * w
                elif t == "Schema drift":
                    errors *= 1 + 5 * w
                    reject_rate += 0.06 * w

            plays = max(0, round(plays))
            events = round(plays * (6 + rng.uniform(0, 1.5)))
            rows.append({
                "ts": now - (POINTS - 1 - i) * MINUTE_MS,
                "plays": plays,
                "buffer_ms": round(buffer),
                "latency_ms": round(latency),
                "errors": round(errors),
                "ad_beacon_rate": float(np.clip(ad_beacon, 0.3, 0.999)),
                "lag": round(float(max(0.5, lag)), 1),
                "reject_rate": float(min(0.12, reject_rate)),
                "events": events,
            })
        frames[stream.id] = pd.DataFrame(rows)
    return frames, episodes_by_stream


_EVENT_TYPES = ["play", "pause", "heartbeat", "error", "ad_start", "ad_complete"]


def generate_raw_events(now: int, seed: int = SEED + 7) -> list[RawEvent]:
    """Chronologically ordered raw events per stream (~1/min) with ~6%
    deliberately invalid records, for the deterministic validator."""
    rng = np.random.default_rng(seed)
    events: list[RawEvent] = []
    per_stream = 110
    counter = 0
    for stream in STREAMS:
        ts = now - per_stream * MINUTE_MS
        for _ in range(per_stream):
            ts += MINUTE_MS + int(rng.integers(-6000, 6001))
            eid = f"evt-{stream.id}-{counter}"
            counter += 1
            e = RawEvent(
                event_id=eid,
                stream_id=stream.id,
                timestamp=ts,
                received_at=ts + int(rng.integers(200, 4000)),
                event_type=_EVENT_TYPES[int(rng.integers(0, len(_EVENT_TYPES)))],
                plays=int(rng.integers(0, 5)),
                buffer_ms=int(rng.integers(0, 1200)),
                latency_ms=int(rng.integers(40, 220)),
            )
            roll = rng.random()
            if roll < 0.012:
                e.event_type = None
            elif roll < 0.022:
                e.stream_id = ""
            elif roll < 0.034:
                e.plays = -int(rng.integers(1, 6))
            elif roll < 0.046:
                e.buffer_ms = int(rng.integers(16000, 42000))
            elif roll < 0.056:
                e.received_at = ts + int(rng.integers(150000, 400000))
            elif roll < 0.062:
                ts += int(rng.integers(360000, 600000))  # real timeline gap
                e.timestamp = ts
                e.received_at = ts + int(rng.integers(200, 4000))
            events.append(e)
            if roll > 0.99:
                dup = RawEvent(**{**e.__dict__})
                dup.received_at = e.received_at + 40
                events.append(dup)
    return events
