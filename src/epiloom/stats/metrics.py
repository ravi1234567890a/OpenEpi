"""Scores for point and probabilistic predictions."""

from __future__ import annotations

import numpy as np

#: The 23 quantile levels used by the COVID-19 Forecast Hub.
LEVELS = np.array([0.01, 0.025, *np.round(np.arange(0.05, 0.96, 0.05), 2), 0.975, 0.99])


def rmse(y, pred) -> float:
    return float(np.sqrt(np.nanmean((np.asarray(y) - np.asarray(pred)) ** 2)))


def mae(y, pred) -> float:
    return float(np.nanmean(np.abs(np.asarray(y) - np.asarray(pred))))


def pinball(y, q, levels=LEVELS) -> np.ndarray:
    """Quantile loss, averaged over levels (last axis of ``q``)."""
    e = np.asarray(y, dtype=float)[..., None] - np.asarray(q, dtype=float)
    return np.mean(np.maximum(levels * e, (levels - 1) * e), axis=-1)


def wis(y, q, levels=LEVELS) -> np.ndarray:
    """Weighted interval score (Bracher et al. 2021): twice the average quantile loss.

    In the units of the data; lower is better. It generalises absolute error to full forecasts,
    charging for both width and misses.
    """
    return 2 * pinball(y, q, levels)


def interval_coverage(y, q, coverage: float, levels=LEVELS) -> np.ndarray:
    """Whether each observation fell in the central interval with the stated coverage."""
    lo = int(np.argmin(np.abs(levels - (1 - coverage) / 2)))
    hi = int(np.argmin(np.abs(levels - (1 + coverage) / 2)))
    y, q = np.asarray(y), np.asarray(q)
    return (y >= q[..., lo]) & (y <= q[..., hi])
