"""Growth rate, doubling time, R from growth, delay distributions and nowcasting."""

from __future__ import annotations

import math

import numpy as np
from scipy import optimize, special, stats

DISTRIBUTIONS = ("lognormal", "gamma", "weibull")


# ------------------------------------------------------------------ growth rate ----------------

def fit_growth(counts, start: int = 0, end: int | None = None, level: float = 0.95,
               method: str = "quasi") -> dict:
    """Exponential growth rate of daily counts with a log link.

    ``method="quasi"``: quasi-Poisson regression by iteratively reweighted least squares, with the
    dispersion from the Pearson residuals and a t-based Wald interval. It is an approximation: in
    simulation its interval covered 87 to 95% (see ``growth_coverage``).

    ``method="negbin"``: negative binomial regression by maximum likelihood, with the dispersion
    estimated jointly and a profile-likelihood interval for the growth rate.
    """
    if method not in ("quasi", "negbin"):
        raise ValueError("Method must be 'quasi' or 'negbin'.")
    y_all = np.asarray(counts, float)
    if not np.all(np.isfinite(y_all)) or (y_all < 0).any():
        raise ValueError("Counts must be non-negative numbers.")
    end = len(y_all) if end is None else end
    if not (0 <= start < end <= len(y_all)):
        raise ValueError("The fitting window is outside the data.")
    y = y_all[start:end]
    n = len(y)
    if n < 4:
        raise ValueError("At least 4 days are needed to estimate a growth rate.")
    if y.sum() < 10:
        raise ValueError("There are fewer than 10 cases in the window, too few for a stable fit.")
    t = np.arange(n, dtype=float)
    X = np.column_stack([np.ones(n), t - t.mean()])
    mu = y + 0.5
    beta = np.array([math.log(mu.mean()), 0.0])
    for _ in range(100):
        eta = X @ beta
        mu = np.exp(np.clip(eta, -30, 30))
        z = eta + (y - mu) / mu
        W = mu
        new = np.linalg.solve(X.T @ (W[:, None] * X), X.T @ (W * z))
        if np.max(np.abs(new - beta)) < 1e-10:
            beta = new
            break
        beta = new
    mu = np.exp(X @ beta)
    pear = np.sum((y - mu) ** 2 / mu) / (n - 2)
    phi = max(pear, 1.0)
    cov = phi * np.linalg.inv(X.T @ (mu[:, None] * X))
    r, se = float(beta[1]), float(math.sqrt(cov[1, 1]))
    q = stats.t.ppf(0.5 + level / 2, n - 2)
    lo, hi = r - q * se, r + q * se
    if method == "negbin":
        r, lo, hi, mu, phi, se = _negbin_growth(y, X, beta, level)

    def doubling(rate):
        return math.log(2) / rate if rate > 0 else (-math.log(2) / rate if rate < 0 else math.inf)

    return {
        "growth_rate": r, "ci": [lo, hi], "se": se, "dispersion": phi, "days": n,
        "cases_in_window": int(y.sum()), "level": level,
        "direction": "growing" if lo > 0 else "declining" if hi < 0 else "no clear trend",
        "doubling_time": doubling(r) if r > 0 else None,
        "halving_time": doubling(r) if r < 0 else None,
        "doubling_time_ci": [doubling(hi), doubling(lo)] if lo > 0 else None,
        "fitted": mu.tolist(), "start": start, "end": end,
        "weekly_change": math.expm1(7 * r), "method": method,
    }


def _nb_loglik(y, mu, k):
    from scipy.special import gammaln

    return np.sum(gammaln(y + k) - gammaln(k) - gammaln(y + 1)
                  + k * np.log(k / (k + mu)) + y * np.log(np.maximum(mu, 1e-300) / (k + mu)))


def _negbin_growth(y, X, start, level):
    """Negative binomial log-linear fit; profile-likelihood interval for the slope."""
    from scipy.optimize import brentq, minimize

    def nll(th, slope=None):
        b0, b1, logk = (th[0], slope, th[1]) if slope is not None else th
        mu = np.exp(np.clip(b0 + b1 * X[:, 1], -30, 30))
        return -_nb_loglik(y, mu, math.exp(logk))

    best = minimize(nll, [start[0], start[1], math.log(10.0)], method="Nelder-Mead",
                    options={"xatol": 1e-9, "fatol": 1e-10, "maxiter": 20_000})
    best = minimize(nll, best.x, method="BFGS")
    b0, r, logk = best.x
    top = -best.fun
    cut = stats.chi2.ppf(level, 1) / 2

    def drop(slope):
        inner = minimize(lambda th: nll(th, slope), [b0, logk], method="Nelder-Mead",
                         options={"xatol": 1e-9, "fatol": 1e-10, "maxiter": 20_000})
        return top + inner.fun - cut

    # Step out from the estimate until the likelihood has fallen enough, then solve.
    step = max(abs(r), 0.01) * 0.25 + 1e-3
    ends = []
    for sign in (-1, 1):
        a, b = r, r + sign * step
        for _ in range(60):
            if drop(b) > 0:
                break
            a, b = b, b + sign * step
            step *= 1.5
        ends.append(brentq(drop, min(a, b), max(a, b)) if drop(b) > 0 else math.inf * sign)
    mu = np.exp(b0 + r * X[:, 1])
    k = math.exp(logk)
    se = (ends[1] - ends[0]) / (2 * stats.norm.ppf(0.5 + level / 2))
    # Report the dispersion on the same scale as the quasi-Poisson one: variance over mean.
    return float(r), float(ends[0]), float(ends[1]), mu, float(1 + mu.mean() / k), float(se)


def growth_coverage(method: str = "quasi", rate: float = 0.08, start_level: float = 20.0,
                    days: int = 21, dispersion: float = 10.0, runs: int = 300,
                    level: float = 0.95, seed: int = 0) -> dict:
    """How often the interval holds the true growth rate, on simulated negative binomial counts.

    This is how far off the quasi-Poisson approximation is, measured rather than assumed.
    """
    rng = np.random.default_rng(seed)
    t = np.arange(days)
    hit = 0
    width = []
    for _ in range(runs):
        mu = start_level * np.exp(rate * t)
        y = rng.poisson(rng.gamma(dispersion, mu / dispersion))
        g = fit_growth(y, level=level, method=method)
        hit += g["ci"][0] <= rate <= g["ci"][1]
        width.append(g["ci"][1] - g["ci"][0])
    return {"method": method, "coverage": hit / runs, "nominal": level, "runs": runs,
            "mean_width": float(np.mean(width))}


def r_from_growth_gamma(r: float, shape: float, scale: float) -> float:
    """Wallinga-Lipsitch: R = 1 / M(-r), here for a gamma generation interval."""
    if shape <= 0 or scale <= 0:
        raise ValueError("The generation interval needs a positive shape and scale.")
    base = 1.0 + r * scale
    if base <= 0:
        return 0.0
    return base ** shape


def r_from_growth_seir(r: float, latent: float, infectious: float) -> float:
    """R of an SEIR model from its growth rate: (1 + r*latent)(1 + r*infectious)."""
    return (1 + r * latent) * (1 + r * infectious)


def r_from_growth_staged(r: float, latent: float, infectious: float,
                        latent_stages: int = 1, infectious_stages: int = 1) -> float:
    """R of an SEIR model whose stages have gamma (Erlang) shapes with the given numbers of steps.

    The generation interval is the latent period plus the time of infection within the infectious
    period, so R = 1 / M(-r) = (1 + r*L/m)^m * r*D / (1 - (1 + r*D/n)^-n). With one step each this
    is the plain SEIR formula. Fewer, less variable stages give a larger R for the same growth.
    """
    m, n = int(latent_stages), int(infectious_stages)
    if m < 1 or n < 1 or latent < 0 or infectious <= 0:
        raise ValueError("Need at least one step per stage and positive periods.")
    if abs(r) < 1e-12:
        return 1.0
    base = 1 + r * infectious / n
    if base <= 0 or 1 + r * latent / m <= 0:
        return 0.0
    return (1 + r * latent / m) ** m * r * infectious / (1 - base ** -n)


def reproduction_from_growth(growth: dict, gi_mean: float, gi_sd: float,
                             latent: float | None = None, infectious: float | None = None) -> dict:
    if gi_mean <= 0 or gi_sd <= 0:
        raise ValueError("The generation interval needs a positive mean and standard deviation.")
    shape, scale = (gi_mean / gi_sd) ** 2, gi_sd ** 2 / gi_mean
    r, lo, hi = growth["growth_rate"], *growth["ci"]
    out = {"gi_mean": gi_mean, "gi_sd": gi_sd,
           "gamma": {"estimate": r_from_growth_gamma(r, shape, scale),
                     "ci": [r_from_growth_gamma(lo, shape, scale), r_from_growth_gamma(hi, shape, scale)]}}
    if latent and infectious:
        out["seir"] = {"estimate": r_from_growth_seir(r, latent, infectious),
                       "ci": [r_from_growth_seir(lo, latent, infectious),
                              r_from_growth_seir(hi, latent, infectious)]}
    out["note"] = ("R follows from the growth rate and an assumed generation interval; a wider or "
                   "longer interval means a larger R for the same growth. The interval covers growth "
                   "rate uncertainty only, not uncertainty in the interval itself.")
    return out


# ------------------------------------------------------------------ delay distributions --------

def _dist(name: str, p):
    if name == "lognormal":
        return stats.lognorm(s=p[1], scale=math.exp(p[0]))
    if name == "gamma":
        return stats.gamma(a=p[0], scale=p[1])
    return stats.weibull_min(c=p[0], scale=p[1])


def _start(name: str, mid: np.ndarray):
    m, v = mid.mean(), max(mid.var(), 1e-6)
    if name == "lognormal":
        lm = np.log(mid)
        return np.array([lm.mean(), max(lm.std(), 0.1)])
    if name == "gamma":
        return np.array([m * m / v, v / m])
    return np.array([1.5, m / 0.9])


def _cdf(name, p, x):
    """Distribution functions written out, because this sits in the optimiser's inner loop."""
    if name == "lognormal":
        with np.errstate(divide="ignore"):
            return special.ndtr((np.log(np.maximum(x, 1e-300)) - p[0]) / p[1])
    if name == "gamma":
        return special.gammainc(p[0], np.maximum(x, 0) / p[1])
    return -np.expm1(-((np.maximum(x, 0) / p[1]) ** p[0]))


def _nll(theta, name, lo, hi):
    p = np.exp(theta) if name != "lognormal" else np.array([theta[0], math.exp(theta[1])])
    prob = _cdf(name, p, hi) - _cdf(name, p, lo)
    return -np.sum(np.log(np.maximum(prob, 1e-300)))


def _to_theta(name, p):
    return np.array([p[0], math.log(p[1])]) if name == "lognormal" else np.log(p)


def _from_theta(name, th):
    return np.array([th[0], math.exp(th[1])]) if name == "lognormal" else np.exp(th)


def fit_delay_once(delays, name: str, width: float, start=None, tight: bool = True):
    d = np.asarray(delays, float)
    lo = np.maximum(d - width / 2, 0.0) if width else d.copy()
    hi = d + width / 2 if width else d + 1e-6
    # a delay of zero days observed to the day lies in [0, width/2 + ...]; keep the interval positive
    hi = np.maximum(hi, lo + 1e-3)
    mid = np.maximum(d, 0.05) + (0 if not width else 0)
    th0 = _to_theta(name, _start(name, mid)) if start is None else _to_theta(name, start)
    tol = {"xatol": 1e-7, "fatol": 1e-9} if tight else {"xatol": 1e-4, "fatol": 1e-6}
    res = optimize.minimize(_nll, th0, args=(name, lo, hi), method="Nelder-Mead",
                            options={**tol, "maxiter": 4000})
    p = _from_theta(name, res.x)
    return p, float(res.fun)


def _summary(name, p):
    d = _dist(name, p)
    return {"mean": float(d.mean()), "sd": float(d.std()), "median": float(d.median()),
            "q95": float(d.ppf(0.95)), "q99": float(d.ppf(0.99))}


PARAM_NAMES = {"lognormal": ("meanlog", "sdlog"), "gamma": ("shape", "scale"),
               "weibull": ("shape", "scale")}


def fit_delay(delays, family: str = "lognormal", width: float = 1.0, bootstrap: int = 200,
              seed: int = 1, level: float = 0.95) -> dict:
    """Fit a delay such as the incubation period or serial interval to observed delays.

    ``width`` is the rounding of the data: delays recorded in whole days are really anywhere within
    a day, which matters when delays are short. Treating them as exact biases the spread. The fit is
    by maximum likelihood on those intervals; confidence intervals come from a bootstrap.
    """
    d = np.asarray(delays, float)
    d = d[np.isfinite(d)]
    if len(d) < 5:
        raise ValueError("At least 5 delays are needed to fit a distribution.")
    if (d < 0).any() and family != "serial":
        raise ValueError("Negative delays: use serial-interval fitting, which allows them.")
    out = {"n": int(len(d)), "width": width, "families": {}}
    fitted: dict = {}
    fams = DISTRIBUTIONS if family == "all" else (family,)
    for f in fams:
        if f not in DISTRIBUTIONS:
            raise ValueError(f"Choose a family from {', '.join(DISTRIBUTIONS)}.")
        p, nll = fit_delay_once(d, f, width)
        fitted[f] = p
        out["families"][f] = {"parameters": dict(zip(PARAM_NAMES[f], map(float, p), strict=True)),
                              "aic": 2 * 2 + 2 * nll, **_summary(f, p)}
    best = min(out["families"], key=lambda k: out["families"][k]["aic"])
    out["best"] = best
    rng = np.random.default_rng(seed)
    B = int(min(max(bootstrap, 0), 1000))
    if B:
        ci = {}
        for f in fams:
            reps = []
            for _ in range(B):
                s = rng.choice(d, len(d), replace=True)
                try:
                    p, _ = fit_delay_once(s, f, width, start=fitted[f], tight=False)
                    reps.append(_summary(f, p))
                except Exception:
                    continue
            a = (1 - level) / 2
            ci[f] = {k: [float(np.quantile([r[k] for r in reps], a)),
                         float(np.quantile([r[k] for r in reps], 1 - a))] for k in
                     ("mean", "sd", "median", "q95", "q99")} if len(reps) >= 20 else None
        for f in fams:
            out["families"][f]["ci"] = ci[f]
    out["empirical"] = {"mean": float(d.mean()), "median": float(np.median(d)),
                        "min": float(d.min()), "max": float(d.max())}
    grid = np.linspace(0, max(d.max() * 1.3, 1), 80)
    out["curve"] = {"x": grid.tolist(), **{
        f: _dist(f, [out["families"][f]["parameters"][k] for k in PARAM_NAMES[f]]).pdf(grid).tolist()
        for f in fams}}
    return out


def fit_serial_interval(delays, width: float = 1.0, bootstrap: int = 200, seed: int = 1) -> dict:
    """Serial intervals can be negative (the infectee falls ill first), so fit a normal after
    checking, and report the share that are negative."""
    d = np.asarray(delays, float)
    d = d[np.isfinite(d)]
    if len(d) < 5:
        raise ValueError("At least 5 serial intervals are needed.")
    neg = float((d < 0).mean())
    mean, sd = float(d.mean()), float(d.std(ddof=1))
    rng = np.random.default_rng(seed)
    reps = [rng.choice(d, len(d)).mean() for _ in range(int(min(bootstrap, 1000)))]
    out = {"n": int(len(d)), "mean": mean, "sd": sd, "median": float(np.median(d)),
           "share_negative": neg,
           "mean_ci": [float(np.quantile(reps, 0.025)), float(np.quantile(reps, 0.975))] if reps else None}
    if neg == 0:
        out["gamma"] = fit_delay(d + 1e-9, "gamma", width, 0, seed)["families"]["gamma"]
    return out


# ------------------------------------------------------------------ nowcasting -----------------

def nowcast(counts, delay_cdf, ) -> dict:
    """Correct recent counts for reports that have not arrived yet.

    ``counts[i]`` is what has been reported so far for day i (the last entry is today). Day i has had
    ``len - 1 - i`` days to report, so only a fraction F(len - i) of its eventual cases is in. Dividing
    by that fraction estimates the final count; the uncertainty grows as the fraction shrinks.
    """
    c = np.asarray(counts, float)
    n = len(c)
    F = np.array([float(delay_cdf(n - i)) for i in range(n)])
    F = np.clip(F, 1e-3, 1.0)
    est = c / F
    # the reported count is binomial in the final count; its standard error shrinks with F
    se = np.sqrt(np.maximum(est * (1 - F) / F, 0) + 0.0)
    return {"reported": c.tolist(), "fraction_reported": F.tolist(), "estimate": est.tolist(),
            "lower": np.maximum(est - 1.96 * se, c).tolist(), "upper": (est + 1.96 * se).tolist()}


def nowcast_from_delay(counts, family: str, p1: float, p2: float) -> dict:
    if family not in DISTRIBUTIONS:
        raise ValueError(f"Choose a family from {', '.join(DISTRIBUTIONS)}.")
    d = _dist(family, [p1, p2])
    res = nowcast(counts, lambda days: d.cdf(days))
    res["family"] = family
    return res
