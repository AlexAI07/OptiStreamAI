"""Headless validation of the Streamlit app using AppTest.

Runs app.py (default Dashboard page) and each view, asserting no exception is
raised during script execution. Run: python scripts/validate_app.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from streamlit.testing.v1 import AppTest  # noqa: E402

problems = 0


def report(label: str, at: AppTest):
    global problems
    excs = list(at.exception)
    if excs:
        problems += 1
        print(f"  FAIL {label}: {len(excs)} exception(s)")
        for e in excs:
            print("       ", getattr(e, "value", e))
    else:
        print(f"  OK   {label}")


# 1) full app, default page (Dashboard)
at = AppTest.from_file(str(ROOT / "app.py"))
at.run(timeout=180)
report("app.py (Dashboard)", at)

# 2) each view in isolation via a generated script string
VIEW_SCRIPT = """
import sys
sys.path.insert(0, r"{root}")
from ui import state
state.init_state()
from views import {mod}
{mod}.render()
"""

for mod in ("ingestion", "anomaly_detection", "incidents", "feedback"):
    at = AppTest.from_string(VIEW_SCRIPT.format(root=str(ROOT), mod=mod))
    at.run(timeout=180)
    report(f"views/{mod}", at)

print("\nALL APP CHECKS PASSED" if problems == 0
      else f"\n{problems} APP CHECK(S) FAILED")
sys.exit(1 if problems else 0)
