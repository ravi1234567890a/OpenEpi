"""Fitting compartmental models to case counts by maximum likelihood.

Counts follow a negative binomial around the model's prediction, with the dispersion estimated
too. A Poisson likelihood is available, but outbreak counts are usually more variable than it
allows, which makes its intervals too narrow.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import minimize
from scipy.special import gammaln
from scipy.stats import chi2, qmc

from ..models.analysis import basic_reproduction_number
from ..models.core import CompartmentModel, Intervention, simulate

#: Free quantities that are not model parameters.
EXTRAS = {
    "initial_infected": "People infectious at the start",
    "population": "Effective population at risk",
    "reporting": "Share of cases that are reported",
    "immune_fraction": "Share immune at the start",
    "control_reduction": "Drop in transmission after control measures began",
    "dispersion": "Negative binomial dispersion (smaller means noisier)",
    "autocorrelation": "How much of one period's departure from the model carries into the next",
}
_SHARES = {"reporting", "immune_fraction", "control_reduction", "fatality", "asymptomatic",
           "relative_infectiousness", "high_fraction", "autocorrelation"}
#: Floor for counts in the autoregressive term, so a zero does not send the log to minus infinity
#: (the constant c of Zeger and Qaqish 1988).
_AR_FLOOR = 0.5


@dataclass(frozen=True)
class Free:
    """A quantity to estimate, searched between ``low`` and ``high``."""

    name: str
    low: float
    high: float

    @property
    def log(self) -> bool:
        return self.name not in _SHARES and self.low > 0

    def __post_init__(self):
        if not self.high > self.low >= 0:
            raise ValueError(f"'{self.name}' needs 0 <= low < high.")

    def bounds(self):
        return (np.log(self.low), np.log(self.high)) if self.log else (self.low, self.high)


@dataclass
class FitProblem:
    model: CompartmentModel
    counts: np.ndarray
    #: Days between observations.
    interval: float
    #: "incidence": new cases per interval. "prevalence": people in compartment I at each time.
    kind: str
    free: Sequence[Free]
    fixed: Mapping[str, float] = field(default_factory=dict)
    #: Day (from the start of the data) when control measures began, if any.
    control_day: float | None = None
    likelihood: str = "negbin"
    #: Fixed solver step in days; chosen from the fastest process in the search range if omitted.
    dt: float | None = None

    def __post_init__(self):
        self.counts = np.asarray(self.counts, dtype=float)
        self.fixed = dict(self.fixed)
        self.free = list(self.free)
        if self.kind not in ("incidence", "prevalence"):
            raise ValueError("Kind must be 'incidence' or 'prevalence'.")
        if self.kind == "prevalence" and not self.model.has("I"):
            raise ValueError(f"{self.model.name} has no single infectious compartment to compare "
                             "with prevalence data.")
        if self.likelihood not in ("negbin", "poisson", "negbin_ar"):
            raise ValueError("Likelihood must be 'negbin', 'negbin_ar' or 'poisson'.")
        if np.any(self.counts[~np.isnan(self.counts)] < 0):
            raise ValueError("Counts cannot be negative.")
        if np.sum(~np.isnan(self.counts)) < 4:
            raise ValueError("Need at least four observations to fit a model.")
        names = [f.name for f in self.free]
        if len(set(names)) != len(names) or set(names) & set(self.fixed):
            raise ValueError("Each quantity can be listed once, as either free or fixed.")
        known = set(self.model.defaults) | set(EXTRAS)
        if not (set(names) | set(self.fixed)) <= known:
            raise ValueError(f"Unknown quantity: {sorted((set(names) | set(self.fixed)) - known)}.")
        if self.likelihood != "poisson" and "dispersion" not in names and "dispersion" not in self.fixed:
            self.free.append(Free("dispersion", 0.1, 1000.0))
        if self.likelihood == "poisson":
            self.free = [f for f in self.free if f.name != "dispersion"]
        if (self.likelihood == "negbin_ar" and "autocorrelation" not in names
                and "autocorrelation" not in self.fixed):
            self.free.append(Free("autocorrelation", 0.0, 0.95))
        if self.likelihood != "negbin_ar":
            self.free = [f for f in self.free if f.name != "autocorrelation"]
        names = [f.name for f in self.free]
        for need in ("population", "initial_infected"):
            if need not in names and need not in self.fixed:
                raise ValueError(f"'{need}' must be either free or fixed.")
        if "control_reduction" in names and self.control_day is None:
            raise ValueError("Estimating control_reduction needs the day control began.")
        if self.dt is None:
            low = {**self.model.defaults, **self.fixed, **{f.name: f.low for f in self.free}}
            high = {**self.model.defaults, **self.fixed, **{f.name: f.high for f in self.free}}
            shortest = min(v for k, v in low.items()
                           if k in self.model.defaults and self.model.parameter(k).unit == "days")
            fastest = high.get("beta", high.get("biting_rate", 1.0))
            self.dt = float(np.clip(min(shortest / 2, 1 / fastest), 0.25, 1.0))

    @property
    def names(self) -> list[str]:
        return [f.name for f in self.free]

    @property
    def box(self) -> np.ndarray:
        return np.array([f.bounds() for f in self.free])

    def natural(self, theta) -> np.ndarray:
        """From the search scale (log for positive quantities) back to natural units."""
        out = np.array(theta, dtype=float)
        for i, f in enumerate(self.free):
            if f.log:
                out[i] = np.exp(out[i])
        return out

    def values(self, theta) -> dict:
        return {**self.fixed, **dict(zip(self.names, self.natural(theta)))}

    def predict(self, theta, extra: int = 0) -> np.ndarray:
        """Expected counts for ``theta`` of shape (free,) or (free, batch), plus ``extra`` steps."""
        v = self.values(np.asarray(theta, dtype=float))
        mp = {k: x for k, x in v.items() if k in self.model.defaults}
        pop = np.asarray(v["population"], dtype=float)
        # A trial with more initial infections than people is meaningless; cap it.
        i0 = np.minimum(v["initial_infected"], 0.99 * pop)
        batch = np.asarray(theta).shape[1:]
        state = self.model.initial_state(np.broadcast_to(pop, batch), np.broadcast_to(i0, batch), mp,
                                         v.get("immune_fraction", 0.0))
        n = len(self.counts) + extra
        edges = np.arange(n + 1 if self.kind == "incidence" else n) * self.interval
        controls = []
        if self.control_day is not None and "control_reduction" in v:
            controls = [Intervention(self.control_day, np.inf, v["control_reduction"])]
        tr = simulate(self.model, mp, state, edges, controls, method="rk4", dt=self.dt)
        mu = tr.incidence if self.kind == "incidence" else tr["I"]
        return np.maximum(mu * v.get("reporting", 1.0), 1e-9)

    def carried(self, mu, theta, y=None) -> np.ndarray:
        """Expected counts after the autoregressive term: each period's departure from the model
        carries into the next, mu*[t] = mu[t] (y*[t-1] / mu[t-1]) ^ rho with y* = max(y, c)
        (a Markov regression model, Zeger and Qaqish 1988). Unchanged for other likelihoods."""
        if self.likelihood != "negbin_ar":
            return mu
        rho = np.asarray(self.values(theta)["autocorrelation"], dtype=float)
        y = self.counts if y is None else y
        y = np.asarray(y, dtype=float).reshape((-1,) + (1,) * (mu.ndim - 1))
        n = min(len(y), len(mu))
        prev = np.log(np.maximum(y[: n - 1], _AR_FLOOR)) - np.log(mu[: n - 1])
        prev = np.where(np.isnan(prev), 0.0, prev)
        out = mu.copy()
        out[1:n] = mu[1:n] * np.exp(rho * prev)
        return out

    def log_likelihood(self, theta) -> np.ndarray:
        with np.errstate(over="ignore", invalid="ignore"):
            mu = self.carried(self.predict(theta), theta)
            y = self.counts.reshape((-1,) + (1,) * (mu.ndim - 1))
            if self.likelihood == "poisson":
                ll = y * np.log(mu) - mu - gammaln(y + 1)
            else:
                k = self.values(theta)["dispersion"]
                ll = (gammaln(y + k) - gammaln(k) - gammaln(y + 1)
                      + k * np.log(k / (k + mu)) + y * np.log(mu / (k + mu)))
        total = np.nansum(np.where(np.isnan(y), 0.0, ll), axis=0)
        return np.where(np.isfinite(total), total, -1e12)

    def draw_counts(self, mu, theta, rng) -> np.ndarray:
        """Random observations around the expected counts. With the autoregressive likelihood
        each period is drawn given the one drawn before it."""
        if self.likelihood == "poisson":
            return rng.poisson(mu).astype(float)
        k = self.values(theta)["dispersion"]
        if self.likelihood != "negbin_ar":
            return rng.poisson(rng.gamma(k, mu / k)).astype(float)
        rho = np.asarray(self.values(theta)["autocorrelation"], dtype=float)
        out = np.empty_like(np.asarray(mu, dtype=float))
        m = mu[0]
        for t in range(len(mu)):
            if t:
                m = mu[t] * np.exp(rho * (np.log(np.maximum(out[t - 1], _AR_FLOOR))
                                          - np.log(mu[t - 1])))
            out[t] = rng.poisson(rng.gamma(k, m / k))
        return out


@dataclass
class Fit:
    problem: FitProblem
    theta: np.ndarray
    log_likelihood: float
    #: Best likelihood reached from each starting point; agreement suggests a global optimum.
    starts: list[float]

    @property
    def estimates(self) -> dict[str, float]:
        return {k: float(v) for k, v in zip(self.problem.names, self.problem.natural(self.theta))}

    @property
    def n_observations(self) -> int:
        return int(np.sum(~np.isnan(self.problem.counts)))

    @property
    def aic(self) -> float:
        return 2 * len(self.theta) - 2 * self.log_likelihood

    @property
    def aicc(self) -> float | None:
        """AIC corrected for small samples; undefined when there are too few observations."""
        k, n = len(self.theta), self.n_observations
        return self.aic + 2 * k * (k + 1) / (n - k - 1) if n > k + 1 else None

    @property
    def bic(self) -> float:
        return len(self.theta) * np.log(self.n_observations) - 2 * self.log_likelihood

    @property
    def at_bounds(self) -> list[str]:
        """Quantities that hit the edge of their range, a sign the data cannot pin them down."""
        lo, hi = self.problem.box.T
        tol = 1e-3 * (hi - lo)
        return [n for n, x, a, b in zip(self.problem.names, self.theta, lo + tol, hi - tol)
                if x <= a or x >= b]

    @property
    def r0(self) -> float:
        v = self.problem.values(self.theta)
        return basic_reproduction_number(
            self.problem.model, {k: x for k, x in v.items() if k in self.problem.model.defaults})


def _maximise(problem: FitProblem, start, box, hold=None):
    """L-BFGS-B with central differences evaluated in one batched simulation."""
    d = len(start)
    active = [i for i in range(d) if i != hold]
    h = 1e-5

    def objective(z):
        x = np.repeat(np.asarray(start, dtype=float)[:, None], 2 * len(active) + 1, axis=1)
        for a, i in enumerate(active):
            x[i] = z[a]
        for a, i in enumerate(active):
            # Stay inside the box: a share cannot exceed 1, even for a derivative.
            x[i, 1 + 2 * a] = min(z[a] + h, box[i, 1])
            x[i, 2 + 2 * a] = max(z[a] - h, box[i, 0])
        ll = problem.log_likelihood(x)
        width = np.array([x[i, 1 + 2 * a] - x[i, 2 + 2 * a] for a, i in enumerate(active)])
        return -ll[0], -(ll[1::2] - ll[2::2]) / width

    r = minimize(objective, np.asarray(start)[active], jac=True, method="L-BFGS-B",
                 bounds=box[active], options={"maxiter": 300})
    x = np.array(start, dtype=float)
    x[active] = r.x
    return x, -float(r.fun)


def fit(problem: FitProblem, starts: int = 6, screen: int = 2048, seed: int = 0) -> Fit:
    """Maximum likelihood from the best few of ``screen`` points spread over the search box."""
    box = problem.box
    pts = qmc.LatinHypercube(len(box), rng=np.random.default_rng(seed)).random(screen)
    pts = (box[:, 0] + pts * (box[:, 1] - box[:, 0])).T
    order = np.argsort(-problem.log_likelihood(pts))[:starts]
    runs = [_maximise(problem, pts[:, i], box) for i in order]
    best = max(runs, key=lambda r: r[1])
    return Fit(problem, best[0], best[1], sorted((r[1] for r in runs), reverse=True))


def profile(result: Fit, name: str, points: int = 21, level: float = 0.95) -> dict:
    """Profile likelihood: re-optimise everything else with ``name`` held at each value.

    A side of the interval is ``None`` when the likelihood never drops far enough inside the search
    range, meaning the data do not bound the quantity on that side.
    """
    pr, i = result.problem, result.problem.names.index(name)
    box, cut = pr.box, result.log_likelihood - chi2.ppf(level, 1) / 2
    found: list[tuple[float, float]] = [(result.theta[i], result.log_likelihood)]
    ends: list[float | None] = []
    for sign, edge in ((-1, box[i, 0]), (1, box[i, 1])):
        x, prev = result.theta.copy(), (result.theta[i], result.log_likelihood)
        step, end = 0.02 * (box[i, 1] - box[i, 0]) / 4, None
        for _ in range(points * 2):
            target = prev[0] + sign * step
            target = max(target, edge) if sign < 0 else min(target, edge)
            if target == prev[0]:
                break
            trial = x.copy()
            trial[i] = target
            trial, ll = _maximise(pr, trial, box, hold=i)
            found.append((target, ll))
            if ll < cut:
                w = (prev[1] - cut) / (prev[1] - ll) if prev[1] > ll else 0.0
                end = prev[0] + w * (target - prev[0])
                break
            # Lengthen the stride while the likelihood is flat.
            step *= 1.6 if prev[1] - ll < 0.3 else 1.0
            x, prev = trial, (target, ll)
        ends.append(end)
    found.sort()
    back = np.exp if pr.free[i].log else (lambda z: z)
    return {
        "name": name, "level": level, "threshold": float(cut),
        "values": [float(back(v)) for v, _ in found],
        "log_likelihood": [float(ll) for _, ll in found],
        "low": None if ends[0] is None else float(back(ends[0])),
        "high": None if ends[1] is None else float(back(ends[1])),
    }
