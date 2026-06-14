"""The five reference streaming products monitored by OptiStreamAI, plus the
filter dimensions used by the UI."""
from __future__ import annotations

from .models import Stream

STREAMS: list[Stream] = [
    Stream("us-east-hvod", "US-East HVOD", "US-East", "HVOD", "Web", 9200),
    Stream("eu-live", "EU-Live", "EU", "Live", "CTV", 6400),
    Stream("latam-fast", "LATAM FAST", "LATAM", "FAST", "Roku", 4100),
    Stream("mobile-avod", "Mobile AVOD", "Global", "AVOD", "Mobile", 11800),
    Stream("ctv-premium", "CTV Premium", "US-West", "Premium", "CTV", 5200),
]

STREAM_BY_ID: dict[str, Stream] = {s.id: s for s in STREAMS}

PLATFORMS = ["Web", "Mobile", "CTV", "Roku"]
REGIONS = ["US-East", "US-West", "EU", "LATAM", "Global"]
STREAM_TYPES = ["HVOD", "Live", "FAST", "AVOD", "Premium"]


def stream_name(stream_id: str) -> str:
    s = STREAM_BY_ID.get(stream_id)
    return s.name if s else stream_id
