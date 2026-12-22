"""Probabilistic forecasters. Each takes past counts and returns quantiles of future counts.

They all see only the values passed in, so the evaluation cannot leak the future by accident.
"""

from __future__ import annotations

import numpy as np
from scipy import stats as st

from ..models.library import get_model
from ..stats.fitting import FitProblem, Free
from ..stats.mcmc import importance_sample
from ..stats.metrics import LEVELS

METHODS = {
    "persistence": "Next weeks look like the last one, with spread taken from past weekly changes.",
    "persistence_ratio": "Like persistence, but with spread from recent percentage changes.",
    "trend": "The recent exponential growth or decline continues.",
    "sir": "SIR model fitted to the recent window.",
    "seir": "SEIR model fitted to the recent window.",
}


def persistence(y: np.ndarray, horizon: int, rng, **_) -> np.ndarray:
    """The Forecast Hub's baseline: a random walk that resamples past changes in both directions."""
    d = np.diff(y)
    d = d[~np.isnan(d)]
    last = y[~np.isnan(y)][-1]
    d = np.concatenate([d, -d]) if len(d) else np.zeros(1)
    walk = np.cumsum(rng.choice(d, (horizon, 8000)), axis=0)
    # Centre each horizon exactly on the last value; resampling leaves a little noise.
    walk -= np.median(walk, axis=1, keepdims=True)
    return np.maximum(np.quantile(last + walk, LEVELS, axis=1).T, 0)


def persistence_ratio(y: np.ndarray, horizon: int, rng, recent: int = 26, **_) -> np.ndarray:
    """Persistence whose spread comes from recent percentage changes instead of absolute ones.

    After a huge wave, absolute changes make the ordinary baseline's ranges far too wide for the
    small counts that follow. Percentage changes scale with the current level.
    """
    z = np.log1p(y)
    d = np.diff(z)[-recent:]
    d = d[~np.isnan(d)]
    d = np.concatenate([d, -d]) if len(d) else np.zeros(1)
    walk = np.cumsum(rng.choice(d, (horizon, 8000)), axis=0)
    walk -= np.median(walk, axis=1, keepdims=True)
    last = z[~np.isnan(z)][-1]
    return np.maximum(np.expm1(np.quantile(last + walk, LEVELS, axis=1).T), 0)


def trend(y: np.ndarray, horizon: int, rng, points: int = 4, **_) -> np.ndarray:
    """Straight-line regression on log counts, with its exact prediction interval."""
    z = np.log1p(y)
    x = np.arange(len(y), dtype=float)
    ok = np.flatnonzero(~np.isnan(z))[-points:]
    if len(ok) < 3:
        return persistence(y, horizon, rng)
    x0, z0 = x[ok], z[ok]
    fit = np.polyfit(x0, z0, 1)
    df = len(ok) - 2
    s = np.sqrt(max(np.sum((z0 - np.polyval(fit, x0)) ** 2) / df, 1e-4))
    new = len(y) - 1 + np.arange(1, horizon + 1)
    se = s * np.sqrt(1 + 1 / len(ok) + (new - x0.mean()) ** 2 / np.sum((x0 - x0.mean()) ** 2))
    q = np.polyval(fit, new)[:, None] + se[:, None] * st.t.ppf(LEVELS, df)
    return np.maximum(np.expm1(np.minimum(q, 25)), 0)


def mechanistic(model_key: str):
    """A compartmental model fitted to the last ``window`` weeks.

    Reported cases cannot separate under-reporting from prior immunity, so both are folded into one
    unknown: the pool of people who could still become reported cases. Infectious and latent
    periods are fixed because a few weekly counts cannot identify them.
    """
    model = get_model(model_key)

    def run(y, horizon, rng, population=None, window=8, interval=7.0,
            infectious_period=5.0, latent_period=3.0, **_):
        y = y[-window:]
        seen = np.nansum(y)
        if seen < 10 or np.sum(~np.isnan(y)) < 5:
            return persistence(y, horizon, rng)
        top = max(float(population or 0), 20 * seen)
        first = max(np.nanmean(y[:2]), 1.0) * infectious_period / interval
        fixed = {"infectious_period": infectious_period}
        if model_key == "seir":
            fixed["latent_period"] = latent_period
        pr = FitProblem(model, y, interval, "incidence", [
            Free("beta", 0.2 / infectious_period, 10 / infectious_period),
            Free("population", 1.05 * seen, top),
            Free("initial_infected", first / 20, first * 20),
            Free("dispersion", 0.5, 1000),
        ], fixed, dt=1.0)
        th, _ess = importance_sample(pr, draws=1500, particles=1200, rounds=10,
                                     seed=int(rng.integers(2**31)))
        mu = pr.predict(th, extra=horizon)[-horizon:]
        return np.quantile(pr.draw_counts(mu, th, rng), LEVELS, axis=1).T

    return run


_RUN = {"persistence": persistence, "persistence_ratio": persistence_ratio, "trend": trend,
        "sir": mechanistic("sir"), "seir": mechanistic("seir")}


def forecast(method: str, y, horizon: int, seed=0, **options) -> np.ndarray:
    """Quantile forecasts of shape (horizon, len(LEVELS)) for the counts after ``y``."""
    y = np.asarray(y, dtype=float)
    if method not in _RUN:
        raise ValueError(f"Unknown forecaster '{method}'. Choose from {', '.join(_RUN)}.")
    if horizon < 1 or np.sum(~np.isnan(y)) < 3:
        raise ValueError("Need at least three past observations and a horizon of one or more.")
    q = _RUN[method](y, horizon, np.random.default_rng(seed), **options)
    return np.maximum.accumulate(q, axis=1)


def ensemble(quantiles) -> np.ndarray:
    """Median across methods at each quantile level."""
    return np.median(np.stack(quantiles), axis=0)
