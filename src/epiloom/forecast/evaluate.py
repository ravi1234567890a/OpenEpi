"""Rolling-origin evaluation: forecast from many past dates, each time using only earlier data."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..stats.metrics import LEVELS, interval_coverage, wis
from .methods import ensemble, forecast


def score(y_true, q) -> dict:
    return {"wis": float(wis(y_true, q)), "error": float(abs(y_true - q[len(LEVELS) // 2])),
            "cover50": bool(interval_coverage(y_true, q, 0.5)),
            "cover95": bool(interval_coverage(y_true, q, 0.95))}


def evaluate_rolling(y, methods, origins, horizon=4, seed=0, with_ensemble=True, history=None,
                     **options) -> list[dict]:
    """Score each method at each origin (the number of observations known when forecasting)."""
    y = np.asarray(y, dtype=float)
    rows = []
    for o in origins:
        past = y[max(0, o - history) if history else 0:o]
        qs = {m: forecast(m, past, horizon, seed=seed + o, **options) for m in methods}
        if with_ensemble and len(methods) > 1:
            qs["ensemble"] = ensemble(list(qs.values()))
        for m, q in qs.items():
            for h in range(horizon):
                if o + h < len(y) and not np.isnan(y[o + h]):
                    rows.append({"method": m, "origin": int(o), "horizon": h + 1,
                                 "observed": float(y[o + h]), "median": float(q[h, 11]),
                                 "low": float(q[h, 1]), "high": float(q[h, -2]),
                                 **score(y[o + h], q[h])})
    return rows


def relative_skill(d: pd.DataFrame, base="persistence", unit="series") -> pd.DataFrame:
    """Per-unit mean WIS divided by the baseline's, on the same forecasts."""
    m = d.pivot_table(index=unit, columns="method", values="wis", aggfunc="mean")
    return m.div(m[base], axis=0)


def summarise(rows, base="persistence") -> list[dict]:
    d = pd.DataFrame(rows)
    out = []
    for m, g in d.groupby("method", sort=False):
        out.append({"method": m, "forecasts": len(g), "wis": float(g.wis.mean()),
                    "mae": float(g.error.mean()), "cover50": float(g.cover50.mean()),
                    "cover95": float(g.cover95.mean())})
    b = next((r["wis"] for r in out if r["method"] == base), None)
    for r in out:
        r["relative_wis"] = r["wis"] / b if b else None
    return out
