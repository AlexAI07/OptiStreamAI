"""Anomaly Detection Console: ARIMA forecast + IsolationForest scoring."""
from __future__ import annotations

import streamlit as st

from optistreamai.metrics import (aggregate_series, filtered_streams, fmt_time,
                                  in_range, slice_points)
from optistreamai.streams import stream_name
from ui import charts, components as cm, state
from ui.theme import card


def render():
    ds = state.current_dataset()
    filters = state.get_filters()
    streams = filtered_streams(filters)
    ids = [s.id for s in streams]
    now = state.now_ms()

    cm.page_header(
        "Anomaly Detection Console",
        f"statsmodels ARIMA (backend: {ds.arima_backend}) + scikit-learn IsolationForest")

    anoms = [a for a in state.anomalies_view(ds)
             if a.stream_id in ids and in_range(a.ts, now, filters["range"])]

    critical = sum(1 for a in anoms if a.severity == "critical")
    affected = len({a.stream_id for a in anoms})
    avg_score = (sum(a.score for a in anoms) / len(anoms)) if anoms else 0
    confidence = min(99, round(86 + avg_score * 12))
    cm.kpi_row([
        ("Anomalies (range)", str(len(anoms)), "selected streams"),
        ("Critical", str(critical), "needs attention" if critical else "none"),
        ("Model Confidence", f"{confidence}%", "ensemble avg"),
        ("Streams Affected", str(affected), f"of {len(streams)}"),
    ])

    sel_id = st.session_state.sel_anomaly
    selected = next((a for a in anoms if a.id == sel_id), anoms[0] if anoms else None)
    focus_stream = selected.stream_id if selected else (ids[0] if ids else None)

    st.write("")
    with card():
        tab = st.radio("Chart", ["Anomaly Score", "ARIMA Forecast"],
                       horizontal=True, label_visibility="collapsed")
        if tab == "Anomaly Score":
            agg = slice_points(aggregate_series(ds.frames, ids), now, filters["range"])
            st.caption("Max IsolationForest score across selected streams")
            if not agg.empty:
                st.plotly_chart(charts.anomaly_score_chart(agg),
                                use_container_width=True)
        else:
            st.caption(f"Plays vs ARIMA forecast (95% band) - "
                       f"{stream_name(focus_stream) if focus_stream else ''}")
            if focus_stream:
                df = slice_points(ds.frames[focus_stream], now, filters["range"])
                st.plotly_chart(charts.forecast_band_chart(df),
                                use_container_width=True)

    left, right = st.columns([2, 1])
    with left:
        with card("Recent Anomalies", "Select a row for root-cause detail"):
            if anoms:
                df = cm.anomalies_table(anoms[:40])
                event = st.dataframe(
                    df, hide_index=True, use_container_width=True,
                    on_select="rerun", selection_mode="single-row",
                    column_order=["Time", "Stream", "Type", "Score", "Severity",
                                  "Model", "Status"],
                    key="anom_table")
                aid = cm.selected_id(event, df)
                if aid:
                    st.session_state.sel_anomaly = aid
                    selected = next((a for a in anoms if a.id == aid), selected)
            else:
                st.info("No anomalies in the selected range/filters.")
    with right:
        with card("Anomaly Detail", selected.id if selected else None):
            if not selected:
                st.caption("Select an anomaly to inspect.")
            else:
                a = selected
                st.markdown(
                    f"{cm.sev(a.severity)} &nbsp; `{a.model}` &nbsp; {cm.status(a.status)}",
                    unsafe_allow_html=True)
                st.markdown(f"**{a.type}** - {stream_name(a.stream_id)} - {fmt_time(a.ts)}")
                st.markdown("**Summary**")
                st.write(a.summary)
                st.markdown("**Root-cause hypothesis**")
                st.info(a.root_cause_hypothesis)
                st.markdown("**Signal**")
                st.write({
                    "metric": a.metric, "observed": a.observed,
                    "expected": a.expected, "score": a.score,
                    **({"band": f"{a.lower:.0f} - {a.upper:.0f}"} if a.model == "ARIMA" else {}),
                })
                st.markdown("**Feature contributions**")
                for fc in a.feature_contributions:
                    st.progress(min(1.0, fc.contribution),
                                text=f"{fc.feature} - {fc.contribution * 100:.0f}%")
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("Mark investigating", key="a_inv",
                                 disabled=a.status == "investigating"):
                        state.set_anomaly_status(a.id, "investigating")
                        st.rerun()
                with c2:
                    if st.button("Mark resolved", key="a_res", type="primary",
                                 disabled=a.status == "resolved"):
                        state.set_anomaly_status(a.id, "resolved")
                        st.rerun()
