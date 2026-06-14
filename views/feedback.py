"""Feedback Loop & Model Improvement."""
from __future__ import annotations

import streamlit as st

from optistreamai.metrics import filtered_streams, fmt_time, in_range
from optistreamai.streams import stream_name
from ui import components as cm, state
from ui.theme import card


def render():
    ds = state.current_dataset()
    filters = state.get_filters()
    ids = [s.id for s in filtered_streams(filters)]
    now = state.now_ms()

    cm.page_header("Feedback Loop & Model Improvement",
                   "QA investigation outcomes feeding rule-pack and model retraining")

    items = [f for f in state.feedback_view(ds)
             if f.stream_id in ids and in_range(f.updated_at, now, filters["range"])]

    cm.kpi_row([
        ("Open Reviews", str(sum(1 for f in items if f.status == "open-review")), "QA in progress"),
        ("Awaiting Retrain", str(sum(1 for f in items if f.status == "awaiting-retrain")), "queued for MLOps"),
        ("Rule / Model Updates", str(sum(1 for f in items if f.status == "rule-updated")), "rule packs updated"),
        ("Closed Loops", str(sum(1 for f in items if f.status == "closed")), "feedback applied"),
    ])

    sel_id = st.session_state.sel_feedback
    selected = next((f for f in items if f.id == sel_id),
                    items[0] if items else None)

    st.write("")
    left, right = st.columns([2, 1])
    with left:
        with card("Feedback Items", "QA resolutions and model-update decisions"):
            if items:
                df = cm.feedback_table(items)
                event = st.dataframe(
                    df, hide_index=True, use_container_width=True,
                    on_select="rerun", selection_mode="single-row",
                    column_order=["Incident", "Owner", "Root Cause",
                                  "Model Update", "Status"],
                    key="fb_table")
                fid = cm.selected_id(event, df)
                if fid:
                    st.session_state.sel_feedback = fid
                    selected = next((f for f in items if f.id == fid), selected)
            else:
                st.info("No feedback items in the selected range/filters.")
    with right:
        with card("Improvement Loop",
                  (f"{selected.id} - {selected.incident_id}") if selected else None):
            if not selected:
                st.caption("Select a feedback item.")
            else:
                f = selected
                st.markdown("**Lifecycle**")
                mark = {"done": "✅", "active": "🔵", "pending": "⚪"}
                for t in f.timeline:
                    st.markdown(f"{mark.get(t.state,'')} {t.label}  "
                                f"<span style='color:#5f6c82'>{fmt_time(t.ts)}</span>",
                                unsafe_allow_html=True)
                st.markdown("**Resolution**")
                st.info(f.resolution)
                st.markdown(f"**Model update:** {f.model_update}")
                c1, c2, c3 = st.columns(3)
                with c1:
                    if st.button("Schedule retrain", key="f_rt",
                                 disabled=f.status in ("awaiting-retrain", "closed")):
                        state.schedule_retrain(f.id); st.rerun()
                with c2:
                    if st.button("Update rule pack", key="f_rp",
                                 disabled=f.status == "closed"):
                        state.update_rule_pack(f.id); st.rerun()
                with c3:
                    if st.button("Mark resolved", key="f_done", type="primary",
                                 disabled=f.status == "closed"):
                        state.mark_feedback_resolved(f.id, f.incident_id); st.rerun()
