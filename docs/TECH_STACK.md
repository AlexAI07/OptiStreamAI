# Technical Stack Guide

Versions are the pinned values in `requirements.txt` (verified on Python 3.12.10).

## Overview

| Area | Choice | Version |
| --- | --- | --- |
| Language | Python | 3.10+ (verified 3.12) |
| UI | Streamlit | 1.39.0 |
| Data | pandas | 2.2.3 |
| Numerics | numpy | 2.1.3 |
| Time-series model | statsmodels (ARIMA) | 0.14.4 |
| Anomaly model | scikit-learn (IsolationForest) | 1.5.2 |
| Charts | Plotly | 5.24.1 |
| Auto-refresh | streamlit-autorefresh | 1.0.1 |
| Connectors (optional) | google-cloud-bigquery, google-cloud-pubsub, db-dtypes | see requirements-connectors.txt |

No web framework, database, ORM, or component library. State is Streamlit session
state; there is no separate backend.

## Why each technology

- **Streamlit** - turns the Python analytics engine into an interactive multi-page
  dashboard with minimal UI code; `st.navigation` provides the module nav,
  `st.dataframe` gives selectable tables, `st.metric` the KPI cards.
- **statsmodels** - provides a real **ARIMA** implementation
  (`predicted_mean` + `conf_int`), matching the platform's forecasting design.
- **scikit-learn** - provides a real **IsolationForest** for multivariate anomaly
  scoring.
- **pandas / numpy** - feature frames, aggregation, and the deterministic
  generator.
- **Plotly** - interactive charts including the forecast confidence band
  (fill-between) and threshold lines.
- **google-cloud-bigquery / google-cloud-pubsub** - optional, lazily imported, for
  the real connectors.

## Module map

- Engine (`optistreamai/`): `models`, `streams`, `anomaly_profiles`, `generators`,
  `validation`, `detection`, `correlation`, `feedback`, `metrics`, `pipeline`,
  and `connectors/` (`base`, `bigquery`, `pubsub`).
- UI (`ui/`): `state` (cached dataset + filters + actions), `charts` (Plotly),
  `components` (KPI rows, badges, table frames).
- Views (`views/`): `dashboard`, `ingestion`, `anomaly_detection`, `incidents`,
  `feedback`. Entry: `app.py`.

## State management

Streamlit reruns the script on every interaction. `ui/state.py` centralizes:

- `get_dataset` cached with `@st.cache_data` on `(seed, minute, source)` so the
  ARIMA fits and IsolationForest scoring run once per scenario-minute.
- Override maps in `st.session_state` (anomaly/incident/feedback/issue status)
  that persist across reruns and are applied at render.
- Scenario seed (Regenerate uses a random seed; Reset restores the baseline).

## Build and tooling

There is no compiler/bundler (Python). Quality checks are scripts, not a test
framework:

| Script | Purpose |
| --- | --- |
| `scripts/smoke.py` | Engine end to end with real ARIMA + IsolationForest. |
| `scripts/validate_app.py` | Headless run of all five views via Streamlit `AppTest`. |
| `scripts/test_connectors.py` | Connector mapping offline (raw-event, fake BigQuery, Pub/Sub parsing). |
| `scripts/shots.py` | Capture module screenshots via Playwright (system Chrome). |

`pytest` is not configured; the scripts return non-zero on failure and can be
wired into CI as-is.

## Why this stack overall

- Uses the **real** ARIMA and IsolationForest libraries the platform is designed
  around (the TypeScript sibling uses statistical surrogates).
- Single language end to end; the analytics engine is pure Python and reusable
  outside the UI (and behind real connectors).
- Zero required external services for the default experience; GCP is optional and
  isolated behind lazy imports.
