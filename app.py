"""OptiStreamAI - Streamlit entry point.

Renders the shared sidebar (brand, scenario controls, filter rail) and the
top-level module navigation. Each module lives in views/.
"""
from __future__ import annotations

import os

import streamlit as st


def _load_dotenv() -> None:
    """Load KEY=VALUE pairs from a local .env (if present) into the environment.
    Dependency-free; existing env vars take precedence. See .env.example."""
    from pathlib import Path
    env = Path(__file__).with_name(".env")
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv()

st.set_page_config(page_title="OptiStreamAI",
                   page_icon="📈", layout="wide",
                   initial_sidebar_state="expanded")

from optistreamai.streams import PLATFORMS, REGIONS, STREAM_TYPES  # noqa: E402
from ui import state  # noqa: E402
from ui.theme import inject_theme  # noqa: E402
from views import (anomaly_detection, dashboard, feedback,  # noqa: E402
                   incidents, ingestion)

inject_theme()
state.init_state()

# ---------------- navigation (top of sidebar) ----------------
pages = [
    st.Page(dashboard.render, title="Dashboard", icon="📊",
            url_path="dashboard", default=True),
    st.Page(ingestion.render, title="Ingestion", icon="📡",
            url_path="ingestion"),
    st.Page(anomaly_detection.render, title="Anomaly Detection", icon="⚠️",
            url_path="anomaly"),
    st.Page(incidents.render, title="Incidents", icon="🔗",
            url_path="incidents"),
    st.Page(feedback.render, title="Feedback", icon="🔁",
            url_path="feedback"),
]
nav = st.navigation(pages)

# ---------------- sidebar: brand + controls + filters ----------------
with st.sidebar:
    st.markdown("## OptiStream**AI**")
    st.caption(f"Data quality & anomaly operations · source: {state.active_source()}")

    st.divider()
    st.markdown("**Scenario**")
    c1, c2 = st.columns(2)
    if c1.button("🔄 Regenerate", help="New random scenario (re-runs ARIMA + IsolationForest)",
                 use_container_width=True):
        state.regenerate_scenario()
        st.rerun()
    if c2.button("↺ Reset", help="Return to the deterministic baseline",
                 use_container_width=True):
        state.reset_scenario()
        st.rerun()
    live = st.checkbox("Live clock (auto-refresh)", value=False,
                       help="Refresh the view every 5 seconds")
    if live:
        try:
            from streamlit_autorefresh import st_autorefresh
            st_autorefresh(interval=5000, key="live_refresh")
        except Exception:
            st.caption("(auto-refresh unavailable)")

    st.divider()
    st.markdown("**Filters**")
    st.radio("Date Range", ["1h", "3h", "6h", "24h"], index=2, key="flt_range",
             horizontal=True)
    st.selectbox("Platform", ["all"] + PLATFORMS, key="flt_platform")
    st.selectbox("Region", ["all"] + REGIONS, key="flt_region")
    st.selectbox("Stream Type", ["all"] + STREAM_TYPES, key="flt_type")
    if st.button("Reset filters", use_container_width=True):
        st.session_state["flt_range"] = "6h"
        st.session_state["flt_platform"] = "all"
        st.session_state["flt_region"] = "all"
        st.session_state["flt_type"] = "all"
        st.rerun()

nav.run()
