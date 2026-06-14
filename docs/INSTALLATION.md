# Installation Guide

The app is a Python/Streamlit project. The base install has no external service
dependency and runs on generated telemetry. Real data-source connectors
(BigQuery, Pub/Sub) are optional extras.

## Prerequisites

- **Python 3.10 or newer.** Built and verified on **Python 3.12.10**.
- **pip** and the `venv` module (bundled with Python).
- A modern browser (Streamlit opens one automatically).
- Git (only if cloning from a remote).

Check:

```bash
python --version
```

## Get the project

```bash
git clone https://github.com/AlexAI07/OptiStreamAI-python.git
cd OptiStreamAI-python
```

Or open the existing folder locally.

## Create a virtual environment and install

```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Windows (cmd):
.venv\Scripts\activate.bat
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

`requirements.txt` pins: streamlit, pandas, numpy, statsmodels, scikit-learn,
plotly, streamlit-autorefresh.

### Optional: real connector dependencies

Only needed if you will connect BigQuery or Pub/Sub:

```bash
pip install -r requirements-connectors.txt   # google-cloud-bigquery, google-cloud-pubsub, db-dtypes
```

## Run the app

```bash
streamlit run app.py
```

Streamlit opens <http://localhost:8501>. The first load runs the ARIMA fits and
IsolationForest scoring (a few seconds); results are cached per minute, so
navigation is fast afterward.

Change the port:

```bash
streamlit run app.py --server.port 8502
```

## Configure environment variables (optional)

By default the app uses generated data and needs no configuration. To point it at
a real source, set environment variables before launching (see
[CONFIGURATION.md](CONFIGURATION.md) and [CONNECTING_SOURCES.md](CONNECTING_SOURCES.md)).
If a configured source is unreachable, the app logs a warning and falls back to
generated data.

## Validate the install

```bash
python scripts/smoke.py            # engine: ARIMA + IsolationForest end to end
python scripts/validate_app.py     # headless run of all five views (AppTest)
python scripts/test_connectors.py  # connector mapping, offline (no GCP)
```

Each prints a PASS summary and exits non-zero on failure.

## Common installation errors and fixes

| Symptom | Cause | Fix |
| --- | --- | --- |
| `python` opens the Microsoft Store (Windows) | The store alias, not a real Python | Install Python 3.10+ from python.org or winget; reopen the shell. |
| `cannot be loaded because running scripts is disabled` (PowerShell) | Execution policy blocks venv activate | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or use `.venv\Scripts\python.exe` directly. |
| `ModuleNotFoundError: streamlit` | venv not activated, or install skipped | Activate the venv and `pip install -r requirements.txt`. |
| Long compile of numpy/scipy on install | Building from source on an unsupported Python | Use Python 3.10-3.12 (wheels available); upgrade pip: `pip install -U pip`. |
| `ModuleNotFoundError: google.cloud` when using a connector | Connector extras not installed | `pip install -r requirements-connectors.txt`. |
| Port 8501 in use | Another Streamlit instance | `streamlit run app.py --server.port 8502`. |

More runtime issues are in [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
