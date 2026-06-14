# Screenshots

Documentation screenshots of every OptiStreamAI (Python) page and the main
workflow states, captured with Playwright. The app is themed to match the
OptiStreamAI TypeScript app (dark operational SaaS palette, teal accent, bordered
KPI and section cards).

## How to run the app

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py            # http://localhost:8501
```

## How to capture screenshots

```bash
pip install playwright           # one time (uses system Chrome; no browser download)
# with the app running at http://localhost:8501:
python scripts/shots.py
```

- Script: `scripts/shots.py`
- Output: `docs/screenshots/desktop/` (1600px wide) and `docs/screenshots/mobile/`
  (390px wide). The five flat images used inline in `USAGE.md`
  (`dashboard.png`, `ingestion.png`, `anomaly.png`, `incidents.png`,
  `feedback.png`) are refreshed by the same run.

Navigation uses the Streamlit page URLs (`/`, `/ingestion`, `/anomaly`,
`/incidents`, `/feedback`). Workflows are exercised by changing a filter, toggling
the forecast chart, selecting a grid row, and clicking "Schedule retrain".
Captures are full-page.

## Desktop screenshots (1600px wide)

| File | Page / workflow | Viewport | Description |
| --- | --- | --- | --- |
| `desktop/01-dashboard.png` | Dashboard | 1600x900 | Default filters: DQ KPIs, data-quality score chart, stream health, recent issues. |
| `desktop/02-dashboard-filtered.png` | Dashboard (filtered) | 1600x900 | Date Range changed to 1h; chart/KPIs update. |
| `desktop/03-ingestion.png` | Ingestion Monitoring | 1600x900 | Throughput chart, per-stream health table, live ingestion log. |
| `desktop/04-anomaly-detection-overview.png` | Anomaly Detection | 1600x900 | Anomaly score chart, anomaly table, detail panel. |
| `desktop/05-anomaly-detection-selected-anomaly.png` | Anomaly Detection (selected) | 1600x900 | A selected anomaly row with root-cause hypothesis and feature contributions. |
| `desktop/06-anomaly-detection-forecast-tab.png` | Anomaly Detection (forecast) | 1600x900 | ARIMA forecast vs observed plays with the 95% confidence band. |
| `desktop/07-incidents.png` | Incident Correlation | 1600x900 | Correlation map across pipeline layers, incidents table, root-cause panel. |
| `desktop/08-incidents-selected.png` | Incident Correlation (selected) | 1600x900 | A selected incident: impacted layers, remediation, correlated events. |
| `desktop/09-feedback.png` | Feedback Loop | 1600x900 | Feedback table and lifecycle timeline. |
| `desktop/10-feedback-retrain-scheduled.png` | Feedback (action) | 1600x900 | After "Schedule retrain": the item status moves to awaiting retrain. |

## Mobile screenshots (390px wide)

| File | Page | Viewport | Description |
| --- | --- | --- | --- |
| `mobile/01-dashboard-mobile.png` | Dashboard | 390x844 | Dashboard, mobile (columns stacked, sidebar collapsed). |
| `mobile/02-ingestion-mobile.png` | Ingestion | 390x844 | Ingestion, mobile. |
| `mobile/03-anomaly-detection-mobile.png` | Anomaly Detection | 390x844 | Anomaly Detection, mobile. |
| `mobile/04-incidents-mobile.png` | Incidents | 390x844 | Incidents, mobile. |
| `mobile/05-feedback-mobile.png` | Feedback | 390x844 | Feedback, mobile. |

## Notes

- **Styling matched to the TypeScript app** via `.streamlit/config.toml` (dark
  theme + palette) and `ui/theme.py` (injected CSS for KPI cards, bordered section
  cards, buttons, sidebar, dark tables, hidden Streamlit chrome).
- **Layout differs by framework:** the TS app uses a top nav bar; Streamlit uses a
  left sidebar for navigation and filters. The visual design (colors, cards,
  typography, badges/status dots) matches; the nav structure does not.
- **Mobile is responsive:** Streamlit stacks columns and collapses the sidebar on
  narrow viewports, so the mobile shots show a usable single-column layout (the
  capture script collapses the sidebar so page content is visible).
- **Selection states** (05, 08) are produced by clicking a row in the
  Streamlit data grid; if the grid click is missed, the detail panel still shows
  the default (first) item.
- **Not captured (not implemented as distinct states):** dedicated loading and
  error screens. Data is computed on load (with a brief built-in spinner during
  the ARIMA/IsolationForest run); there is no error route. An empty state appears
  only when a filter excludes all data.
