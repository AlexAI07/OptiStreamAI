"""Capture the OptiStreamAI screenshot set from the running Streamlit app,
matching the set produced for the TypeScript app (10 desktop + 5 mobile).

Requires the app running at http://localhost:8501 and Playwright installed.
Uses system Chrome (channel="chrome") so no browser download is needed.

Run: python scripts/shots.py
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"
BASE = "http://localhost:8501"

# url_path (from app.py st.navigation) -> page heading text
PAGES = {
    "": "Data Quality Health",          # default page
    "ingestion": "Ingestion Monitoring",
    "anomaly": "Anomaly Detection Console",
    "incidents": "Incident Correlation Center",
    "feedback": "Feedback Loop",
}

from playwright.sync_api import sync_playwright  # noqa: E402

results = []


def launch(p):
    for kw in ({"channel": "chrome"},
               {"executable_path": r"C:\Program Files\Google\Chrome\Application\chrome.exe"},
               {}):
        try:
            return p.chromium.launch(headless=True, args=["--no-sandbox"], **kw)
        except Exception as e:
            print("  launch fallback:", e)
    raise RuntimeError("could not launch Chrome")


def goto(page, path, heading):
    url = BASE if not path else f"{BASE}/{path}"
    page.goto(url, wait_until="domcontentloaded")
    page.get_by_text(heading, exact=False).first.wait_for(timeout=45000)
    try:
        page.wait_for_selector('[data-testid="stMetric"]', timeout=20000)
    except Exception:
        pass
    try:  # charts (not present on every page)
        page.wait_for_selector(".js-plotly-plot", timeout=8000)
    except Exception:
        pass
    page.wait_for_timeout(4500)


def shot(page, sub, name, viewport, desc, legacy=None):
    path = OUT / sub / name
    path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(path), full_page=True)
    if legacy:
        shutil.copy(str(path), str(OUT / legacy))
    results.append((f"{sub}/{name}", viewport, desc))
    print("  OK", f"{sub}/{name}")


def click_text(page, text):
    try:
        page.get_by_text(text, exact=True).first.click(timeout=8000)
        page.wait_for_timeout(3500)
        return True
    except Exception as e:
        print("    (skip click", repr(text), "-", e, ")")
        return False


def desktop(browser):
    ctx = browser.new_context(viewport={"width": 1600, "height": 900},
                              device_scale_factor=2)
    page = ctx.new_page()

    goto(page, "", PAGES[""])
    shot(page, "desktop", "01-dashboard.png", "1600x900",
         "Dashboard, default filters", legacy="dashboard.png")

    # filter change: Date Range -> 1h
    click_text(page, "1h")
    shot(page, "desktop", "02-dashboard-filtered.png", "1600x900",
         "Dashboard after a filter change (Date Range = 1h)")

    goto(page, "ingestion", PAGES["ingestion"])
    shot(page, "desktop", "03-ingestion.png", "1600x900",
         "Ingestion monitoring: stream health + live log", legacy="ingestion.png")

    goto(page, "anomaly", PAGES["anomaly"])
    shot(page, "desktop", "04-anomaly-detection-overview.png", "1600x900",
         "Anomaly Detection: score chart + table + detail panel", legacy="anomaly.png")
    # selected anomaly: try selecting a different row in the grid
    select_grid_row(page, 2)
    shot(page, "desktop", "05-anomaly-detection-selected-anomaly.png", "1600x900",
         "Anomaly Detection with a selected anomaly (root cause + feature contributions)")
    # forecast tab
    click_text(page, "ARIMA Forecast")
    shot(page, "desktop", "06-anomaly-detection-forecast-tab.png", "1600x900",
         "Anomaly Detection: ARIMA forecast vs observed with confidence band")

    goto(page, "incidents", PAGES["incidents"])
    shot(page, "desktop", "07-incidents.png", "1600x900",
         "Incident Correlation: correlation map + incidents + root cause",
         legacy="incidents.png")
    select_grid_row(page, 1)
    shot(page, "desktop", "08-incidents-selected.png", "1600x900",
         "Incident selected: root-cause / remediation panel + correlated events")

    goto(page, "feedback", PAGES["feedback"])
    shot(page, "desktop", "09-feedback.png", "1600x900",
         "Feedback loop: feedback table + lifecycle timeline", legacy="feedback.png")
    # action: schedule retrain on the (default-selected) item
    try:
        page.get_by_role("button", name="Schedule retrain").first.click(timeout=8000)
        page.wait_for_timeout(3500)
    except Exception as e:
        print("    (skip retrain -", e, ")")
    shot(page, "desktop", "10-feedback-retrain-scheduled.png", "1600x900",
         "Feedback item after Schedule retrain (status -> awaiting retrain)")
    ctx.close()


def select_grid_row(page, row_index):
    """Best-effort click on a glide-data-grid row checkbox (canvas-rendered)."""
    try:
        grid = page.locator('[data-testid="stDataFrame"]').first
        box = grid.bounding_box()
        if not box:
            return
        x = box["x"] + 16          # checkbox column
        y = box["y"] + 38 + 35 * row_index + 17  # header + rows
        page.mouse.click(x, y)
        page.wait_for_timeout(3000)
    except Exception as e:
        print("    (skip grid select -", e, ")")


def collapse_sidebar(page):
    """On narrow viewports Streamlit opens the sidebar over the content; collapse
    it so the page content is visible in the screenshot."""
    for sel in ('[data-testid="stSidebarCollapseButton"] button',
                '[data-testid="stSidebarCollapseButton"]',
                '[data-testid="stSidebar"] button[kind="header"]'):
        try:
            page.locator(sel).first.click(timeout=3000)
            page.wait_for_timeout(1500)
            return True
        except Exception:
            continue
    return False


def mobile(browser):
    ctx = browser.new_context(viewport={"width": 390, "height": 844},
                              device_scale_factor=2)
    page = ctx.new_page()
    names = {
        "": "01-dashboard-mobile.png",
        "ingestion": "02-ingestion-mobile.png",
        "anomaly": "03-anomaly-detection-mobile.png",
        "incidents": "04-incidents-mobile.png",
        "feedback": "05-feedback-mobile.png",
    }
    for path, name in names.items():
        try:
            goto(page, path, PAGES[path])
            collapse_sidebar(page)
            page.wait_for_timeout(1500)
            shot(page, "mobile", name, "390x844", f"{PAGES[path]} (mobile viewport)")
        except Exception as e:
            print("  FAIL mobile", path, e)
    ctx.close()


with sync_playwright() as p:
    browser = launch(p)
    try:
        desktop(browser)
        mobile(browser)
    finally:
        browser.close()

print(f"\nCaptured {len(results)} screenshots into docs/screenshots/")
for f, v, d in results:
    print(" -", f, f"({v})", "-", d)
sys.exit(0)
