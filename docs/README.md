# OptiStreamAI (Python) Documentation

Developer and user documentation for the Python/Streamlit implementation. Start
with the [project README](../README.md), then use the guides below.

## Table of contents

| Guide | For | Covers |
| --- | --- | --- |
| [INSTALLATION.md](INSTALLATION.md) | Everyone | Python/venv setup, install, run, common fixes |
| [USAGE.md](USAGE.md) | QA / Data / Ops | Navigating modules, filters, KPIs, investigation workflow (with screenshots) |
| [CONFIGURATION.md](CONFIGURATION.md) | Engineers | Environment variables and every tunable constant |
| [CONNECTING_SOURCES.md](CONNECTING_SOURCES.md) | Engineers | Real BigQuery / Pub/Sub / raw-event connectors and how to enable them |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Engineers | System design and data flow, Mermaid diagrams |
| [TECH_STACK.md](TECH_STACK.md) | Engineers / Stakeholders | Libraries used and why |
| [API_AND_DATA_MODEL.md](API_AND_DATA_MODEL.md) | Engineers | Dataclasses, schemas, and the engine's public functions |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | Everyone | Install/runtime/build problems and fixes |
| [BENCHMARK.md](BENCHMARK.md) | Researchers / Students | Labeled fault dataset, benchmark protocol, baselines, reference results |
| [EXTENDING_OPTISTREAMAI.md](EXTENDING_OPTISTREAMAI.md) | Engineers | Add streams, rules, detectors, connectors, notifications |

## Screenshots

Captured from the running app with `scripts/shots.py`. The full set (10 desktop
page/workflow shots + 5 mobile shots) and a complete index are in
[SCREENSHOTS.md](SCREENSHOTS.md); images are under
[`screenshots/desktop/`](screenshots/desktop/) and
[`screenshots/mobile/`](screenshots/mobile/). The five module images used inline
in [USAGE.md](USAGE.md) (`screenshots/dashboard.png`, etc.) are also refreshed by
the same script.

## Validation scripts

| Script | Checks |
| --- | --- |
| `python scripts/smoke.py` | Engine end to end (real ARIMA + IsolationForest). |
| `python scripts/validate_app.py` | Headless run of all five Streamlit views (AppTest). |
| `python scripts/test_connectors.py` | Connector mapping (raw-event + BigQuery + Pub/Sub parsing), offline. |
| `python scripts/shots.py` | Re-capture the screenshots above (needs the app running). |
