"""Capture screenshots of each OptiStreamAI module from the running app.

Requires the app running at http://localhost:8501 and Playwright installed.
Uses the system Chrome (channel="chrome") so no browser download is needed.

Run: python scripts/shots.py
"""
from __future__ import annotations

import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

BASE = "http://localhost:8501"
PAGES = [
    ("", "Data Quality Health", "dashboard"),       # default page lives at "/"
    ("ingestion", "Ingestion Monitoring", "ingestion"),
    ("anomaly", "Anomaly Detection Console", "anomaly"),
    ("incidents", "Incident Correlation Center", "incidents"),
    ("feedback", "Feedback Loop", "feedback"),
]

from playwright.sync_api import sync_playwright  # noqa: E402


def launch(p):
    for kwargs in ({"channel": "chrome"},
                   {"executable_path": r"C:\Program Files\Google\Chrome\Application\chrome.exe"}):
        try:
            return p.chromium.launch(headless=True, args=["--no-sandbox"], **kwargs)
        except Exception as e:  # try next strategy
            print("  launch fallback:", e)
    raise RuntimeError("could not launch Chrome")


def main() -> int:
    failures = 0
    with sync_playwright() as p:
        browser = launch(p)
        page = browser.new_page(viewport={"width": 1600, "height": 1000},
                                device_scale_factor=2)
        for path, heading, name in PAGES:
            try:
                url = BASE if not path else f"{BASE}/{path}"
                page.goto(url, wait_until="domcontentloaded")
                # wait for the Streamlit-rendered heading, then settle charts
                page.get_by_text(heading, exact=False).first.wait_for(timeout=40000)
                page.wait_for_timeout(5000)
                out = OUT / f"{name}.png"
                page.screenshot(path=str(out), full_page=True)
                print(f"  OK  {name} -> {out.name}")
            except Exception as e:
                failures += 1
                print(f"  FAIL {name}: {e}")
        browser.close()
    print("\nALL SCREENSHOTS CAPTURED" if failures == 0
          else f"\n{failures} screenshot(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
