"""Small shared UI helpers (KPI rows, severity/status formatting, table frames)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from optistreamai.metrics import fmt_time
from optistreamai.streams import stream_name

SEV_EMOJI = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵"}
STATUS_EMOJI = {
    "healthy": "🟢", "degraded": "🟡", "critical": "🔴", "offline": "⚪",
    "open": "🟠", "investigating": "🟡", "resolved": "🟢", "mitigated": "🔵",
    "open-review": "🟠", "awaiting-retrain": "🟣", "rule-updated": "🔵",
    "closed": "🟢",
}


def sev(label: str) -> str:
    return f"{SEV_EMOJI.get(label, '')} {label}"


def status(label: str) -> str:
    return f"{STATUS_EMOJI.get(label, '')} {label}"


def kpi_row(items: list[tuple[str, str, str | None]]):
    """items: list of (label, value, help/delta-or-None)."""
    cols = st.columns(len(items))
    for col, (label, value, sub) in zip(cols, items):
        with col:
            st.metric(label, value, sub if sub else None, delta_color="off")


def page_header(title: str, sub: str):
    st.markdown(f"### {title}")
    st.caption(sub)


def anomalies_table(anoms) -> pd.DataFrame:
    return pd.DataFrame([{
        "Time": fmt_time(a.ts), "Stream": stream_name(a.stream_id),
        "Type": a.type, "Score": round(a.score, 2),
        "Severity": sev(a.severity), "Model": a.model,
        "Status": status(a.status), "_id": a.id,
    } for a in anoms])


def issues_table(issues) -> pd.DataFrame:
    return pd.DataFrame([{
        "Time": fmt_time(i.ts), "Severity": sev(i.severity),
        "Issue Type": i.issue_type, "Stream": stream_name(i.stream_id),
        "Root Cause": i.root_cause, "Source": i.source,
        "Status": status(i.status), "_id": i.id,
    } for i in issues])


def incidents_table(incs) -> pd.DataFrame:
    return pd.DataFrame([{
        "Opened": fmt_time(i.opened_at), "Incident": i.title,
        "Severity": sev(i.severity), "Layers": len(i.layers),
        "Alerts": i.alert_count, "Status": status(i.status), "_id": i.id,
    } for i in incs])


def feedback_table(items) -> pd.DataFrame:
    return pd.DataFrame([{
        "Incident": f.incident_id, "Owner": f.owner,
        "Root Cause": f.root_cause,
        "Model Update": "required" if f.model_update_required else "none",
        "Status": status(f.status), "_id": f.id,
    } for f in items])


def selected_id(event, df: pd.DataFrame) -> str | None:
    """Read the selected row id from a st.dataframe selection event."""
    try:
        rows = event.selection.rows
    except Exception:
        return None
    if rows and "_id" in df.columns:
        return str(df.iloc[rows[0]]["_id"])
    return None
