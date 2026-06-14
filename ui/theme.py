"""Theme to match the OptiStreamAI TypeScript app: dark palette, teal accent,
bordered KPI and section cards, compact dark tables. Applied via injected CSS
on top of the dark base theme in .streamlit/config.toml.
"""
from __future__ import annotations

from contextlib import contextmanager

import streamlit as st

# palette mirrors src/index.css in the TS app
_CSS = """
<style>
:root {
  --bg:#0a0e16; --bg-elev:#0f1521; --card:#141d2d; --border:#233047;
  --border-soft:#1b2536; --text:#e8eef8; --muted:#8a98b0; --dim:#5f6c82;
  --accent:#2dd4bf; --accent-dim:#14b8a6;
}

/* comfortable page padding + hide Streamlit chrome for clean screenshots */
.block-container, [data-testid="stMainBlockContainer"] {
  padding: 1.6rem 3rem 3rem 3rem !important; max-width: 1600px;
}
[data-testid="stToolbar"], [data-testid="stDecoration"] { display: none; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stAppViewContainer"] { background: var(--bg); }

html, body, [class*="css"] { font-size: 14px; }
h1 { font-size: 1.45rem; letter-spacing: -0.3px; }
h2 { font-size: 1.15rem; }
h3 { font-size: 1.0rem; }

/* KPI cards (st.metric) -> TS .kpi-card */
[data-testid="stMetric"] {
  background: var(--card); border: 1px solid var(--border);
  border-radius: 10px; padding: 14px 16px;
}
[data-testid="stMetricLabel"] p {
  text-transform: uppercase; letter-spacing: 0.4px;
  font-size: 11px !important; font-weight: 600; color: var(--muted);
}
[data-testid="stMetricValue"] {
  font-size: 26px; font-weight: 700; font-variant-numeric: tabular-nums;
  color: var(--text);
}
[data-testid="stMetricDelta"] { color: var(--muted) !important; font-size: 12px; }
[data-testid="stMetricDelta"] svg { display: none; }

/* bordered containers (st.container(border=True)) -> TS .card */
[data-testid="stVerticalBlockBorderWrapper"] {
  background: var(--card); border: 1px solid var(--border) !important;
  border-radius: 10px;
}
.oc-title { font-weight: 600; font-size: 0.95rem; color: var(--text); }
.oc-sub { color: var(--dim); font-size: 0.78rem; margin: 2px 0 10px; }

/* sidebar -> TS filter rail */
[data-testid="stSidebar"] {
  background: var(--bg-elev); border-right: 1px solid var(--border);
}
[data-testid="stSidebarUserContent"] { padding: 1rem 1.1rem 2rem 1.1rem !important; }
[data-testid="stSidebar"] [data-testid="stMetric"] { background: transparent; }

/* buttons -> TS .btn / .btn-primary */
.stButton > button, [data-testid="stBaseButton-secondary"] {
  background: var(--card); border: 1px solid var(--border); color: var(--text);
  border-radius: 7px; font-weight: 600; font-size: 12.5px;
}
.stButton > button:hover { border-color: #2f3e58; background: #18222f; }
[data-testid="stBaseButton-primary"] {
  background: var(--accent-dim); border-color: var(--accent-dim); color: #04201d;
}
[data-testid="stBaseButton-primary"]:hover {
  background: var(--accent); border-color: var(--accent);
}

/* tables */
[data-testid="stDataFrame"] { border: 1px solid var(--border); border-radius: 8px; }

/* code / log panel -> TS .log-list */
[data-testid="stCode"], pre, code {
  background: #0c1320 !important; font-size: 12px !important;
}

/* captions, dividers, spacing */
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
  color: var(--muted);
}
hr { border-color: var(--border-soft); margin: 0.6rem 0; }
[data-testid="stVerticalBlock"] { gap: 0.85rem; }

/* selects / radios on dark */
[data-baseweb="select"] > div { background: var(--card); border-color: var(--border); }
</style>
"""


def inject_theme() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


@contextmanager
def card(title: str | None = None, subtitle: str | None = None):
    """A bordered section card (mirrors the TS .card with header)."""
    with st.container(border=True):
        if title:
            sub = f"<div class='oc-sub'>{subtitle}</div>" if subtitle else ""
            st.markdown(f"<div class='oc-title'>{title}</div>{sub}",
                        unsafe_allow_html=True)
        yield
