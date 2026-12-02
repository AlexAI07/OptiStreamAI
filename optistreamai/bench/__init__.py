"""Research benchmark for OptiStreamAI.

Three parts, each usable on its own:

- ``faultgen``: reproducible generator of labeled synthetic streaming KPI
  series with injected data faults (drops, gradual leaks, duplicates,
  delays, stuck values, gaps).
- ``detectors``: the OptiStreamAI day-ahead trend detector and standard
  baselines behind one common interface.
- ``metrics`` and ``run``: point and event level scoring and a CLI that
  writes a results table.
"""
