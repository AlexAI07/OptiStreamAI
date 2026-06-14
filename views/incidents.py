"""Incident Correlation Center."""
from __future__ import annotations

import streamlit as st

from optistreamai.metrics import (filtered_streams, fmt_duration, fmt_time,
                                  in_range)
from optistreamai.models import INCIDENT_LAYERS
from optistreamai.streams import stream_name
from ui import components as cm, state
from ui.theme import card


def render():
    ds = state.current_dataset()
    filters = state.get_filters()
    ids = [s.id for s in filtered_streams(filters)]
    now = state.now_ms()

    cm.page_header("Incident Correlation Center",
                   "Anomalies and alerts correlated across pipeline layers into incidents")

    incidents = [i for i in state.incidents_view(ds)
                 if i.stream_id in ids and in_range(i.opened_at, now, filters["range"])]
    anoms = state.anomalies_view(ds)

    open_cnt = sum(1 for i in incidents if i.status in ("open", "investigating"))
    critical = sum(1 for i in incidents if i.severity == "critical")
    durations = [(i.resolved_at or now) - i.opened_at for i in incidents]
    resolved = [i for i in incidents if i.resolved_at]
    mttr = (sum((i.resolved_at - i.opened_at) for i in resolved) / len(resolved)) if resolved else 0
    avg_dur = (sum(durations) / len(durations)) if durations else 0

    cm.kpi_row([
        ("Open Incidents", str(open_cnt), f"{len(incidents)} total in range"),
        ("Critical", str(critical), "active" if critical else "none"),
        ("Avg Duration", fmt_duration(avg_dur) if avg_dur else "-", "open + resolved"),
        ("MTTR", fmt_duration(mttr) if mttr else "-", "mean time to resolve"),
    ])

    sel_id = st.session_state.sel_incident
    selected = next((i for i in incidents if i.id == sel_id),
                    incidents[0] if incidents else None)

    st.write("")
    with card("Correlation Map",
              (f"{selected.title} - layers touched by {len(selected.anomaly_ids)} "
               f"correlated anomalies") if selected else "Select an incident"):
        if selected:
            _correlation_map(selected)
        else:
            st.caption("No incident selected.")

    left, right = st.columns([2, 1])
    with left:
        with card("Incidents", "Select a row to inspect"):
            if incidents:
                df = cm.incidents_table(incidents)
                event = st.dataframe(
                    df, hide_index=True, use_container_width=True,
                    on_select="rerun", selection_mode="single-row",
                    column_order=["Opened", "Incident", "Severity", "Layers",
                                  "Alerts", "Status"],
                    key="inc_table")
                iid = cm.selected_id(event, df)
                if iid:
                    st.session_state.sel_incident = iid
                    selected = next((i for i in incidents if i.id == iid), selected)
            else:
                st.info("No incidents in the selected range/filters.")
    with right:
        with card("Root Cause", selected.id if selected else None):
            if not selected:
                st.caption("Select an incident.")
            else:
                st.error(selected.suspected_cause)
                st.markdown(f"**Related code change**\n\n`{selected.related_code_change}`")
                st.markdown("**Recommended remediation**")
                st.info(selected.remediation)
                st.markdown("**Update status**")
                c1, c2, c3 = st.columns(3)
                with c1:
                    if st.button("Investigating", key="i_inv",
                                 disabled=selected.status == "investigating"):
                        state.set_incident_status(selected.id, "investigating"); st.rerun()
                with c2:
                    if st.button("Mitigated", key="i_mit",
                                 disabled=selected.status == "mitigated"):
                        state.set_incident_status(selected.id, "mitigated"); st.rerun()
                with c3:
                    if st.button("Resolve", key="i_res", type="primary",
                                 disabled=selected.status == "resolved"):
                        state.set_incident_status(selected.id, "resolved"); st.rerun()

    with card("Correlated Events",
              (f"Anomalies grouped into {selected.id}") if selected else "Select an incident"):
        if selected:
            corr = [a for a in anoms if a.incident_id == selected.id]
            if corr:
                df = cm.anomalies_table(corr)
                st.dataframe(df, hide_index=True, use_container_width=True,
                             column_order=["Time", "Stream", "Type", "Score",
                                           "Severity", "Model", "Status"])
            else:
                st.caption("No correlated events.")


def _correlation_map(incident):
    affected = set(incident.layers)
    color = {"critical": "#ef4444", "high": "#f59e0b"}.get(incident.severity, "#2dd4bf")
    cols = st.columns(len(INCIDENT_LAYERS))
    for col, layer in zip(cols, INCIDENT_LAYERS):
        on = layer in affected
        bg = "#15212f" if on else "#0e1623"
        border = color if on else "#233047"
        label = "impacted" if on else "nominal"
        col.markdown(
            f"<div style='border:1px solid {border};background:{bg};"
            f"border-radius:8px;padding:10px;text-align:center;'>"
            f"<div style='font-weight:600;font-size:12px'>{layer}</div>"
            f"<div style='font-size:10px;color:#8a98b0'>{label}</div></div>",
            unsafe_allow_html=True)
