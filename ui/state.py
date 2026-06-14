"""Shared Streamlit state: cached dataset, filters, selections, and the
user-action overrides that persist across reruns (analogous to the React store).
"""
from __future__ import annotations

import os
import time

import streamlit as st

from optistreamai.generators import SEED
from optistreamai.pipeline import Dataset, build_dataset

DEFAULT_FILTERS = {"range": "6h", "platform": "all", "region": "all",
                   "stream_type": "all"}


def active_source() -> str:
    """Data source selected via the OPTISTREAM_SOURCE env var (default 'mock')."""
    return os.environ.get("OPTISTREAM_SOURCE", "mock").lower()


@st.cache_data(show_spinner="Running ARIMA + IsolationForest on telemetry...")
def get_dataset(seed: int, now_minute: int, source: str) -> Dataset:
    """Cached so ARIMA/IsolationForest run once per (scenario, minute, source)."""
    now = now_minute * 60_000
    if source == "bigquery":
        from optistreamai.connectors.bigquery import build_dataset_from_bigquery
        return build_dataset_from_bigquery(
            os.environ["OPTISTREAM_BQ_TABLE"], now,
            hours=int(os.environ.get("OPTISTREAM_BQ_HOURS", "3")),
            project=os.environ.get("OPTISTREAM_BQ_PROJECT"))
    if source == "pubsub":
        from optistreamai.connectors.pubsub import build_dataset_from_pubsub
        return build_dataset_from_pubsub(
            os.environ["OPTISTREAM_PUBSUB_PROJECT"],
            os.environ["OPTISTREAM_PUBSUB_SUBSCRIPTION"], now)
    return build_dataset(now, seed)


def now_ms() -> int:
    return int(time.time() * 1000)


def init_state() -> None:
    ss = st.session_state
    ss.setdefault("seed", SEED)
    ss.setdefault("anomaly_status", {})       # id -> status
    ss.setdefault("incident_status", {})      # id -> (status, resolved_at)
    ss.setdefault("feedback_status", {})      # id -> status
    ss.setdefault("issue_status", {})         # id -> status
    ss.setdefault("sel_anomaly", None)
    ss.setdefault("sel_incident", None)
    ss.setdefault("sel_feedback", None)


def get_filters() -> dict:
    ss = st.session_state
    return {
        "range": ss.get("flt_range", "6h"),
        "platform": ss.get("flt_platform", "all"),
        "region": ss.get("flt_region", "all"),
        "stream_type": ss.get("flt_type", "all"),
    }


def current_dataset() -> Dataset:
    # round to the minute so a live clock does not refit every second
    source = active_source()
    minute = now_ms() // 60_000
    try:
        return get_dataset(st.session_state.seed, minute, source)
    except Exception as exc:  # real source misconfigured/unreachable -> mock
        if source != "mock":
            st.warning(f"Data source '{source}' unavailable ({exc}). "
                       f"Falling back to generated data.")
            return get_dataset(st.session_state.seed, minute, "mock")
        raise


# ---- override application (immutable dataset + session overrides) ----

def anomalies_view(ds: Dataset):
    ov = st.session_state.anomaly_status
    out = []
    for a in ds.anomalies:
        if a.id in ov:
            a = _clone(a, status=ov[a.id])
        out.append(a)
    return out


def incidents_view(ds: Dataset):
    ov = st.session_state.incident_status
    out = []
    for i in ds.incidents:
        if i.id in ov:
            status, resolved = ov[i.id]
            i = _clone(i, status=status,
                       resolved_at=resolved if resolved else i.resolved_at)
        out.append(i)
    return out


def feedback_view(ds: Dataset):
    ov = st.session_state.feedback_status
    out = []
    for f in ds.feedback:
        if f.id in ov:
            f = _clone(f, status=ov[f.id])
        out.append(f)
    return out


def issues_view(ds: Dataset):
    ov = st.session_state.issue_status
    out = []
    for i in ds.issues:
        if i.id in ov:
            i = _clone(i, status=ov[i.id])
        out.append(i)
    return out


def _clone(obj, **changes):
    import copy
    c = copy.copy(obj)
    for k, v in changes.items():
        setattr(c, k, v)
    return c


# ---- actions ----

def set_anomaly_status(aid: str, status: str):
    st.session_state.anomaly_status[aid] = status


def set_incident_status(iid: str, status: str):
    resolved = now_ms() if status == "resolved" else None
    st.session_state.incident_status[iid] = (status, resolved)


def set_issue_status(iid: str, status: str):
    st.session_state.issue_status[iid] = status


def schedule_retrain(fid: str):
    st.session_state.feedback_status[fid] = "awaiting-retrain"


def update_rule_pack(fid: str):
    st.session_state.feedback_status[fid] = "rule-updated"


def mark_feedback_resolved(fid: str, incident_id: str):
    st.session_state.feedback_status[fid] = "closed"
    st.session_state.incident_status[incident_id] = ("resolved", now_ms())


def regenerate_scenario():
    """New random scenario (re-runs ARIMA + IsolationForest on fresh data)."""
    import random
    st.session_state.seed = random.randint(1, 2_000_000_000)
    for k in ("anomaly_status", "incident_status", "feedback_status",
              "issue_status"):
        st.session_state[k] = {}
    st.session_state.sel_anomaly = None
    st.session_state.sel_incident = None


def reset_scenario():
    st.session_state.seed = SEED
    for k in ("anomaly_status", "incident_status", "feedback_status",
              "issue_status"):
        st.session_state[k] = {}
