"""
OptiStreamAI: day-ahead seasonal trend forecasting for silent data failures.

Adapted for TSB-AD from the open-source OptiStreamAI project
(https://github.com/AlexAI07/OptiStreamAI, Apache-2.0, file optistreamai/trend.py).

Method
------
OptiStreamAI was built to catch silent failures in event KPI feeds (for
example a drop in play counts caused by a broken tracking pipeline). It
learns the normal seasonal shape of a series from clean history and then
forecasts the series one season ahead ("day-ahead"). The forecast for a
season uses only data observed before that season started, so it does not
adapt to live values inside the season. This is what lets it keep flagging
gradual leaks and long level shifts that a one-step-ahead model absorbs.

1. Seasonal regression: y_t = c + sum_j [a_j sin(2 pi j t / P) + b_j cos(2 pi j t / P)] + e_t
   with k Fourier pairs and period P (estimated with TSB-AD's find_length_rank
   when not given). Optionally e_t follows an ARMA(1,1) process (statsmodels
   SARIMAX), as in the released OptiStreamAI v0.1.0.
2. The model is fitted once on the training prefix (semi-supervised setting).
3. The test series is forecast in blocks of one period. After each block the
   model state is extended with the observed values, without refitting.
4. Score: absolute deviation from the forecast divided by a robust scale
   (median absolute deviation of the training residuals).
5. Persistence: the released method raises a flag only after `persist`
   consecutive breaches. The continuous analogue used here is a causal
   running minimum of the score over `persist` points, so isolated spikes
   are damped and sustained deviations keep a high score.

Differences from the product version (documented for transparency)
-------------------------------------------------------------------
* TSB-AD series are z-normalized and can be negative, so the log(1 + KPI)
  transform and the relative deviation |actual - expected| / expected are
  replaced by an additive model and a robust z-type score.
* There is no calendar in TSB-AD, so the weekend indicator and weekend
  Fourier terms of the product version are not used.
* The product version applies a fixed threshold (10 percent) and groups
  nearby flags into incidents. TSB-AD evaluates continuous scores with
  threshold-free measures, so neither step is applied here.
"""

from __future__ import annotations

import warnings

import numpy as np

from TSB_AD.models.base import BaseDetector
from TSB_AD.utils.slidingWindows import find_length_rank


def _fourier(idx: np.ndarray, period: int, k: int) -> np.ndarray:
    cols = []
    for j in range(1, k + 1):
        w = 2.0 * np.pi * j * idx / period
        cols.append(np.sin(w))
        cols.append(np.cos(w))
    return np.column_stack(cols) if cols else np.zeros((len(idx), 0))


def _causal_running_min(x: np.ndarray, k: int) -> np.ndarray:
    if k <= 1:
        return x
    n = len(x)
    out = np.empty(n)
    for i in range(n):
        out[i] = x[max(0, i - k + 1):i + 1].min()
    return out


class OptiStreamAI(BaseDetector):
    def __init__(self, period=0, k=3, arma=False, persist=3, normalize=True):
        super().__init__()
        self.period = int(period)
        self.k = int(k)
        self.arma = bool(arma)
        self.persist = int(persist)
        self.normalize = normalize
        self.decision_scores_ = None

    # ------------------------------------------------------------------ fit
    def fit(self, X, y=None):
        x = np.asarray(X, dtype=float).reshape(len(X), -1)[:, 0]
        self.n_train_ = len(x)
        if self.normalize:
            self.mu_ = float(np.mean(x))
            self.sd_ = float(np.std(x)) or 1.0
        else:
            self.mu_, self.sd_ = 0.0, 1.0
        x = (x - self.mu_) / self.sd_

        P = self.period
        if P <= 1:
            P = int(find_length_rank(x.reshape(-1, 1), rank=1))
        P = int(max(2, min(P, max(2, len(x) // 2))))
        self.period_ = P
        k = int(max(0, min(self.k, P // 2)))
        self.k_ = k

        exog = _fourier(np.arange(len(x)), P, k)
        self._res = None
        if self.arma and len(x) > 4 * (2 * k + 3):
            try:
                from statsmodels.tsa.statespace.sarimax import SARIMAX
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    model = SARIMAX(x, exog=exog if k else None, order=(1, 0, 1), trend="c")
                    self._res = model.fit(disp=False, maxiter=200)
                fitted = np.asarray(self._res.fittedvalues, dtype=float)
            except Exception:
                self._res = None
        if self._res is None:
            A = np.column_stack([np.ones(len(x)), exog])
            self.beta_, *_ = np.linalg.lstsq(A, x, rcond=None)
            fitted = A @ self.beta_

        resid = x - fitted
        mad = np.median(np.abs(resid - np.median(resid))) * 1.4826
        self.scale_ = float(mad) if mad > 1e-9 else (float(np.std(resid)) or 1.0)
        self.decision_scores_ = self._score(x, start=0, use_forecast=False, fitted=fitted)
        return self

    # ---------------------------------------------------------- scoring
    def _score(self, x, start, use_forecast, fitted=None):
        if not use_forecast:
            dev = np.abs(x - fitted) / self.scale_
        else:
            dev = np.abs(x - self._expected(x, start)) / self.scale_
        return _causal_running_min(dev, self.persist)

    def _expected(self, x, start):
        """Season-ahead expected values for x, whose first point has index `start`."""
        P, k = self.period_, self.k_
        n = len(x)
        idx = np.arange(start, start + n)
        exog = _fourier(idx, P, k)
        if self._res is None:
            A = np.column_stack([np.ones(n), exog])
            return A @ self.beta_
        out = np.empty(n)
        res = self._res
        for s in range(0, n, P):
            e = min(P, n - s)
            ex = exog[s:s + e] if k else None
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fc = res.forecast(steps=e, exog=ex)
                out[s:s + e] = np.asarray(fc, dtype=float)
                res = res.extend(x[s:s + e], exog=ex)
        return out

    def decision_function(self, X):
        """Score a series that continues directly after the training data.

        If X starts with the training data (TSB-AD passes the full series in the
        semi-supervised setting), the training part is scored with in-sample
        fitted values and the rest is forecast season-ahead.
        """
        x = np.asarray(X, dtype=float).reshape(len(X), -1)[:, 0]
        x = (x - self.mu_) / self.sd_
        n_tr = self.n_train_
        if len(x) <= n_tr:
            return self.decision_scores_[:len(x)].copy()
        test = x[n_tr:]
        dev_test = np.abs(test - self._expected(test, n_tr)) / self.scale_
        dev_train = np.abs(x[:n_tr] - self._fitted_train(x[:n_tr])) / self.scale_
        dev = np.concatenate([dev_train, dev_test])
        return _causal_running_min(dev, self.persist)

    def _fitted_train(self, x):
        if self._res is not None:
            return np.asarray(self._res.fittedvalues, dtype=float)[:len(x)]
        A = np.column_stack([np.ones(len(x)), _fourier(np.arange(len(x)), self.period_, self.k_)])
        return A @ self.beta_
