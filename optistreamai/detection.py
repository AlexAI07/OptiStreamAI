"""Anomaly detection: real ARIMA forecasting (statsmodels) + IsolationForest
multivariate scoring (scikit-learn).

  - arima_forecast(): fits statsmodels ARIMA on a KPI series and returns the
    in-sample predicted mean and a confidence interval (predicted / lower /
    upper), exactly the outputs the OptiStreamAI design references. Falls back to
    an exponential-smoothing band only if ARIMA fails to converge.
  - IsolationForestDetector: fits sklearn IsolationForest on the feature matrix
    and converts score_samples() into a bounded 0..1 anomaly score. Per-feature
    contributions are derived from robust z-score attribution at each point.

Both operate on numpy/pandas data and have no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

# statsmodels emits convergence warnings on short/synthetic series; silence them
import warnings

warnings.filterwarnings("ignore")

FEATURE_COLUMNS = [
    "plays_deviation",
    "buffer_ms",
    "latency_ms",
    "errors",
    "ad_beacon_miss",
    "ingest_lag",
]


@dataclass
class Forecast:
    predicted: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    backend: str  # "arima" or "expsmoothing"


def arima_forecast(series: np.ndarray, order=(2, 1, 2),
                   alpha: float = 0.05) -> Forecast:
    """Fit ARIMA(p,d,q) and return in-sample predicted mean + confidence band.

    Uses statsmodels. Falls back to exponential smoothing if the fit fails.
    """
    series = np.asarray(series, dtype=float)
    n = len(series)
    if n < 8:
        return _expsmoothing_band(series)
    try:
        from statsmodels.tsa.arima.model import ARIMA

        model = ARIMA(series, order=order)
        fitted = model.fit()
        pred = fitted.get_prediction(start=0, end=n - 1)
        mean = np.asarray(pred.predicted_mean, dtype=float)
        ci = np.asarray(pred.conf_int(alpha=alpha), dtype=float)
        lower, upper = ci[:, 0], ci[:, 1]
        # guard against degenerate/NaN output
        if np.any(~np.isfinite(mean)) or np.allclose(upper - lower, 0):
            return _expsmoothing_band(series)
        return Forecast(mean, lower, upper, "arima")
    except Exception:
        return _expsmoothing_band(series)


def _expsmoothing_band(series: np.ndarray, z: float = 1.96) -> Forecast:
    """Double-exponential-smoothing forecast with a residual prediction interval.
    Statistical fallback when ARIMA is unavailable or fails."""
    n = len(series)
    predicted = np.zeros(n)
    lower = np.zeros(n)
    upper = np.zeros(n)
    if n == 0:
        return Forecast(predicted, lower, upper, "expsmoothing")
    alpha, beta = 0.4, 0.15
    level = series[0]
    trend = series[1] - series[0] if n > 1 else 0.0
    resid: list[float] = []
    for i in range(n):
        pred = level + trend
        predicted[i] = pred
        resid.append(series[i] - pred)
        if len(resid) > 24:
            resid.pop(0)
        sd = float(np.std(resid)) if len(resid) > 1 else 0.0
        band = z * max(sd, abs(pred) * 0.04 + 1)
        lower[i] = pred - band
        upper[i] = pred + band
        prev_level = level
        level = alpha * series[i] + (1 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1 - beta) * trend
    return Forecast(predicted, lower, upper, "expsmoothing")


class IsolationForestDetector:
    """Wraps sklearn IsolationForest for multivariate anomaly scoring."""

    def __init__(self, random_state: int = 42):
        from sklearn.ensemble import IsolationForest

        self.model = IsolationForest(
            n_estimators=200, contamination="auto", random_state=random_state
        )
        self.mean_: np.ndarray | None = None
        self.std_: np.ndarray | None = None
        self._smin = 0.0
        self._smax = 1.0

    def fit(self, features: pd.DataFrame) -> "IsolationForestDetector":
        X = features[FEATURE_COLUMNS].to_numpy(dtype=float)
        self.mean_ = X.mean(axis=0)
        self.std_ = X.std(axis=0) + 1e-9
        self.model.fit(X)
        raw = -self.model.score_samples(X)  # higher = more anomalous
        self._smin, self._smax = float(raw.min()), float(raw.max())
        return self

    def score(self, features: pd.DataFrame) -> np.ndarray:
        """Return a 0..1 anomaly score per row (min-max normalized)."""
        X = features[FEATURE_COLUMNS].to_numpy(dtype=float)
        raw = -self.model.score_samples(X)
        rng = self._smax - self._smin
        if rng <= 1e-9:
            return np.zeros(len(raw))
        return np.clip((raw - self._smin) / rng, 0.0, 1.0)

    def contributions(self, row: pd.Series) -> list[tuple[str, float]]:
        """Per-feature attribution from positive robust z-scores at this point."""
        assert self.mean_ is not None and self.std_ is not None
        x = row[FEATURE_COLUMNS].to_numpy(dtype=float)
        z = np.maximum(0.0, (x - self.mean_) / self.std_)
        total = z.sum()
        if total <= 1e-9:
            return [(f, 0.0) for f in FEATURE_COLUMNS]
        pairs = list(zip(FEATURE_COLUMNS, (z / total).tolist()))
        pairs.sort(key=lambda p: p[1], reverse=True)
        return pairs
