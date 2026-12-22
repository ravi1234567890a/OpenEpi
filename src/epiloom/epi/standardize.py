"""Age standardisation: comparing rates between populations with different age structures."""

from __future__ import annotations

import math

import numpy as np
from scipy import stats

# Segi (1960) world standard, 5-year bands 0-4 ... 80+ (17 bands), weights per 100,000.
SEGI = [12000, 10000, 9000, 9000, 8000, 8000, 6000, 6000, 6000, 6000, 5000, 4000, 4000, 3000,
        2000, 1000, 1000]
SEGI_LABELS = [f"{a}-{a + 4}" for a in range(0, 80, 5)] + ["80+"]
STANDARDS = {"segi": ("Segi 1960 world standard", SEGI)}


def _arrays(events, person_time, weights=None):
    d = np.asarray(events, float)
    n = np.asarray(person_time, float)
    if d.shape != n.shape or d.ndim != 1 or len(d) < 2:
        raise ValueError("Events and population need the same number (at least 2) of age groups.")
    if (d < 0).any() or (n <= 0).any():
        raise ValueError("Events must be 0 or more and every age group needs a positive population.")
    if (d > n * 5).any():
        raise ValueError("An age group has far more events than people. Check the columns.")
    if weights is not None:
        w = np.asarray(weights, float)
        if w.shape != d.shape:
            raise ValueError(f"The standard has {len(w)} age groups but the data has {len(d)}. "
                             "Use the same age groups, or merge the bands.")
        if (w < 0).any() or w.sum() <= 0:
            raise ValueError("Standard weights must be positive.")
        return d, n, w / w.sum()
    return d, n, None


def direct(events, population, weights, level: float = 0.95, per: float = 100_000) -> dict:
    """Directly standardised rate with the Fay-Feuer gamma confidence interval."""
    d, n, w = _arrays(events, population, weights)
    rates = d / n
    dsr = float((w * rates).sum())
    var = float((w ** 2 * d / n ** 2).sum())
    total = float(d.sum())
    a = (1 - level) / 2
    if total == 0:
        lo, hi = 0.0, float(stats.gamma.ppf(1 - a, 1, scale=1.0) * (w / n).max())
    else:
        wmax = float((w / n).max())
        lo = float(stats.gamma.ppf(a, dsr ** 2 / var, scale=var / dsr)) if var > 0 else dsr
        hi = float(stats.gamma.ppf(1 - a, (dsr + wmax) ** 2 / (var + wmax ** 2),
                                   scale=(var + wmax ** 2) / (dsr + wmax))) if var > 0 else dsr
    return {"standardised_rate": dsr * per, "ci": [lo * per, hi * per], "per": per, "events": total,
            "crude_rate": total / float(n.sum()) * per, "age_specific": (rates * per).tolist(),
            "weights": w.tolist(), "level": level}


def compare_direct(events_a, pop_a, events_b, pop_b, weights, level: float = 0.95,
                   per: float = 100_000) -> dict:
    """Two populations on the same standard: rate ratio and rate difference with intervals."""
    a = direct(events_a, pop_a, weights, level, per)
    b = direct(events_b, pop_b, weights, level, per)
    da, na, w = _arrays(events_a, pop_a, weights)
    db, nb, _ = _arrays(events_b, pop_b, weights)
    ra, rb = (w * da / na).sum(), (w * db / nb).sum()
    va, vb = (w ** 2 * da / na ** 2).sum(), (w ** 2 * db / nb ** 2).sum()
    z = stats.norm.ppf(0.5 + level / 2)
    out = {"a": a, "b": b, "level": level}
    diff = ra - rb
    se = math.sqrt(va + vb)
    out["rate_difference"] = {"estimate": diff * per, "ci": [(diff - z * se) * per, (diff + z * se) * per]}
    if ra > 0 and rb > 0:
        lr, se_lr = math.log(ra / rb), math.sqrt(va / ra ** 2 + vb / rb ** 2)
        out["rate_ratio"] = {"estimate": ra / rb, "ci": [math.exp(lr - z * se_lr), math.exp(lr + z * se_lr)]}
        out["p"] = float(2 * stats.norm.sf(abs(lr / se_lr)))
    out["crude_ratio"] = (a["crude_rate"] / b["crude_rate"]) if b["crude_rate"] > 0 else None
    return out


def indirect(events, population, reference_rates, level: float = 0.95) -> dict:
    """Indirect standardisation: observed events against those expected if the population had the
    reference rates in each age group. Standardised mortality (or morbidity) ratio, with the exact
    Poisson interval."""
    d = np.asarray(events, float)
    n = np.asarray(population, float)
    r = np.asarray(reference_rates, float)
    if not (d.shape == n.shape == r.shape) or d.ndim != 1:
        raise ValueError("Events, population and reference rates need the same age groups.")
    if (r < 0).any() or (n <= 0).any() or (d < 0).any():
        raise ValueError("Counts, populations and rates must be positive.")
    obs, exp = float(d.sum()), float((n * r).sum())
    if exp <= 0:
        raise ValueError("No events are expected: the reference rates are all zero.")
    a = (1 - level) / 2
    lo = float(stats.gamma.ppf(a, obs)) / exp if obs > 0 else 0.0
    hi = float(stats.gamma.ppf(1 - a, obs + 1)) / exp
    return {"observed": obs, "expected": exp, "smr": obs / exp, "ci": [lo, hi],
            "p": float(min(1.0, 2 * min(stats.poisson.cdf(obs, exp), stats.poisson.sf(obs - 1, exp)))),
            "level": level}
