"""Day-ahead trend detection (the core OptiStreamAI method).

Idea: learn from history what a KPI should look like, forecast its expected
trend for the next day, then compare live values with that trend. When the
gap stays beyond an acceptable threshold, record a data anomaly and route it
to the incident team.

Model: a regression of log(1 + KPI) on Fourier terms for the daily shape, a
weekend indicator and weekend-specific daily terms, with ARMA(1,1) errors
(statsmodels SARIMAX). Working in logs makes the seasonal and weekend
effects multiplicative, which matches how audience KPIs behave. The model is fitted once on clean
history. At the start of each day the model state is updated with all data
observed so far (no refit) and the full day is forecast in one shot. This
day-ahead forecast does not adapt to the live values during the day, which
is what lets it catch gradual leaks and long level shifts that a
one-step-ahead model absorbs.

The score at each point is the relative deviation |actual - expected| /
expected. ``flag()`` applies a threshold (default 10 percent) and a
persistence rule (default 3 consecutive points) before raising an anomaly.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np

warnings.filterwarnings("ignore")


def fourier_terms(idx: np.ndarray, period: int, k: int) -> np.ndarray:
    cols = []
    for j in range(1, k + 1):
        w = 2 * np.pi * j * idx / period
        cols += [np.sin(w), np.cos(w)]
    return np.column_stack(cols)


@dataclass
class TrendConfig:
    period_day: int = 288     # points per day (5-minute data)
    k_day: int = 6            # Fourier pairs for the daily shape
    k_weekend: int = 2        # extra daily Fourier pairs active on weekends
    weekend_days: tuple = (5, 6)  # Saturday and Sunday (0 = Monday)
    offset: int = 0           # points from Monday 00:00 to the first data point
    order: tuple = (1, 0, 1)  # ARMA error order
    threshold: float = 0.10   # relative deviation that counts as a breach
    persist: int = 3          # consecutive breaches needed to raise a flag


class DayAheadTrend:
    """Fit on history, then forecast each day ahead and score deviations."""

    def __init__(self, cfg: TrendConfig | None = None):
        self.cfg = cfg or TrendConfig()
        self._res = None
        self._n_fit = 0
        self._use_weekend = True

    def _exog(self, start: int, n: int) -> np.ndarray:
        c = self.cfg
        idx = np.arange(start, start + n) + c.offset
        parts = [fourier_terms(idx, c.period_day, c.k_day)]
        if not self._use_weekend:
            return np.column_stack(parts)
        weekend = np.isin((idx // c.period_day) % 7, c.weekend_days).astype(float)
        parts.append(weekend[:, None])
        if c.k_weekend:
            parts.append(fourier_terms(idx, c.period_day, c.k_weekend) * weekend[:, None])
        return np.column_stack(parts)

    def fit(self, history: np.ndarray) -> "DayAheadTrend":
        from statsmodels.tsa.statespace.sarimax import SARIMAX

        y = np.log1p(np.clip(np.asarray(history, dtype=float), 0, None))
        self._n_fit = len(y)
        # weekend terms need both weekday and weekend days in the history
        c = self.cfg
        days = (np.arange(len(y)) + c.offset) // c.period_day % 7
        is_we = np.isin(days, c.weekend_days)
        self._use_weekend = bool(is_we.any() and (~is_we).any())
        model = SARIMAX(y, exog=self._exog(0, len(y)), order=self.cfg.order,
                        trend="c")
        self._res = model.fit(disp=False, maxiter=200)
        return self

    def expected(self, live: np.ndarray) -> np.ndarray:
        """Day-ahead expected values for ``live``, which follows the history.

        For each day of ``live`` the forecast uses only data observed before
        that day started.
        """
        assert self._res is not None, "call fit() first"
        live = np.log1p(np.clip(np.asarray(live, dtype=float), 0, None))
        day = self.cfg.period_day
        out = np.empty(len(live))
        res = self._res
        pos = self._n_fit
        for s in range(0, len(live), day):
            n = min(day, len(live) - s)
            fc = res.forecast(steps=n, exog=self._exog(pos, n))
            out[s:s + n] = np.asarray(fc, dtype=float)
            # update the state with the day just observed (no refit)
            res = res.append(live[s:s + n], exog=self._exog(pos, n), refit=False)
            pos += n
        return np.clip(np.expm1(out), 1e-9, None)

    def score(self, live: np.ndarray) -> np.ndarray:
        exp = self.expected(live)
        return np.abs(np.asarray(live, dtype=float) - exp) / exp

    def flag(self, live: np.ndarray) -> np.ndarray:
        breach = self.score(live) > self.cfg.threshold
        return persist(breach, self.cfg.persist)


def persist(breach: np.ndarray, k: int) -> np.ndarray:
    """Keep a breach only once it is part of a run of at least k points.
    Points are flagged from the k-th consecutive breach onward (causal)."""
    out = np.zeros(len(breach), dtype=bool)
    run = 0
    for i, b in enumerate(breach):
        run = run + 1 if b else 0
        if run >= k:
            out[i] = True
    return out
