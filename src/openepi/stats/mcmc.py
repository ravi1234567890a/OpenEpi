"""Bayesian fitting. Priors are uniform on the search scale: log-uniform for positive quantities,
uniform for shares, between the bounds given to the problem."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.special import logsumexp

from .fitting import FitProblem


@dataclass
class Posterior:
    problem: FitProblem
    #: (chains, draws, free) on the search scale
    chains: np.ndarray
    acceptance: float

    @property
    def flat(self) -> np.ndarray:
        """(free, total draws) on the search scale."""
        return self.chains.reshape(-1, self.chains.shape[-1]).T

    def summary(self) -> dict[str, dict]:
        out = {}
        nat = self.problem.natural(self.flat)
        for i, name in enumerate(self.problem.names):
            q = np.quantile(nat[i], [0.025, 0.25, 0.5, 0.75, 0.975])
            out[name] = {
                "mean": float(nat[i].mean()), "median": float(q[2]),
                "low": float(q[0]), "high": float(q[4]), "q25": float(q[1]), "q75": float(q[3]),
                "rhat": split_rhat(self.chains[:, :, i]), "ess": effective_size(self.chains[:, :, i]),
            }
        return out

    @property
    def converged(self) -> bool:
        return all(s["rhat"] < 1.05 and s["ess"] > 200 for s in self.summary().values())

    def predictive(self, levels=(0.025, 0.25, 0.5, 0.75, 0.975), extra=0, draws=500, seed=0) -> dict:
        """Quantiles of new observations, covering parameter and observation uncertainty."""
        rng = np.random.default_rng(seed)
        th = self.flat[:, rng.integers(0, self.flat.shape[1], draws)]
        y = self.problem.draw_counts(self.problem.predict(th, extra), th, rng)
        return dict(zip(levels, np.quantile(y, levels, axis=1)))


def split_rhat(x: np.ndarray) -> float:
    """Gelman-Rubin R-hat on half-chains; values near 1 mean the chains agree."""
    n = x.shape[1] // 2
    h = np.concatenate([x[:, :n], x[:, n:2 * n]])
    w = h.var(axis=1, ddof=1).mean()
    if w == 0:
        return float("inf")
    return float(np.sqrt(((n - 1) / n * w + h.mean(axis=1).var(ddof=1)) / w))


def effective_size(x: np.ndarray) -> float:
    """Number of independent draws worth of information (Geyer's initial positive sequence)."""
    m, n = x.shape
    c = x - x.mean(axis=1, keepdims=True)
    f = np.fft.rfft(c, 2 * n, axis=1)
    acov = np.fft.irfft(np.abs(f) ** 2, axis=1)[:, :n].mean(axis=0) / n
    w = acov[0] * n / (n - 1)
    var = (n - 1) / n * w + x.mean(axis=1).var(ddof=1)
    if var == 0:
        return 0.0
    rho = 1 - (w - acov) / var
    total = -1.0
    for t in range(0, n - 1, 2):
        pair = rho[t] + rho[t + 1]
        if pair < 0:
            break
        total += 2 * pair
    return float(min(m * n, m * n / max(total, 1e-9)))


def sample(problem: FitProblem, start: np.ndarray, chains: int = 32, iterations: int = 1500,
           burn: float = 0.4, seed: int = 0) -> Posterior:
    """Differential evolution MCMC (ter Braak 2006).

    Chains propose jumps along the difference of two others, which adapts to correlated
    parameters without tuning. All chains advance in one batched simulation.
    """
    rng = np.random.default_rng(seed)
    box, d = problem.box, len(problem.free)
    chains = max(chains, 2 * d + 2)
    # Spread the starting points widely, so agreement between chains later means something.
    x = start[:, None] + 0.08 * (box[:, 1] - box[:, 0])[:, None] * rng.standard_normal((d, chains))
    x = np.clip(x, box[:, :1] + 1e-9, box[:, 1:] - 1e-9)
    ll = problem.log_likelihood(x)
    keep_from = int(iterations * burn)
    kept = np.empty((chains, iterations - keep_from, d))
    accepted = 0
    recent = np.empty((chains, max(1, keep_from // 8)))
    for it in range(iterations):
        # Two distinct partners for each chain, neither being the chain itself.
        a = (np.arange(chains) + rng.integers(1, chains, chains)) % chains
        b = (np.arange(chains) + rng.integers(1, chains, chains)) % chains
        while np.any(a == b):
            b = np.where(a == b, (np.arange(chains) + rng.integers(1, chains, chains)) % chains, b)
        # An occasional full-length jump lets chains hop between separate modes.
        gamma = 1.0 if it % 10 == 9 else 2.38 / np.sqrt(2 * d)
        y = x + gamma * (x[:, a] - x[:, b]) + 1e-4 * rng.standard_normal((d, chains))
        inside = np.all((y >= box[:, :1]) & (y <= box[:, 1:]), axis=0)
        new = problem.log_likelihood(np.where(inside, y, x))
        ok = inside & (np.log(rng.random(chains)) < new - ll)
        x, ll = np.where(ok, y, x), np.where(ok, new, ll)
        if it < keep_from * 7 // 8:
            # During warm-up only, move chains stranded far from the rest next to a good one, as in
            # the DREAM sampler (Vrugt et al. 2009). Doing this later would bias the result.
            k = it % recent.shape[1]
            recent[:, k] = ll
            if k == recent.shape[1] - 1:
                level = recent.mean(axis=1)
                q1, q3 = np.quantile(level, [0.25, 0.75])
                lost = level < q1 - 2 * (q3 - q1)
                if lost.any():
                    source = rng.choice(np.flatnonzero(~lost), lost.sum())
                    x[:, lost], ll[lost] = x[:, source], ll[source]
        if it >= keep_from:
            kept[:, it - keep_from] = x.T
            accepted += ok.sum()
    return Posterior(problem, kept, float(accepted / (chains * (iterations - keep_from))))


def importance_sample(problem: FitProblem, draws=1000, particles=2000, rounds=14, seed=0):
    """Fast approximate posterior by adaptive importance sampling, for studies with many fits.

    Returns ``(theta draws, effective sample size)``. The proposal is a heavy-tailed Student t whose
    location and shape are refitted to the weighted particles in each round.
    """
    rng = np.random.default_rng(seed)
    box, d = problem.box, len(problem.free)
    x = box[:, :1] + rng.random((d, particles)) * (box[:, 1:] - box[:, :1])
    logq = np.zeros(particles)
    for r in range(rounds):
        inside = np.all((x >= box[:, :1]) & (x <= box[:, 1:]), axis=0)
        ll = np.where(inside, problem.log_likelihood(np.clip(x, box[:, :1], box[:, 1:])), -np.inf)
        logw = ll - logq
        w = np.exp(logw - logsumexp(logw))
        ess = 1 / np.sum(w**2)
        if r == rounds - 1:
            break
        # With very uneven weights, flatten them first so that the proposal does not collapse.
        lo, hi = 0.0, 1.0
        ww = w
        if ess < 0.05 * particles:
            for _ in range(30):
                mid = (lo + hi) / 2
                ww = np.exp(mid * logw - logsumexp(mid * logw))
                lo, hi = (mid, hi) if 1 / np.sum(ww**2) > 0.05 * particles else (lo, mid)
        mean = x @ ww
        c = x - mean[:, None]
        cov = (c * ww) @ c.T
        chol = np.linalg.cholesky(1.3 * cov + 1e-8 * np.eye(d))
        nu = 5
        z = rng.standard_normal((d, particles)) / np.sqrt(rng.chisquare(nu, particles) / nu)
        x = mean[:, None] + chol @ z
        logq = -(nu + d) / 2 * np.log1p(np.sum(z**2, axis=0) / nu)
    return x[:, rng.choice(particles, draws, p=w)], float(ess)
