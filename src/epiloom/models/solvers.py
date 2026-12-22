"""Numerical integrators for initial value problems.

``euler`` and ``rk4`` take fixed steps, ``dopri5`` is an adaptive Dormand-Prince 5(4) method, and
``lsoda`` hands over to SciPy as an independent reference. The tests check each one's order of
convergence and its agreement with ``lsoda``.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from scipy.integrate import solve_ivp

METHODS = ("dopri5", "rk4", "euler", "lsoda")

_C = np.array([0, 1 / 5, 3 / 10, 4 / 5, 8 / 9, 1, 1])
_A = [
    [],
    [1 / 5],
    [3 / 40, 9 / 40],
    [44 / 45, -56 / 15, 32 / 9],
    [19372 / 6561, -25360 / 2187, 64448 / 6561, -212 / 729],
    [9017 / 3168, -355 / 33, 46732 / 5247, 49 / 176, -5103 / 18656],
    [35 / 384, 0, 500 / 1113, 125 / 192, -2187 / 6784, 11 / 84],
]
_B5 = np.array([35 / 384, 0, 500 / 1113, 125 / 192, -2187 / 6784, 11 / 84, 0])
_B4 = np.array([5179 / 57600, 0, 7571 / 16695, 393 / 640, -92097 / 339200, 187 / 2100, 1 / 40])


def _fixed(f, y, a, b, dt, order):
    steps = max(1, int(np.ceil((b - a) / dt - 1e-9)))
    h = (b - a) / steps
    for k in range(steps):
        t = a + k * h
        k1 = f(t, y)
        if order == 1:
            y = y + h * k1
        else:
            k2 = f(t + h / 2, y + h / 2 * k1)
            k3 = f(t + h / 2, y + h / 2 * k2)
            k4 = f(t + h, y + h * k3)
            y = y + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    return y


def _dopri5(f, y0, grid, rtol, atol, max_steps=200_000):
    out = np.empty((len(grid),) + y0.shape)
    out[0] = y = y0
    t = grid[0]
    k1 = f(t, y)
    scale = atol + rtol * np.abs(y)
    d0, d1 = np.max(np.abs(y) / scale), np.max(np.abs(k1) / scale)
    h = min(0.01 * d0 / d1 if d1 > 1e-12 else 0.1, grid[-1] - t)
    steps = 0
    for j, target in enumerate(grid[1:], start=1):
        while t < target:
            steps += 1
            if steps > max_steps:
                raise RuntimeError("The solver needed too many steps; check the parameters.")
            # Stop exactly on each output time, but keep the natural step size for afterwards.
            clipped = t + h >= target
            hh = target - t if clipped else h
            k = [k1]
            for i in range(1, 7):
                k.append(f(t + _C[i] * hh, y + hh * sum(a * kk for a, kk in zip(_A[i], k))))
            y5 = y + hh * sum(b * kk for b, kk in zip(_B5, k))
            e = hh * sum((b5 - b4) * kk for b5, b4, kk in zip(_B5, _B4, k))
            err = np.max(np.abs(e) / (atol + rtol * np.maximum(np.abs(y), np.abs(y5))))
            if not np.isfinite(err):
                raise RuntimeError("The solution became non-finite; check the parameters.")
            factor = 5.0 if err == 0 else min(5.0, max(0.2, 0.9 * err ** -0.2))
            if err <= 1:
                t = target if clipped else t + hh
                y, k1 = y5, k[6]
                h = max(h, hh * factor) if clipped else hh * factor
            else:
                h = hh * factor
        out[j] = y
    return out


def integrate(
    f: Callable, y0: np.ndarray, grid: np.ndarray, method="dopri5", dt=0.25, rtol=1e-7, atol=1e-7
) -> np.ndarray:
    """Return y at every point of ``grid``, which starts at the initial time."""
    if method == "dopri5":
        return _dopri5(f, y0, grid, rtol, atol)
    if method in ("rk4", "euler"):
        if dt <= 0:
            raise ValueError("Step size must be positive.")
        out = [y0]
        for a, b in zip(grid[:-1], grid[1:]):
            out.append(_fixed(f, out[-1], a, b, dt, 1 if method == "euler" else 4))
        return np.array(out)
    if method == "lsoda":
        sol = solve_ivp(lambda t, y: f(t, y.reshape(y0.shape)).ravel(), (grid[0], grid[-1]),
                        y0.ravel(), t_eval=grid, method="LSODA", rtol=rtol, atol=atol)
        if not sol.success:
            raise RuntimeError(sol.message)
        return sol.y.T.reshape((len(grid),) + y0.shape)
    raise ValueError(f"Unknown method '{method}'. Choose from {', '.join(METHODS)}.")
