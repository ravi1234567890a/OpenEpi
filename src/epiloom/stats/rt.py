"""Time-varying reproduction number by the method of Cori et al. (2013)."""

from __future__ import annotations

import numpy as np
from scipy.stats import gamma


def serial_interval(mean: float, sd: float, length: int) -> np.ndarray:
    """Discretised gamma serial interval; element s is the probability of a gap of s days (s >= 1)."""
    if mean <= 0 or sd <= 0:
        raise ValueError("The serial interval needs a positive mean and standard deviation.")
    shape, scale = (mean / sd) ** 2, sd**2 / mean
    cdf = gamma.cdf(np.arange(length + 1) + 0.5, shape, scale=scale)
    w = np.concatenate([[0.0], np.diff(cdf)])
    w[1:2] += cdf[0]  # same-day gaps are counted as one day
    return w / w.sum()


def estimate_rt(cases, mean_si: float, sd_si: float, window: int = 7,
                prior_shape: float = 1.0, prior_scale: float = 5.0) -> dict:
    """Posterior of R_t from daily counts, assuming R is constant within each trailing window."""
    y = np.asarray(cases, dtype=float)
    if np.any(np.isnan(y)) or np.any(y < 0):
        raise ValueError("R_t needs complete, non-negative daily counts.")
    if window < 1 or len(y) <= window + 1:
        raise ValueError("The series is too short for this window.")
    w = serial_interval(mean_si, sd_si, len(y))
    lam = np.array([np.dot(y[:t][::-1], w[1:t + 1]) for t in range(len(y))])
    days = np.arange(window, len(y))
    a = np.array([prior_shape + y[t - window + 1:t + 1].sum() for t in days])
    b = np.array([1 / (1 / prior_scale + lam[t - window + 1:t + 1].sum()) for t in days])
    return {"day": days, "mean": a * b, "low": gamma.ppf(0.025, a, scale=b),
            "median": gamma.ppf(0.5, a, scale=b), "high": gamma.ppf(0.975, a, scale=b)}
