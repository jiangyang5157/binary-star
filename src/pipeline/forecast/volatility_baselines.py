"""Point-in-time strong baselines for hourly realized-volatility targets.

Baseline point forecasts use only data before the evaluation origin. Distribution
quantiles use residual quantiles fitted on the pre-evaluation training period.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize

from .contract import QUANTILE_LEVELS


def _returns(closes: np.ndarray) -> np.ndarray:
    r = np.zeros(len(closes), dtype=float)
    r[1:] = np.diff(np.log(closes))
    return r


def _ewma_variance(r: np.ndarray, lam: float) -> np.ndarray:
    out = np.empty(len(r), dtype=float)
    init = float(np.mean(r[1:min(len(r), 168)] ** 2))
    out[0] = init
    for t in range(1, len(r)):
        out[t] = lam * out[t - 1] + (1.0 - lam) * r[t] * r[t]
    return out


def _residual_quantiles(target: np.ndarray, center: np.ndarray, h: int,
                         train_end_idx: int) -> np.ndarray:
    j = np.arange(0, max(0, train_end_idx - h), dtype=int)
    ok = np.isfinite(target[j + h]) & np.isfinite(center[j])
    errors = target[j[ok] + h] - center[j[ok]]
    if len(errors) < 100:
        raise ValueError("not enough training residuals for strong baseline")
    return np.quantile(errors, QUANTILE_LEVELS)


def _fit_har_like(target: np.ndarray, h: int, train_end_idx: int) -> tuple[np.ndarray, np.ndarray]:
    """OLS of y(t+h) on current 24h/7d rolling summaries of log realized vol."""
    n = len(target)
    csum = np.concatenate(([0.0], np.cumsum(np.nan_to_num(target, nan=0.0))))
    counts = np.concatenate(([0], np.cumsum(np.isfinite(target).astype(int))))
    mean24 = np.full(n, np.nan)
    mean168 = np.full(n, np.nan)
    with np.errstate(divide="ignore", invalid="ignore"):
        for w, out in ((24, mean24), (168, mean168)):
            out[w - 1:] = (csum[w:] - csum[:n - w + 1]) / (
                counts[w:] - counts[:n - w + 1]
            )
    feature_mat = np.column_stack([
        np.ones(n), target, mean24, mean168,
    ])
    j = np.arange(0, max(0, train_end_idx - h), dtype=int)
    ok = np.isfinite(feature_mat[j]).all(axis=1) & np.isfinite(target[j + h])
    X = feature_mat[j[ok]]
    y = target[j[ok] + h]
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    center = feature_mat @ coef
    return center, coef


def _fit_garch11(r: np.ndarray, train_end_idx: int) -> tuple[float, float, float]:
    """Fit zero-mean GARCH(1,1) by QMLE with variance targeting on training returns."""
    train_r = r[1:train_end_idx]
    if len(train_r) < 500:
        raise ValueError("not enough returns to fit GARCH")
    v = float(np.mean(train_r ** 2))
    if not np.isfinite(v) or v <= 0:
        raise ValueError("invalid unconditional variance")

    def nll(ab: np.ndarray) -> float:
        alpha, beta = float(ab[0]), float(ab[1])
        if alpha <= 0 or beta <= 0 or alpha + beta >= 0.999:
            return 1e12
        omega = v * (1.0 - alpha - beta)
        s2 = v
        total = 0.0
        for t in range(1, train_end_idx):
            s2 = omega + alpha * r[t - 1] * r[t - 1] + beta * s2
            if not np.isfinite(s2) or s2 <= 0:
                return 1e12
            total += np.log(s2) + r[t] * r[t] / s2
        return 0.5 * total

    res = minimize(
        nll, np.asarray([0.08, 0.85]), method="SLSQP",
        bounds=((1e-5, 0.5), (1e-5, 0.998)),
        constraints=({"type": "ineq", "fun": lambda x: 0.999 - x[0] - x[1]},),
        options={"maxiter": 200},
    )
    if not np.isfinite(res.fun) or float(res.x[0]) + float(res.x[1]) >= 0.999:
        raise ValueError("GARCH fit failed")
    alpha, beta = float(res.x[0]), float(res.x[1])
    return v * (1.0 - alpha - beta), alpha, beta


def _garch_sigma2(r: np.ndarray, omega: float, alpha: float, beta: float) -> np.ndarray:
    out = np.empty(len(r), dtype=float)
    out[0] = float(np.mean(r[1:min(len(r), 168)] ** 2))
    for t in range(1, len(r)):
        out[t] = omega + alpha * r[t - 1] * r[t - 1] + beta * out[t - 1]
    return out


@dataclass(frozen=True)
class StrongBaselineResult:
    centers: np.ndarray            # point forecast of ln RV horizon value
    quantiles: np.ndarray          # (n, 9) calibrated quantiles
    metadata: dict


def _center_quantiles(target: np.ndarray, center: np.ndarray, h: int,
                      train_end_idx: int) -> np.ndarray:
    rq = _residual_quantiles(target, center, h, train_end_idx)
    return center[:, None] + rq[None, :]


def ewma_baseline(target: np.ndarray, closes: np.ndarray, h: int,
                  train_end_idx: int) -> StrongBaselineResult:
    r = _returns(closes)
    candidates = (0.90, 0.94, 0.97, 0.99)
    best = None
    for lam in candidates:
        v = _ewma_variance(r, lam)
        center = 0.5 * np.log(v)
        j = np.arange(0, max(0, train_end_idx - h), dtype=int)
        ok = np.isfinite(target[j + h]) & np.isfinite(center[j])
        mse = float(np.mean((target[j[ok] + h] - center[j[ok]]) ** 2))
        if best is None or mse < best[0]:
            best = (mse, lam, center)
    assert best is not None
    _, lam, center = best
    return StrongBaselineResult(
        centers=center,
        quantiles=_center_quantiles(target, center, h, train_end_idx),
        metadata={"lambda": float(lam), "family": "RiskMetrics EWMA variance"},
    )


def ewma_level_baseline(target: np.ndarray, h: int,
                        train_end_idx: int) -> StrongBaselineResult:
    """Exponentially weighted level forecast with lambda selected on training data."""
    n = len(target)
    candidates = (0.90, 0.94, 0.97, 0.99)
    best = None
    for lam in candidates:
        center = np.full(n, np.nan)
        started = False
        for t in range(n):
            if not np.isfinite(target[t]):
                if started:
                    center[t] = center[t - 1]
                continue
            center[t] = target[t] if not started else lam * center[t - 1] + (1.0 - lam) * target[t]
            started = True
        j = np.arange(0, max(0, train_end_idx - h), dtype=int)
        ok = np.isfinite(target[j + h]) & np.isfinite(center[j])
        mse = float(np.mean((target[j[ok] + h] - center[j[ok]]) ** 2))
        if best is None or mse < best[0]:
            best = (mse, lam, center)
    assert best is not None
    _, lam, center = best
    return StrongBaselineResult(
        centers=center,
        quantiles=_center_quantiles(target, center, h, train_end_idx),
        metadata={"lambda": float(lam), "family": "exponentially weighted target level"},
    )


def garch11_baseline(target: np.ndarray, closes: np.ndarray, h: int,
                     train_end_idx: int) -> StrongBaselineResult:
    r = _returns(closes)
    omega, alpha, beta = _fit_garch11(r, train_end_idx)
    s2 = _garch_sigma2(r, omega, alpha, beta)
    h1 = omega + alpha * r * r + beta * s2
    phi = alpha + beta
    if abs(1.0 - phi) < 1e-9:
        avg_var = h1
    else:
        uncond_var = omega / (1.0 - phi)
        avg_var = uncond_var + (h1 - uncond_var) * (1.0 - phi ** h) / (h * (1.0 - phi))
    center = 0.5 * np.log(avg_var)
    return StrongBaselineResult(
        centers=center,
        quantiles=_center_quantiles(target, center, h, train_end_idx),
        metadata={"omega": omega, "alpha": alpha, "beta": beta,
                  "family": "zero-mean GARCH(1,1), variance targeting, QMLE"},
    )


def har_baseline(target: np.ndarray, h: int, train_end_idx: int) -> StrongBaselineResult:
    center, coef = _fit_har_like(target, h, train_end_idx)
    return StrongBaselineResult(
        centers=center,
        quantiles=_center_quantiles(target, center, h, train_end_idx),
        metadata={"coefficients": [float(x) for x in coef],
                  "features": ["intercept", "x_t", "mean_x24", "mean_x168"],
                  "family": "HAR-style OLS (pre-evaluation fit)"},
    )
