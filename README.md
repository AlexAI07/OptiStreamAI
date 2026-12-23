# OptiStreamAI (Python)

**ML-based data prediction and anomaly detection tool.**

OptiStreamAI recognizes patterns in historical data, predicts how that data
will look in the future, and validates new data against the predicted trend
when it arrives. When deviations exceed the predicted threshold, it flags a
data anomaly.

It works on time-based data from any field, such as events, transactions,
traffic or sensor readings.

## Try it on your own data

You need Python 3.10+ and a CSV with one time column and one numeric column.

```bash
git clone https://github.com/AlexAI07/OptiStreamAI
cd OptiStreamAI
python -m venv .venv
# Windows:        .venv\Scripts\activate
# macOS / Linux:  source .venv/bin/activate
pip install -r requirements.txt

# 1. Check that it runs, using the included sample (synthetic, one known drop)
python -m optistreamai.check_csv examples/sample_hourly.csv --time timestamp --value events

# 2. Run it on your file, using your own column names
python -m optistreamai.check_csv your_data.csv --time date --value orders --split 2026-12-01
```

Everything before `--split` is history that the model learns from. Everything
from that date on is treated as new data and compared with the prediction, one
day at a time. The command prints the anomalies and saves two files in
`results/`: `chart.html` (open it in a browser) and `validated.csv`.

- **Interval:** daily, hourly, or any shorter interval that divides a day evenly.
- **History:** about 28 days for daily data, 14 days for shorter intervals.
  Leave known problems out of the history, because the model learns from it.
- **Too many or too few flags:** change `--confidence` (default 0.99) or
  `--persist` (consecutive points needed to flag).
- **Privacy:** everything runs on your computer. No data is sent anywhere.

Limits to know about: it replays a file rather than connecting to a live
source, it checks one series at a time, it does not know about holidays or
growth trends, and some false alarms are normal. It predicts poorly when
values are very low or irregular. In our
[tests on real public data](docs/preregistration/2026-12-02_injected_faults_on_nab_RESULTS.md),
the underlying method did not outperform standard methods.

Feedback is welcome in
[Issues](https://github.com/AlexAI07/OptiStreamAI/issues): did the predicted
trend look right, were the flagged anomalies real, and what did it miss?
Please do not post confidential data.

## Demo dashboard

The repository also includes a Streamlit dashboard that shows a full workflow
on **generated video-streaming telemetry**, one example use:

> validation -> ARIMA forecasting + IsolationForest scoring -> incident
> correlation -> root-cause / remediation -> feedback

It uses **statsmodels (ARIMA)** and **scikit-learn (IsolationForest)**, so
detection is computed, not mocked. A React/TypeScript sibling is in
[OptiStreamAI-ts](https://github.com/AlexAI07/OptiStreamAI-ts). To start it, see
[Start the dashboard](#start-the-dashboard).

## For researchers

OptiStreamAI is open source under the Apache License 2.0. The repository
includes a reproducible research benchmark:

- `optistreamai/trend.py`: the day-ahead trend detector (learn the expected
  trend from history, compare new data with it, flag sustained gaps).
- `optistreamai/bench/faultgen.py`: a labeled synthetic dataset generator
  that injects drops, gradual leaks, duplicates, delays, stuck values and
  gaps.
- `optistreamai/bench/run.py`: a like-for-like comparison against standard
  baselines with an equal false alarm budget.

```bash
python -m optistreamai.bench.run --seed 1 --out results
```

Protocol, metrics, reference results and suggested student projects are in
[docs/BENCHMARK.md](docs/BENCHMARK.md). The generated dataset is synthetic. The
NAB commands below use real public series.

## Start the dashboard

After the install steps above:

```bash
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
├─ examples/                  Sample CSV (synthetic)
├─ optistreamai/              Engine (pure Python, no UI)
│  ├─ check_csv.py            Check your own CSV
│  ├─ trend.py                Day-ahead trend detector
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
| `python -m optistreamai.check_csv FILE --time COL --value COL` | Find anomalies in your own CSV. |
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

## Current limitations of the dashboard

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
