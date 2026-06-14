"""Dashboard: real-time data-quality health."""
from __future__ import annotations

import streamlit as st

from optistreamai.metrics import (aggregate_series, filtered_streams, fmt_num,
                                  in_range, pct, slice_points, stream_status)
from ui import components as cm
from ui import charts
from ui import state
from ui.theme import card


def render():
    ds = state.current_dataset()
    filters = state.get_filters()
    streams = filtered_streams(filters)
    ids = [s.id for s in streams]

    cm.page_header("Data Quality Health",
                   "Real-time data integrity across monitored streaming telemetry")

    agg = slice_points(aggregate_series(ds.frames, ids), state.now_ms(),
                       filters["range"])

    valid = int(agg["valid_events"].sum()) if not agg.empty else 0
    rejected = int(agg["rejected_events"].sum()) if not agg.empty else 0
    flagged = int((agg["anomaly_score"] >= 0.6).sum()) if not agg.empty else 0
    anomaly_rate = pct(flagged, len(agg) if not agg.empty else 1)
    latency = agg["latency_ms"].tail(5).mean() if not agg.empty else 0
    dq = agg["quality_score"].tail(5).mean() if not agg.empty else 0
    active = sum(1 for s in streams
                 if stream_status(ds.frames.get(s.id)) != "offline")

    cm.kpi_row([
        ("Valid Events", fmt_num(valid), f"{dq:.1f} avg DQ"),
        ("Rejected Events", fmt_num(rejected),
         f"{pct(rejected, valid + rejected):.2f}% of total"),
        ("Anomaly Rate", f"{anomaly_rate:.1f}%", f"{flagged} flagged min"),
        ("Data Latency", f"{round(latency)} ms", "avg, last 5 min"),
        ("Active Streams", str(active), f"of {len(streams)} monitored"),
    ])

    st.write("")
    left, right = st.columns([2, 1])
    with left:
        with card("Data Quality Score",
                  "Composite DQ score (reject rate, anomaly score, errors)"):
            if not agg.empty:
                st.plotly_chart(charts.quality_score_chart(agg),
                                use_container_width=True)
    with right:
        with card("Stream Health", "Current status per stream"):
            for s in streams:
                df = ds.frames.get(s.id)
                stt = stream_status(df)
                last_q = (df["quality_score"].iloc[-1]
                          if df is not None and not df.empty else "-")
                st.markdown(
                    f"{cm.STATUS_EMOJI.get(stt,'')} **{s.name}** "
                    f"&nbsp;<span style='color:#5f6c82'>{s.platform} / {s.region}</span>"
                    f" &nbsp; DQ {last_q}", unsafe_allow_html=True)

    with card("Recent Data Issues",
              "Validation rejections and detected anomalies"):
        issues = [i for i in state.issues_view(ds)
                  if i.stream_id in ids
                  and in_range(i.ts, state.now_ms(), filters["range"])][:25]
        if issues:
            df = cm.issues_table(issues)
            event = st.dataframe(
                df, hide_index=True, use_container_width=True,
                on_select="rerun", selection_mode="single-row",
                column_order=["Time", "Severity", "Issue Type", "Stream",
                              "Root Cause", "Source", "Status"],
                key="dash_issues")
            iid = cm.selected_id(event, df)
            if iid:
                obj = next((i for i in issues if i.id == iid), None)
                if obj and obj.status != "resolved":
                    if st.button(f"Resolve {iid}", key="resolve_issue"):
                        state.set_issue_status(iid, "resolved")
                        st.rerun()
        else:
            st.info("No issues in the selected range/filters.")
