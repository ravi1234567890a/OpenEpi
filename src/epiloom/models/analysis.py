"""Quantities that follow from a model's equations: R0, final size, herd immunity, growth rate."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
from scipy.optimize import brentq

from .core import CompartmentModel


def _jacobian(f, x, h=1e-4):
    return np.array([(f(x + h * e) - f(x - h * e)) / (2 * h) for e in np.eye(len(x))]).T


def _linearise(model: CompartmentModel, params):
    """Split the infected subsystem at the disease-free state into new infections F and the rest V."""
    p = model.complete(params)
    # With a population of 1 the compartments are fractions; rates are homogeneous of degree one.
    x0 = model.initial_state(1.0, 0.0, p)
    idx = [model.compartments.index(c) for c in model.infected]
    s = model.stoichiometry[idx]
    new = np.array([r.infection for r in model.reactions])

    def part(mask):
        def f(z):
            x = x0.copy()
            x[idx] = z
            return (s * mask) @ model.rates(x, p)
        return _jacobian(f, np.zeros(len(idx)))

    return part(new), -part(~new)


def basic_reproduction_number(model: CompartmentModel, params: Mapping[str, float]) -> float:
    """R0 as the spectral radius of the next-generation matrix F V^-1 (van den Driessche & Watmough)."""
    f, v = _linearise(model, params)
    return float(np.max(np.abs(np.linalg.eigvals(f @ np.linalg.inv(v)))))


def growth_rate(model: CompartmentModel, params: Mapping[str, float]) -> float:
    """Early exponential growth rate per day, in a fully susceptible population."""
    f, v = _linearise(model, params)
    return float(np.max(np.linalg.eigvals(f - v).real))


def final_size(r0: float) -> float:
    """Share ever infected in a homogeneous closed epidemic: z = 1 - exp(-R0 z)."""
    if r0 <= 1:
        return 0.0
    return float(brentq(lambda z: 1 - np.exp(-r0 * z) - z, 1e-9 if r0 > 1.001 else 1e-12, 1.0))


def herd_immunity_threshold(r0: float) -> float:
    return max(0.0, 1.0 - 1.0 / r0) if r0 > 0 else 0.0


def summary(model: CompartmentModel, params: Mapping[str, float]) -> dict:
    r0 = basic_reproduction_number(model, params)
    g = growth_rate(model, params)
    # The final size relation holds for any distribution of stage lengths (Ma & Earn 2006), so the
    # staged SEIR keeps it.
    base, *added = model.key.split("+")
    homogeneous = base in ("sir", "seir", "seir_gamma") and all(a.startswith("stages") for a in added)
    return {
        "r0": r0,
        "growth_rate": g,
        "doubling_time": float(np.log(2) / g) if g > 1e-9 else None,
        # These two formulas assume homogeneous mixing and lasting immunity.
        "herd_immunity_threshold": herd_immunity_threshold(r0) if homogeneous else None,
        "final_size": final_size(r0) if homogeneous else None,
    }
