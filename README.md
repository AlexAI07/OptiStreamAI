# OptiStreamAI (Python)

An AI/ML data-quality, anomaly-detection, and incident-correlation system for
video-streaming telemetry, built in **Python** with **statsmodels (ARIMA)**,
**scikit-learn (IsolationForest)**, **pandas**, and a **Streamlit** UI.

It monitors events such as plays, errors, buffering, latency, ad beacons,
ingestion lag, and data-quality issues, and runs the full workflow end to end:

> streaming-domain validation -> ARIMA forecasting + IsolationForest scoring ->
> business KPI context -> incident correlation -> root-cause / remediation ->
> QA feedback -> rule/model improvement

This is a Python implementation of the OptiStreamAI system. (A React/TypeScript
sibling exists in a separate repository.) The analytics engine uses the real
libraries the platform is designed around, so detection is computed, not mocked.

## For researchers

OptiStreamAI is open source under the Apache License 2.0. The repository
includes a reproducible research benchmark:

- `optistreamai/trend.py`: the day-ahead trend detector (learn the expected
  KPI trend from history, compare live data with it, flag sustained gaps).
- `optistreamai/bench/faultgen.py`: a labeled synthetic dataset generator
  that injects drops, gradual leaks, duplicates, delays, stuck values and
  gaps.
- `optistreamai/bench/run.py`: a like-for-like comparison against standard
  baselines with an equal false alarm budget.

```bash
python -m optistreamai.bench.run --seed 1 --out results
```

Protocol, metrics, reference results and suggested student projects are in
[docs/BENCHMARK.md](docs/BENCHMARK.md). All data is synthetic.

## Quick start

```bash
python -m venv .venv
# Windows:        .venv\Scripts\activate
# macOS / Linux:  source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Streamlit opens <http://localhost:8501>. Requires Python 3.10+ (built and
verified on Python 3.12).

## Modules

The top navigation (sidebar) maps to the five modules; the sidebar filter rail
(Date Range, Platform, Region, Stream Type) applies to every view.

| Module | What it shows |
| --- | --- |
| **Dashboard** | Valid/rejected events, anomaly rate, data latency, active streams; data-quality score chart; per-stream health; recent data-issues table. |
| **Ingestion** | Active streams, avg throughput, avg lag, error rate; throughput chart; per-stream health table; live ingestion log. |
| **Anomaly Detection** | Anomaly counts, critical count, model confidence, streams affected; anomaly-score chart and ARIMA forecast/confidence-band chart; anomaly table; root-cause detail with feature contributions. |
| **Incidents** | Open incidents, critical count, avg duration, MTTR; correlation map across pipeline layers; correlated-events table; root-cause / remediation panel. |
| **Feedback** | Open reviews, awaiting retrain, model updates, closed loops; lifecycle timeline; feedback table; Schedule retrain / Update rule pack / Mark resolved actions. |

Sidebar scenario controls: **Regenerate** (new random scenario, re-runs ARIMA +
IsolationForest on fresh data), **Reset** (deterministic baseline), and a
**Live clock** auto-refresh toggle.

## How detection works (real ML)

- **ARIMA forecasting** - `optistreamai/detection.py::arima_forecast` fits a
  `statsmodels` ARIMA model on the plays KPI and returns `predicted_mean` and a
  confidence interval (`conf_int`). Points outside the band are anomaly
  candidates. If a fit fails to converge it falls back to an exponential-smoothing
  band; the active backend is shown on the Anomaly Detection page.
- **IsolationForest scoring** - `IsolationForestDetector` fits a scikit-learn
  `IsolationForest` on a six-feature matrix (plays deviation, buffer_ms,
  latency_ms, errors, ad-beacon miss, ingest lag) and converts `score_samples`
  into a 0..1 anomaly score. Per-feature contributions are derived from robust
  z-score attribution.
- **Validation** - `optistreamai/validation.py` runs a deterministic rule pack
  (missing fields, negative plays, out-of-range buffer_ms, duplicate event,
  timestamp gap/skew) over a generated raw-event batch.
- Anomalies are clustered into **incidents** by stream + time window
  (`correlation.py`), then turned into **QA feedback** with retrain decisions
  (`feedback.py`).

## Project structure

```
optistreamai-python/
├─ app.py                     Streamlit entry: nav + sidebar filters/controls
├─ requirements.txt
├─ optistreamai/              Engine (pure Python, no UI)
│  ├─ models.py               Dataclasses + literals
│  ├─ streams.py              The 5 reference streams + filter dimensions
│  ├─ anomaly_profiles.py     Per-anomaly-type knowledge base
│  ├─ generators.py           Deterministic telemetry generation (numpy/pandas)
│  ├─ validation.py           Deterministic rule pack
│  ├─ detection.py            statsmodels ARIMA + scikit-learn IsolationForest
│  ├─ correlation.py          Anomalies -> incidents
│  ├─ feedback.py             QA feedback items + lifecycle
│  ├─ metrics.py              Aggregation / filtering / formatting
│  └─ pipeline.py             Orchestrates the full dataset
├─ ui/                        Streamlit helpers (state, charts, components)
├─ views/                     Dashboard, Ingestion, Anomaly, Incidents, Feedback
└─ scripts/smoke.py          Engine smoke test (no UI)
```

## Commands

| Command | Purpose |
| --- | --- |
| `streamlit run app.py` | Start the app. |
| `python scripts/smoke.py` | Validate the engine end to end (real ARIMA + IsolationForest) and print a summary. |
| `python -m optistreamai.bench.faultgen --out data/bench` | Generate a labeled synthetic fault dataset. |
| `python -m optistreamai.bench.run --seed 1` | Run the detection benchmark. |
| `python -m optistreamai.bench.nab --nab-root NAB` | Run the benchmark on real NAB series (clone NAB first). |
| `python -m optistreamai.bench.nab_injected --nab-root NAB` | Inject fault types into real NAB series and compare detectors. |
| `python -m pytest -q tests` | Run the benchmark tests. |

## The five reference streams

US-East HVOD, EU-Live, LATAM FAST, Mobile AVOD, CTV Premium. Detected anomaly
types: CDN cache miss, ETL delay, timestamp gap, duplicate event, missing ad
beacon, buffering spike, regional outage, schema drift.

## Current limitations

- **Generated telemetry.** Data is produced deterministically in
  `optistreamai/generators.py`; there are no real source connectors (BigQuery,
  Pub/Sub, Kafka). The engine consumes plain pandas frames, so a real source can
  be substituted behind `pipeline.build_dataset`.
- **No persistence.** Scenario state and user actions (resolve, retrain) live in
  the Streamlit session and reset when the session restarts.
- **Live updates** are a session auto-refresh plus a Regenerate control rather
  than a continuous per-second tick.
- **No backend service or authentication.**

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
