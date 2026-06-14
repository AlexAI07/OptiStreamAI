# Troubleshooting Guide

Commands assume the project root with the venv activated.

## Install / environment

**`python` opens the Microsoft Store (Windows)**
That is the Store alias, not a real interpreter. Install Python 3.10-3.12 from
python.org or `winget install Python.Python.3.12`, then reopen the shell. Use the
venv interpreter directly if needed: `.venv\Scripts\python.exe`.

**`Activate.ps1 cannot be loaded because running scripts is disabled`**
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or skip activation and call
`.venv\Scripts\python.exe -m streamlit run app.py`.

**`ModuleNotFoundError: streamlit` / `pandas`**
The venv is not active or deps are not installed:
`pip install -r requirements.txt`.

**numpy/scipy try to build from source**
You are on an unsupported Python. Use 3.10-3.12 (binary wheels exist) and upgrade
pip: `pip install -U pip`.

## Running the app

**Port already in use (`8501`)**
`streamlit run app.py --server.port 8502`.

**Blank page or spinner stuck**
First load runs ARIMA + IsolationForest (a few seconds). If it never finishes,
check the terminal for a traceback. Validate the engine independently:
`python scripts/smoke.py`.

**"Page not found" toast when opening a deep link**
The default page is served at `/`, not `/dashboard`. Use the sidebar nav, or open
`/ingestion`, `/anomaly`, `/incidents`, `/feedback` for the non-default pages.

**Charts empty**
The filtered dataset is empty. Widen the Date Range or reset filters (a narrow
filter can select a stream with no data in the window).

**No anomalies / same anomalies every load**
The default scenario is deterministic (seed `20260614`). Click **Regenerate** for
a new random scenario, or **Reset** to return to the baseline.

**Live clock not refreshing**
Ensure `streamlit-autorefresh` is installed (it is in `requirements.txt`) and the
"Live clock" box is checked. Background browser tabs may throttle timers.

## Data sources

**Source shows `mock` even though I set env vars**
Set the variables in the **same shell** before `streamlit run`, and restart the
app (Streamlit reads env at process start). Confirm `OPTISTREAM_SOURCE` is
`bigquery` or `pubsub`.

**`ModuleNotFoundError: google.cloud...`**
Install the connector extras: `pip install -r requirements-connectors.txt`.

**Source falls back to mock with a warning**
The connector raised (missing env var, bad credentials, empty/unsable query, or
unreachable service). The warning includes the error. Verify
`GOOGLE_APPLICATION_CREDENTIALS`, the table/subscription names, and IAM roles. Test
the mapping offline first: `python scripts/test_connectors.py`.

**BigQuery returns no rows / wrong shape**
The query must return `ts_ms` and `stream_id` columns. Adjust `default_query` in
`optistreamai/connectors/bigquery.py` to match your table, and make sure
`stream_id` values match `STREAMS[].id`.

## Screenshots

**`scripts/shots.py` fails to launch a browser**
It uses system Chrome via `channel="chrome"`, falling back to the default Chrome
path. Install Google Chrome, or edit the `executable_path` in `shots.py`. The app
must be running at `http://localhost:8501` first.

## Validation scripts

**`validate_app.py` reports a view exception**
The traceback names the failing view; fix it and re-run. The "missing
ScriptRunContext" lines are benign AppTest warnings, not failures.

## General

- Re-read the terminal traceback first; it names the file and line.
- A clean reinstall fixes most dependency issues: delete `.venv`, recreate it, and
  `pip install -r requirements.txt`.
- See [INSTALLATION.md](INSTALLATION.md) and [CONFIGURATION.md](CONFIGURATION.md).
