"""End-to-end pipeline: generate telemetry, run real ARIMA + IsolationForest
detection, validate raw events, and assemble anomalies, issues, incidents,
feedback, and logs into a single Dataset the UI consumes.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .anomaly_profiles import ANOMALY_PROFILES
from .correlation import correlate_incidents
from .detection import IsolationForestDetector, arima_forecast
from .feedback import build_feedback
from .generators import build_feature_frames, generate_raw_events
from .models import (Anomaly, DataIssue, FeatureContribution, FeedbackItem,
                     Incident, LogEntry, severity_from_score)
from .streams import STREAMS, stream_name
from .validation import validate_batch


@dataclass
class Dataset:
    frames: dict[str, pd.DataFrame]
    anomalies: list[Anomaly]
    issues: list[DataIssue]
    incidents: list[Incident]
    feedback: list[FeedbackItem]
    logs: list[LogEntry]
    raw_validation: dict
    arima_backend: str
    generated_at: int


def _infer_type(contributions: list[tuple[str, float]]) -> str:
    top = contributions[0][0] if contributions else ""
    return {
        "latency_ms": "CDN cache miss",
        "buffer_ms": "Buffering spike",
        "ingest_lag": "ETL delay",
        "ad_beacon_miss": "Missing ad beacon",
        "errors": "Schema drift",
        "plays_deviation": "Regional outage",
    }.get(top, "Duplicate event")


def _summary(typ: str, name: str, row: pd.Series, forecast_plays: float) -> str:
    if typ == "CDN cache miss":
        return f"Latency {int(row['latency_ms'])}ms with rising rebuffering on {name}."
    if typ == "ETL delay":
        return f"Ingestion lag {row['lag']}s on {name} - events arriving late to BigQuery."
    if typ == "Timestamp gap":
        return f"Plays {int(row['plays'])} vs forecast {round(forecast_plays)} - gap in the event timeline on {name}."
    if typ == "Duplicate event":
        return f"Plays {int(row['plays'])} above forecast {round(forecast_plays)} - duplicate-event inflation on {name}."
    if typ == "Missing ad beacon":
        return f"Ad beacon rate {row['ad_beacon_rate'] * 100:.1f}% on {name} - impressions firing without beacons."
    if typ == "Buffering spike":
        return f"Buffer {int(row['buffer_ms'])}ms on {name} with plays dipping below forecast."
    if typ == "Regional outage":
        return f"Plays collapsed to {int(row['plays'])} (forecast {round(forecast_plays)}) with error surge on {name}."
    if typ == "Schema drift":
        return f"Error/reject surge on {name} - {int(row['errors'])} errors/min, likely schema change."
    return f"Anomaly on {name}."


def build_dataset(now: int, seed: int = 20260614) -> Dataset:
    frames, episodes_by_stream = build_feature_frames(now, seed)

    anomalies: list[Anomaly] = []
    issues: list[DataIssue] = []
    logs: list[LogEntry] = []
    anomaly_counter = 0
    issue_counter = 0
    arima_backend = "arima"

    for stream in STREAMS:
        df = frames[stream.id]
        plays = df["plays"].to_numpy(dtype=float)

        # --- ARIMA forecast on the primary KPI (plays) ---
        fc = arima_forecast(plays)
        arima_backend = fc.backend
        df["forecast"] = np.round(fc.predicted)
        df["lower"] = np.round(fc.lower)
        df["upper"] = np.round(fc.upper)
        plays_dev = np.abs(plays - fc.predicted)

        # --- IsolationForest multivariate scoring ---
        feats = pd.DataFrame({
            "plays_deviation": plays_dev,
            "buffer_ms": df["buffer_ms"],
            "latency_ms": df["latency_ms"],
            "errors": df["errors"],
            "ad_beacon_miss": 1 - df["ad_beacon_rate"],
            "ingest_lag": df["lag"],
        })
        detector = IsolationForestDetector().fit(feats)
        scores = detector.score(feats)
        df["anomaly_score"] = np.round(scores, 3)

        # --- derived series columns ---
        events = df["events"].to_numpy(dtype=float)
        rejected = np.round(events * df["reject_rate"].to_numpy())
        df["rejected_events"] = rejected.astype(int)
        df["valid_events"] = (events - rejected).astype(int)
        df["throughput"] = np.round(events / 60, 1)
        max_err = max(df["errors"].max(), 1)
        q = (100
             - df["reject_rate"] * 100 * 6
             - df["anomaly_score"] * 30
             - (df["errors"] / max_err) * 14)
        df["quality_score"] = q.clip(38, 100).round(1)

        # --- anomaly extraction ---
        episodes = episodes_by_stream[stream.id]
        last_idx = -10
        for i in range(len(df)):
            row = df.iloc[i]
            out_of_band = plays[i] < fc.lower[i] or plays[i] > fc.upper[i]
            is_anom = (scores[i] >= 0.55 or out_of_band) and (i - last_idx >= 4)
            if not is_anom:
                continue
            last_idx = i
            ep = next((e for e in episodes if e.start <= i <= e.end), None)
            contribs = detector.contributions(feats.iloc[i])
            typ = ep.type if ep else _infer_type(contribs)
            profile = ANOMALY_PROFILES[typ]
            score = max(float(scores[i]), 0.64 if out_of_band else 0.0)
            anomaly_counter += 1
            metric = profile.metric
            observed = float(row[metric]) if metric in df.columns else float(row["plays"])
            if metric == "plays":
                expected = round(float(fc.predicted[i]))
            elif metric == "ad_beacon_rate":
                observed = round(float(row["ad_beacon_rate"]) * 100, 1)
                expected = round(float(df["ad_beacon_rate"].median()) * 100, 1)
            else:
                expected = round(float(df[metric].median())) if metric in df.columns else 0
            anomalies.append(Anomaly(
                id=f"ANM-{anomaly_counter:04d}",
                ts=int(row["ts"]),
                stream_id=stream.id,
                type=typ,
                model=profile.model,
                score=round(score, 3),
                severity=severity_from_score(score),
                status="open",
                summary=_summary(typ, stream.name, row, float(fc.predicted[i])),
                root_cause_hypothesis=profile.root_cause,
                feature_contributions=[
                    FeatureContribution(f, round(c, 3)) for f, c in contribs[:5]
                ],
                metric=metric,
                observed=observed,
                expected=expected,
                lower=round(float(fc.lower[i])),
                upper=round(float(fc.upper[i])),
            ))
            issue_counter += 1
            issues.append(DataIssue(
                id=f"ISS-{issue_counter:04d}", ts=int(row["ts"]),
                severity=severity_from_score(score), issue_type=typ,
                stream_id=stream.id, root_cause=profile.root_cause,
                status="open", source="anomaly",
            ))

        # keep only the public series columns + reject_rate dropped
        frames[stream.id] = df

    # --- deterministic validation over a raw-event batch ---
    raw = generate_raw_events(now, seed + 7)
    vres = validate_batch(raw)
    for f in vres.failures[:24]:
        issue_counter += 1
        issues.append(DataIssue(
            id=f"ISS-{issue_counter:04d}", ts=f.ts, severity=f.severity,
            issue_type=f.issue_type, stream_id=f.stream_id,
            root_cause=f.reason, status="open", source="validation",
        ))

    anomalies.sort(key=lambda a: a.ts, reverse=True)
    issues.sort(key=lambda i: i.ts, reverse=True)

    # --- logs ---
    log_c = 0
    for a in anomalies[:16]:
        log_c += 1
        logs.append(LogEntry(
            id=f"log-{log_c}", ts=a.ts,
            level="CRIT" if a.severity == "critical" else "WARN",
            stream_id=a.stream_id,
            message=f"{a.type} detected ({a.model}, score {a.score:.2f}) - {a.id}",
        ))
    for stream in STREAMS:
        tail = frames[stream.id].tail(6)
        for _, p in tail.iterrows():
            log_c += 1
            logs.append(LogEntry(
                id=f"log-{log_c}", ts=int(p["ts"]),
                level="OK" if p["quality_score"] > 92 else "INFO",
                stream_id=stream.id,
                message=f"ingest ok - {p['throughput']:.0f} ev/s, lag {p['lag']}s, dq {p['quality_score']}",
            ))
    logs.sort(key=lambda l: l.ts, reverse=True)

    # --- correlation + feedback ---
    incidents, anomaly_to_incident = correlate_incidents(anomalies, now)
    for a in anomalies:
        a.incident_id = anomaly_to_incident.get(a.id)
    feedback = build_feedback(incidents, {a.id: a for a in anomalies})

    raw_validation = {
        "total": vres.total, "valid": vres.valid, "rejected": vres.rejected,
    }
    return Dataset(frames, anomalies, issues, incidents, feedback, logs,
                   raw_validation, arima_backend, now)
