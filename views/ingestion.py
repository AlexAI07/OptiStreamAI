"""Ingestion Monitoring: pipeline health and live log."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from optistreamai.metrics import (aggregate_series, filtered_streams, fmt_num,
                                  fmt_time, in_range, pct, slice_points,
                                  stream_status)
from optistreamai.streams import stream_name
from ui import charts, components as cm, state
from ui.theme import card


def render():
    ds = state.current_dataset()
    filters = state.get_filters()
    streams = filtered_streams(filters)
    ids = [s.id for s in streams]
    now = state.now_ms()

    cm.page_header("Ingestion Monitoring",
                   "Operational health of the streaming telemetry ingestion pipeline")

    agg = slice_points(aggregate_series(ds.frames, ids), now, filters["range"])
    recent = agg.tail(5) if not agg.empty else agg
    throughput = recent["throughput"].mean() if not agg.empty else 0
    lag = recent["lag"].mean() if not agg.empty else 0
    valid = int(agg["valid_events"].sum()) if not agg.empty else 0
    rejected = int(agg["rejected_events"].sum()) if not agg.empty else 0
    errors = int(agg["errors"].sum()) if not agg.empty else 0
    active = sum(1 for s in streams if stream_status(ds.frames.get(s.id)) != "offline")

    cm.kpi_row([
        ("Active Streams", str(active), "consuming partitions"),
        ("Avg Throughput", f"{fmt_num(throughput)} ev/s", "aggregate, last 5m"),
        ("Avg Lag", f"{lag:.1f} s", "within SLA" if lag <= 8 else "above target"),
        ("Error Rate", f"{pct(errors, valid + rejected):.2f}%", "errors / total"),
    ])

    st.write("")
    with card("Event Ingestion Throughput",
              "Aggregate events/sec across selected streams"):
        if not agg.empty:
            st.plotly_chart(charts.throughput_chart(agg), use_container_width=True)

    left, right = st.columns(2)
    with left:
        with card("Stream Health", "Per-stream ingestion status"):
            rows = []
            for s in streams:
                df = slice_points(ds.frames.get(s.id), now, filters["range"])
                last = df.iloc[-1] if df is not None and not df.empty else None
                rows.append({
                    "Stream": s.name,
                    "Status": cm.status(stream_status(ds.frames.get(s.id))),
                    "Events": fmt_num((df["valid_events"] + df["rejected_events"]).sum()) if last is not None else "-",
                    "Errors": fmt_num(df["errors"].sum()) if last is not None else "-",
                    "Lag": f"{last['lag']:.1f}s" if last is not None else "-",
                    "Updated": fmt_time(int(last["ts"])) if last is not None else "-",
                })
            st.dataframe(pd.DataFrame(rows), hide_index=True,
                         use_container_width=True)
    with right:
        with card("Ingestion Log", "Live healthy / critical ingestion events"):
            logs = [l for l in ds.logs
                    if l.stream_id in ids and in_range(l.ts, now, filters["range"])][:60]
            lines = "\n".join(
                f"{fmt_time(l.ts)}  {l.level:<4}  [{stream_name(l.stream_id)}] {l.message}"
                for l in logs)
            st.code(lines or "No log entries in range.", language="log")
