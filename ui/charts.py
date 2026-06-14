"""Plotly chart builders for the dashboards."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

C = {
    "accent": "#2dd4bf",
    "blue": "#3b82f6",
    "amber": "#f59e0b",
    "red": "#ef4444",
    "green": "#22c55e",
    "purple": "#8b5cf6",
    "grid": "#1b2536",
}

_LAYOUT = dict(
    template="plotly_dark",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    margin=dict(l=10, r=10, t=10, b=10),
    height=260,
    showlegend=False,
    hovermode="x unified",
    xaxis=dict(gridcolor=C["grid"]),
    yaxis=dict(gridcolor=C["grid"]),
)


def _x(df: pd.DataFrame):
    return pd.to_datetime(df["ts"], unit="ms")


def quality_score_chart(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=_x(df), y=df["quality_score"], mode="lines",
        line=dict(color=C["accent"], width=2), fill="tozeroy",
        fillcolor="rgba(45,212,191,0.15)", name="DQ score"))
    fig.add_hline(y=90, line=dict(color=C["amber"], dash="dash", width=1))
    fig.update_layout(**_LAYOUT)
    fig.update_yaxes(range=[40, 100])
    return fig


def throughput_chart(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=_x(df), y=df["throughput"], mode="lines",
        line=dict(color=C["blue"], width=2), fill="tozeroy",
        fillcolor="rgba(59,130,246,0.15)", name="throughput"))
    fig.update_layout(**_LAYOUT)
    return fig


def anomaly_score_chart(df: pd.DataFrame, threshold: float = 0.6) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=_x(df), y=df["anomaly_score"], mode="lines",
        line=dict(color=C["amber"], width=2), name="score"))
    fig.add_hline(y=threshold, line=dict(color=C["red"], dash="dash", width=1))
    fig.update_layout(**_LAYOUT)
    fig.update_yaxes(range=[0, 1])
    return fig


def forecast_band_chart(df: pd.DataFrame) -> go.Figure:
    x = _x(df)
    fig = go.Figure()
    # confidence band
    fig.add_trace(go.Scatter(x=x, y=df["upper"], mode="lines",
                             line=dict(width=0), showlegend=False,
                             hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=df["lower"], mode="lines",
                             line=dict(width=0), fill="tonexty",
                             fillcolor="rgba(59,130,246,0.13)",
                             showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=df["forecast"], mode="lines",
                             line=dict(color=C["blue"], dash="dash", width=1.6),
                             name="Forecast"))
    fig.add_trace(go.Scatter(x=x, y=df["plays"], mode="lines",
                             line=dict(color=C["accent"], width=2),
                             name="Observed"))
    layout = dict(_LAYOUT)
    layout["showlegend"] = True
    layout["legend"] = dict(orientation="h", yanchor="bottom", y=1.0,
                            xanchor="right", x=1.0)
    fig.update_layout(**layout)
    return fig


def metric_line(df: pd.DataFrame, col: str, color: str = C["purple"]) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=_x(df), y=df[col], mode="lines",
                             line=dict(color=color, width=2), name=col))
    fig.update_layout(**_LAYOUT)
    return fig
