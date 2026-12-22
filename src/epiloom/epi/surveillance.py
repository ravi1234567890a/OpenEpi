"""Aberration detection for routine surveillance counts.

Methods follow the ones health departments actually run: the CDC's EARS C1, C2 and C3, a CUSUM, and
a Farrington-style regression with seasonality. Each returns an alarm flag per period, so the same
evaluation (:func:`evaluate`) can compare them on simulated outbreaks.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

METHODS = ("ears_c1", "ears_c2", "ears_c3", "cusum", "farrington")


def _check(counts) -> np.ndarray:
    y = np.asarray(counts, float)
    if y.ndim != 1 or len(y) < 10:
        raise ValueError("At least 10 periods of counts are needed.")
    if not np.all(np.isfinite(y)) or (y < 0).any():
        raise ValueError("Counts must be non-negative numbers.")
    return y


def ears(counts, variant: str = "c1", baseline: int = 7, guard: int = 2, threshold: float = 3.0) -> dict:
    """CDC EARS. C1 uses the previous ``baseline`` periods; C2 skips ``guard`` periods before the
    current one so a building outbreak does not raise its own baseline; C3 adds a 3-period sum of the
    C2 excess to catch slow rises. The statistic is a z-score with a floor on the spread."""
    y = _check(counts)
    n = len(y)
    gap = 0 if variant == "c1" else guard
    start = baseline + gap
    z = np.full(n, np.nan)
    mean = np.full(n, np.nan)
    for t in range(start, n):
        ref = y[t - gap - baseline:t - gap]
        m, s = ref.mean(), max(ref.std(ddof=1), 1.0 if variant == "c1" else 0.0)
        s = max(s, 0.5)
        mean[t] = m
        z[t] = (y[t] - m) / s
    if variant == "c3":
        c2 = np.where(np.isnan(z), 0.0, np.maximum(0, z - 1))
        z3 = np.full(n, np.nan)
        for t in range(start + 2, n):
            z3[t] = c2[t] + c2[t - 1] + c2[t - 2]
        z = z3
        threshold = 2.0
    return {"statistic": z.tolist(), "expected": mean.tolist(), "threshold": threshold,
            "alarm": [bool(v > threshold) if not math.isnan(v) else False for v in z]}


def cusum(counts, baseline: int = 14, k: float = 0.5, h: float = 4.0, guard: int = 2) -> dict:
    """One-sided CUSUM of standardised counts: accumulates excess above k standard deviations
    and alarms past h. Resets after an alarm. Catches sustained small increases that single-day
    methods miss."""
    y = _check(counts)
    n = len(y)
    s = np.zeros(n)
    exp = np.full(n, np.nan)
    alarm = [False] * n
    for t in range(baseline + guard, n):
        ref = y[t - guard - baseline:t - guard]
        m, sd = ref.mean(), max(ref.std(ddof=1), math.sqrt(max(ref.mean(), 0.25)), 0.5)
        exp[t] = m
        s[t] = max(0.0, s[t - 1] + (y[t] - m) / sd - k)
        if s[t] > h:
            alarm[t] = True
            s[t] = 0.0
    return {"statistic": s.tolist(), "expected": exp.tolist(), "threshold": h, "alarm": alarm}


def farrington(counts, period: int = 52, years: int = 5, window: int = 3, alpha: float = 0.01,
               trend: bool = True) -> dict:
    """A Farrington-style baseline. For each period, fit an overdispersed Poisson regression with a
    trend to the same weeks (plus or minus ``window``) of the previous years, reweight to downweight
    past outbreaks, and flag a count above the upper prediction limit (2/3-power scale)."""
    y = _check(counts)
    n = len(y)
    out_u = np.full(n, np.nan)
    out_e = np.full(n, np.nan)
    alarm = [False] * n
    z = stats.norm.ppf(1 - alpha)
    for t in range(period * 2, n):
        idx, yrs = [], []
        for k in range(1, years + 1):
            c = t - k * period
            for w in range(-window, window + 1):
                if 0 <= c + w < n and c + w < t - 1:
                    idx.append(c + w)
                    yrs.append(-k)
        if len(idx) < 8:
            continue
        idx = np.array(idx)
        x = np.array(yrs, float)
        Y = y[idx]
        X = np.column_stack([np.ones(len(x)), x]) if trend else np.ones((len(x), 1))
        w = np.ones(len(Y))
        for _ in range(2):  # second pass downweights past outbreaks
            mu = np.maximum(X @ np.linalg.lstsq(X * np.sqrt(w)[:, None], np.log(Y + 1.0) * np.sqrt(w), rcond=None)[0], -5)
            mu = np.exp(mu) - 1.0
            res = (Y - mu) / np.sqrt(np.maximum(mu, 0.5))
            sd = max(np.sqrt(np.sum(w * res ** 2) / max(len(Y) - X.shape[1], 1)), 1.0)
            std = res / sd
            w = np.where(np.abs(std) > 1, 1.0 / np.maximum(std ** 2, 1.0), 1.0)
        beta, *_ = np.linalg.lstsq(X * np.sqrt(w)[:, None], np.log(Y + 1.0) * np.sqrt(w), rcond=None)
        x0 = np.array([1.0, 0.0]) if trend else np.array([1.0])
        pred = max(math.exp(float(x0 @ beta)) - 1.0, 0.0)
        # prediction variance: Poisson noise scaled by dispersion, plus uncertainty in the fitted level
        p0 = max(pred, 0.5)
        info = X.T @ (X * (w * np.maximum(mu, 0.5))[:, None])
        var_eta = sd ** 2 * float(x0 @ np.linalg.pinv(info) @ x0)
        var = sd ** 2 * p0 + p0 ** 2 * var_eta
        t23 = p0 ** (2 / 3)
        se23 = (2 / 3) * p0 ** (-1 / 3) * math.sqrt(var)
        upper = (t23 + z * se23) ** 1.5
        out_e[t], out_u[t] = pred, upper
        alarm[t] = bool(y[t] > upper and y[t] >= 2)
    return {"statistic": out_u.tolist(), "expected": out_e.tolist(), "threshold": alpha, "alarm": alarm}


def detect(counts, method: str = "ears_c2", **kw) -> dict:
    y = _check(counts)
    if method == "farrington":
        res = farrington(y, **kw)
    elif method == "cusum":
        res = cusum(y, **kw)
    elif method.startswith("ears_"):
        res = ears(y, method[-2:], **kw)
    else:
        raise ValueError(f"Choose a method from {', '.join(METHODS)}.")
    res["method"] = method
    res["counts"] = y.tolist()
    res["alarms"] = [i for i, a in enumerate(res["alarm"]) if a]
    return res


# ------------------------------------------------------------------ evaluation -----------------

def _simulate(rng, n, base, season_amp, period, dispersion):
    t = np.arange(n)
    mean = base * (1 + season_amp * np.cos(2 * np.pi * t / period))
    if dispersion > 0:
        k = 1.0 / dispersion
        return rng.negative_binomial(k, k / (k + mean))
    return rng.poisson(mean)


def evaluate(method: str = "ears_c2", base: float = 20, season_amp: float = 0.3, period: int = 52,
             n: int = 156, outbreak_size: float = 60, outbreak_length: int = 6,
             dispersion: float = 0.1, trials: int = 300, seed: int = 1, **kw) -> dict:
    """How well a detection method works on data like yours: simulate seasonal counts, add an
    outbreak of known size, and measure sensitivity, false alarms and delay."""
    if trials > 2000:
        raise ValueError("Use at most 2,000 trials.")
    rng = np.random.default_rng(seed)
    start = max(2 * period if method == "farrington" else 20, 20)
    hit = fa_periods = fa = 0
    delay_list = []
    for _ in range(trials):
        at = int(rng.integers(start + 5, n - outbreak_length - 2))
        quiet = _simulate(rng, n, base, season_amp, period, dispersion)
        sick = quiet.copy()
        shape = np.sin(np.pi * (np.arange(outbreak_length) + 0.5) / outbreak_length)
        sick[at:at + outbreak_length] += rng.poisson(outbreak_size * shape / shape.sum())
        a0 = np.array(detect(quiet, method, **kw)["alarm"])
        a1 = np.array(detect(sick, method, **kw)["alarm"])
        fa += int(a0[start:].sum())
        fa_periods += len(a0[start:])
        win = a1[at:at + outbreak_length]
        if win.any():
            hit += 1
            delay_list.append(int(np.argmax(win)))
    return {"method": method, "trials": trials, "sensitivity": hit / trials,
            "false_alarm_rate": fa / fa_periods, "mean_delay_periods": float(np.mean(delay_list)) if delay_list else None,
            "median_delay_periods": float(np.median(delay_list)) if delay_list else None,
            "scenario": {"baseline": base, "season_amplitude": season_amp, "outbreak_size": outbreak_size,
                         "outbreak_length": outbreak_length, "dispersion": dispersion, "periods": n}}


def compare(methods=("ears_c1", "ears_c2", "ears_c3", "cusum"), **kw) -> list[dict]:
    return [evaluate(m, **kw) for m in methods]
