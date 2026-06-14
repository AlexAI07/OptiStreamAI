# Architecture Guide

OptiStreamAI (Python) is a **Streamlit single-process app**: a pure-Python
analytics engine plus a Streamlit UI. There is no separate backend service. The
engine is source-agnostic, so generated data or a real connector feed the same
detection -> correlation -> feedback flow.

## High-level architecture

```mermaid
flowchart TB
  subgraph engine["optistreamai/ (pure-Python engine)"]
    gen["generators.py (telemetry)"]
    conn["connectors/ (BigQuery / Pub-Sub / raw)"]
    val["validation.py (rule pack)"]
    det["detection.py (statsmodels ARIMA + sklearn IsolationForest)"]
    pipe["pipeline.py (analyze_frames / build_dataset)"]
    cor["correlation.py"]
    fb["feedback.py"]
    met["metrics.py"]
  end

  subgraph ui["ui/ + views/ (Streamlit)"]
    state["state.py (cached dataset, filters, actions)"]
    charts["charts.py (Plotly)"]
    comp["components.py"]
    views["dashboard / ingestion / anomaly / incidents / feedback"]
  end

  gen --> pipe
  conn --> pipe
  val --> pipe
  det --> pipe
  pipe --> cor --> fb
  pipe --> state
  met --> views
  state --> views
  charts --> views
  comp --> views
  app["app.py (st.navigation + sidebar filters)"] --> views
```

## UI architecture

- **Entry:** `app.py` calls `st.set_page_config`, builds `st.navigation` with five
  `st.Page`s (each needs a unique `url_path`), and renders the sidebar (brand,
  scenario controls, filter rail). `nav.run()` dispatches to the selected view.
- **State:** `ui/state.py` exposes `current_dataset()` (cached on
  `(seed, minute, source)`), `get_filters()`, override maps for user actions, and
  action helpers. Streamlit reruns top-to-bottom on every interaction; user
  actions persist in `st.session_state` override maps and are applied at render
  by `anomalies_view` / `incidents_view` / `feedback_view` / `issues_view`.
- **Views:** `views/*.py` read the dataset, apply filters via `metrics.py`, and
  render KPIs (`st.metric`), Plotly charts, and selectable `st.dataframe` tables.

## Data flow

```mermaid
flowchart LR
  A["feature frames (generated or connector)"] --> B["arima_forecast() per stream"]
  A --> C["IsolationForestDetector.fit/score"]
  B --> D["forecast / lower / upper + out-of-band check"]
  C --> E["anomaly_score + contributions"]
  D --> F["Anomaly[]"]
  E --> F
  R["raw events"] --> V["validate_batch()"] --> G["DataIssue[] (validation)"]
  F --> G2["DataIssue[] (anomaly)"]
  F --> H["correlate_incidents()"] --> I["Incident[]"]
  I --> J["build_feedback()"] --> K["FeedbackItem[]"]
  A --> M["derived series (valid/rejected, throughput, quality_score)"]
  M --> UI["Dashboard / Ingestion / Anomaly"]
  F --> UI2["Anomaly Detection"]
  I --> UI3["Incidents"]
  K --> UI4["Feedback"]
```

`pipeline.analyze_frames` is the single function that does all of this; it accepts
frames from `generators.build_feature_frames` (mock) or from the connectors.

## Validation pipeline

`optistreamai/validation.py`: `validate_batch` runs the rule pack (missing field,
negative plays, out-of-range buffer_ms, duplicate event, timestamp gap/skew) in
order over a raw-event batch, tracking duplicates and per-stream gaps. Failures
become `DataIssue`s with source `validation`.

## Anomaly detection pipeline

`optistreamai/detection.py`:

- **ARIMA (statsmodels):** `arima_forecast` fits `ARIMA(plays, order=(2,1,2))` and
  returns `predicted_mean` and `conf_int(alpha=0.05)`. Out-of-band points are
  anomaly candidates. An exponential-smoothing band is the fallback if the fit
  fails; the active backend is reported on the Anomaly Detection page.
- **IsolationForest (scikit-learn):** `IsolationForestDetector` fits on the
  six-feature matrix and converts `score_samples` to a 0..1 score; contributions
  are positive robust z-scores. Type is taken from a planted episode (mock) or
  inferred from the dominant feature; metadata comes from `anomaly_profiles.py`.

## Incident correlation

```mermaid
flowchart TB
  A["Anomaly[]"] --> B["group by stream_id"]
  B --> C["cluster within WINDOW (22 min)"]
  C --> D["dominant anomaly -> severity, type"]
  D --> E["union layers + always ML Model"]
  D --> F["status from latest-anomaly age"]
  D --> G["deterministic id INC-hash(stream+opened_at)"]
  E --> H["Incident"]; F --> H; G --> H
```

## Feedback / model-improvement loop

```mermaid
flowchart LR
  I["Incident"] --> F["build_feedback()"]
  F --> R{"dominant type in RETRAIN_TYPES?"}
  R -- yes --> M["model_update_required = true"]
  R -- no --> N["rule thresholds confirmed"]
  M --> T["timeline + status"]; N --> T
  T --> U["Feedback view"]
  U -->|Schedule retrain| O["session override -> awaiting-retrain"]
  U -->|Update rule pack| O2["session override -> rule-updated"]
  U -->|Mark resolved| O3["session override -> closed + incident resolved"]
```

## Screenshots

Rendered captures of each module are in `docs/screenshots/`
(`dashboard.png`, `ingestion.png`, `anomaly.png`, `incidents.png`,
`feedback.png`), produced by `scripts/shots.py`.

## Design properties

- **Source-agnostic engine.** `analyze_frames` works on any feature frames, so the
  same detectors serve generated data and real connectors.
- **Pure functions.** Engine modules have no UI/IO and are tested by
  `scripts/smoke.py` and `scripts/test_connectors.py`.
- **Deterministic baseline.** A fixed seed makes the default scenario reproducible;
  "Regenerate" uses a random seed.
- **No persistence.** User actions live in the Streamlit session.
