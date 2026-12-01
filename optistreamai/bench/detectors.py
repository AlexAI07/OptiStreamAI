"""Detectors behind one interface, for a like-for-like benchmark.

Each detector is fitted on clean history and then returns an anomaly score
for every point of the live series (higher means more anomalous). Scores are
causal: a point's score uses only data up to that point (the day-ahead trend
uses only data up to the start of the day). Thresholds are chosen outside
the detector by ``run.calibrate`` so every method gets the same false alarm
budget.

Baselines are standard, simple and widely used. Researchers are encouraged
to add stronger ones (for example Prophet, STL with robust residuals, or
deep models) by subclassing ``Detector``.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from ..trend import DayAheadTrend, TrendConfig

warnings.filterwarnings("ignore")


class Detector:
    name = "base"
    description = ""

    def fit(self, history: np.ndarray) -> "Detector":
        self.history = np.asarray(history, dtype=float)
        return self

    def scores(self, live: np.ndarray) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError


class StaticThreshold(Detector):
    name = "static_threshold"
    description = "Global mean plus or minus k standard deviations of history (a fixed min/max rule)."

    def scores(self, live):
        mu, sd = self.history.mean(), self.history.std() + 1e-9
        return np.abs(np.asarray(live, float) - mu) / sd


class RollingZScore(Detector):
    name = "rolling_zscore"
    description = "Z-score against the trailing 1-hour mean and standard deviation."

    def __init__(self, window: int = 12):
        self.window = window

    def scores(self, live):
        y = pd.Series(np.concatenate([self.history[-self.window:], live]))
        prev = y.shift(1).rolling(self.window)
        z = (y - prev.mean()).abs() / (prev.std() + 1e-9)
        return z.to_numpy()[self.window:]


class SeasonalProfile(Detector):
    name = "seasonal_profile"
    description = "Relative deviation from the median of the same time of day over the previous 7 days."

    def __init__(self, period: int = 288, days: int = 7):
        self.period, self.days = period, days

    def scores(self, live):
        y = np.concatenate([self.history, live])
        off = len(self.history)
        out = np.empty(len(live))
        for i in range(len(live)):
            t = off + i
            lags = [y[t - d * self.period] for d in range(1, self.days + 1)
                    if t - d * self.period >= 0]
            exp = max(float(np.median(lags)), 1e-9)
            out[i] = abs(y[t] - exp) / exp
        return out


class ArimaOneStep(Detector):
    name = "arima_one_step"
    description = ("ARIMA(2,1,2) one-step-ahead forecast, z-score of the error. "
                   "This is the earlier OptiStreamAI prototype mode.")

    def __init__(self, order=(2, 1, 2), fit_points: int = 288):
        self.order, self.fit_points = order, fit_points

    def scores(self, live):
        from statsmodels.tsa.arima.model import ARIMA

        res = ARIMA(self.history[-self.fit_points:], order=self.order).fit()
        res = res.append(np.asarray(live, float), refit=False)
        pred = res.get_prediction(start=self.fit_points,
                                  end=self.fit_points + len(live) - 1)
        mean = np.asarray(pred.predicted_mean)
        sd = np.sqrt(np.asarray(pred.var_pred_mean)) + 1e-9
        return np.abs(np.asarray(live, float) - mean) / sd


class IsolationForestDetector(Detector):
    name = "isolation_forest"
    description = "scikit-learn IsolationForest on value, time of day, weekday and first difference."

    def __init__(self, period: int = 288, seed: int = 0):
        self.period, self.seed = period, seed

    def _features(self, y, start):
        idx = np.arange(start, start + len(y))
        tod = 2 * np.pi * (idx % self.period) / self.period
        dow = (idx // self.period) % 7
        diff = np.diff(y, prepend=y[0])
        return np.column_stack([y / self._scale, np.sin(tod), np.cos(tod),
                                (dow >= 5).astype(float), diff / self._scale])

    def fit(self, history):
        from sklearn.ensemble import IsolationForest

        super().fit(history)
        self._scale = float(np.std(self.history)) + 1e-9
        self.model = IsolationForest(n_estimators=200, random_state=self.seed)
        self.model.fit(self._features(self.history, 0))
        return self

    def scores(self, live):
        y = np.concatenate([self.history[-1:], live])
        X = self._features(y, len(self.history) - 1)[1:]
        return -self.model.score_samples(X)


class OptiStreamTrend(Detector):
    name = "optistreamai_trend"
    description = ("OptiStreamAI day-ahead trend: Fourier plus ARMA(1,1) model fitted on history, "
                   "forecast one day at a time, relative deviation from the trend.")

    def __init__(self, cfg: TrendConfig | None = None):
        self.cfg = cfg or TrendConfig()

    def fit(self, history):
        super().fit(history)
        self.model = DayAheadTrend(self.cfg).fit(self.history)
        return self

    def scores(self, live):
        return self.model.score(np.asarray(live, float))


class OptiStreamTrendNoArma(OptiStreamTrend):
    name = "ablation_trend_no_arma"
    description = ("Ablation: the same day-ahead trend with the ARMA error terms removed "
                   "(seasonal regression only).")

    def __init__(self):
        super().__init__(TrendConfig(order=(0, 0, 0)))


ALL = [StaticThreshold, RollingZScore, SeasonalProfile, ArimaOneStep,
       IsolationForestDetector, OptiStreamTrend, OptiStreamTrendNoArma]
