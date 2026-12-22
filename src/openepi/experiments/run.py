"""Turns a specification into a result. The same specification always gives the same numbers."""

from __future__ import annotations

import hashlib
import json
import math
import platform

import numpy as np
import scipy
from pydantic import BaseModel

from .. import __version__
from ..data import Dataset, get_dataset, validate
from ..forecast import evaluate_rolling, summarise
from ..models import Intervention, get_model, simulate
from ..models import network as net
from ..models.analysis import basic_reproduction_number, summary
from ..models.stochastic import chain_binomial
from ..stats import FitProblem, Free, fit, profile, sample
from ..stats.metrics import mae, rmse
from ..stats.rt import estimate_rt
from .specs import SPECS, FitSpec, ForecastSpec, NetworkSpec, RtSpec, SimulateSpec

BANDS = (0.025, 0.25, 0.5, 0.75, 0.975)


def _bands(x) -> dict:
    q = np.quantile(x, BANDS, axis=1)
    return dict(zip(("low", "q25", "median", "q75", "high"), q))


def _usable(ds: Dataset):
    """Stop on structural errors; missing counts are fine because the likelihood skips them."""
    errors = [i.message for i in validate(ds.dates, ds.counts, ds.population, ds.kind)
              if i.level == "error"]
    if errors:
        raise ValueError("This dataset has problems to fix first: " + " ".join(errors))


def run_simulate(s: SimulateSpec, _load) -> dict:
    model = get_model(s.model)
    p = model.complete(s.params)
    x0 = model.initial_state(s.population, s.initial_infected, p, s.immune_fraction)
    t = np.arange(s.days + 1)
    controls = [Intervention(c.start, c.end, c.reduction) for c in s.interventions]
    tr = simulate(model, p, x0, t, controls, method=s.solver, dt=s.step)
    if not np.all(np.isfinite(tr.states)) or tr.states.min() < -1e-3 * s.population:
        raise ValueError("The solution became unstable. Use a smaller step or the adaptive solver.")
    new = tr.incidence
    peak = int(np.argmax(new))
    out = {
        "kind": "simulate", "simulated": True, "t": t,
        "compartments": {c: tr[c] for c in model.compartments},
        "new_cases": new,
        "analysis": summary(model, p),
        "totals": {"infections": tr.cumulative_infections[-1],
                   "cases": tr.cumulative_cases[-1],
                   "attack_rate": tr.cumulative_infections[-1] / s.population,
                   "peak_day": peak, "peak_new_cases": new[peak],
                   "deaths": tr["D"][-1] if "D" in model.compartments else None},
    }
    if s.stochastic_runs:
        sims = chain_binomial(model, p, x0, t, controls, seed=s.seed, runs=s.stochastic_runs)
        final = sims.cumulative_infections[-1]
        out["stochastic"] = {
            "runs": s.stochastic_runs, "new_cases": _bands(sims.incidence),
            "examples": sims.incidence[:, :12].T, "final_infections": final,
            # "Minor" means under a tenth of the size the equations predict.
            "died_out": float(np.mean(final < 0.1 * tr.cumulative_infections[-1])),
        }
    return out


def run_fit(s: FitSpec, load) -> dict:
    ds = load(s.dataset)
    _usable(ds)
    model = get_model(s.model)
    y = np.asarray(ds.counts)[s.start:s.end]
    dates = ds.dates[s.start:s.end]
    control = None
    if "control_reduction" in s.free or "control_reduction" in s.fixed:
        if ds.control_day is None:
            raise ValueError("This dataset has no recorded date for control measures.")
        control = ds.control_day - s.start * ds.interval
    fixed = dict(s.fixed)
    if "population" not in s.free:
        fixed.setdefault("population", float(ds.population))
    problem = FitProblem(model, y, ds.interval, ds.kind,
                         [Free(k, v.low, v.high) for k, v in s.free.items()], fixed,
                         control_day=control, likelihood=s.likelihood)
    if np.sum(~np.isnan(y)) <= len(problem.free) + 1:
        raise ValueError("There are too few observations to estimate this many quantities.")
    f = fit(problem, seed=s.seed)
    mu = problem.predict(f.theta)
    warnings = []
    if f.at_bounds:
        warnings.append("At the edge of its search range: " + ", ".join(f.at_bounds) +
                        ". The data do not pin it down, or the range is too narrow.")
    if len(f.starts) > 1 and f.starts[0] - f.starts[1] > 0.5:
        warnings.append("Only one starting point reached the best fit, so a better one may exist.")
    profiles = [profile(f, n) for n in problem.names if n != "dispersion"]
    open_ended = [p["name"] for p in profiles if p["low"] is None or p["high"] is None]
    if open_ended:
        warnings.append("No finite 95% limit on at least one side for: " + ", ".join(open_ended) +
                        ". The data alone cannot identify it.")
    out = {
        "kind": "fit", "simulated": False, "dataset": ds.to_dict(series=False),
        "dates": dates, "observed": y, "fitted": mu,
        "estimates": f.estimates, "fixed": fixed, "r0": f.r0,
        "log_likelihood": f.log_likelihood, "aic": f.aic, "aicc": f.aicc, "bic": f.bic,
        "rmse": rmse(y, mu), "mae": mae(y, mu), "profiles": profiles,
    }
    if s.bayes:
        post = sample(problem, f.theta, chains=s.chains, iterations=s.iterations, seed=s.seed)
        band = post.predictive(BANDS, seed=s.seed)
        nat = post.flat[:, np.random.default_rng(s.seed).integers(0, post.flat.shape[1], 600)]
        v = problem.natural(nat)
        r0 = [basic_reproduction_number(model, {**{k: x for k, x in fixed.items()
                                                   if k in model.defaults},
                                                **{k: v[i, j] for i, k in enumerate(problem.names)
                                                   if k in model.defaults}})
              for j in range(v.shape[1])]
        if not post.converged:
            warnings.append("The Bayesian sampler has not converged (R-hat above 1.05 or too few "
                            "effective draws). Run more iterations before using these intervals.")
        out["posterior"] = {
            "summary": post.summary(), "acceptance": post.acceptance, "converged": post.converged,
            "predictive": dict(zip(("low", "q25", "median", "q75", "high"), band.values())),
            "r0": dict(zip(("low", "median", "high"), np.quantile(r0, (0.025, 0.5, 0.975)))),
            "draws": {k: v[i] for i, k in enumerate(problem.names)},
        }
    out["warnings"] = warnings
    return out


def run_network(s: NetworkSpec, _load) -> dict:
    if s.mean_degree >= s.people / 2:
        raise ValueError("Mean degree must be below half the number of people.")
    a = net.make_network(s.network, s.people, s.mean_degree, seed=s.seed, rewiring=s.rewiring)
    r = net.simulate_network(a, s.per_contact_rate, s.infectious_period, s.latent_period, s.initial,
                             s.days, s.runs, s.immunise, s.target_hubs, seed=s.seed + 1)
    d = net.degrees(a)
    immune = int(round(s.immunise * s.people))
    ever = s.people - immune - r.susceptible[-1]
    # The well-mixed counterpart gives everyone the average number of contacts.
    key = "seir" if s.latent_period else "sir"
    params = {"beta": s.per_contact_rate * d.mean(), "infectious_period": s.infectious_period}
    if s.latent_period:
        params["latent_period"] = s.latent_period
    m = get_model(key)
    imm = immune / max(s.people - s.initial, 1)
    mixed = simulate(m, params, m.initial_state(s.people, s.initial, params, min(imm, 1.0)), r.t)
    counts = np.bincount(d)
    # A drawable sample: a connected neighbourhood grown outwards from the best-connected person.
    keep: list[int] = [int(np.argmax(d))]
    seen, k = set(keep), 0
    while len(keep) < min(260, s.people) and k < len(keep):
        for j in a.indices[a.indptr[keep[k]]:a.indptr[keep[k] + 1]]:
            if int(j) not in seen and len(keep) < 260:
                seen.add(int(j))
                keep.append(int(j))
        k += 1
    sub = a[keep][:, keep].tocoo()
    return {
        "kind": "network", "simulated": True, "t": r.t, "infectious": _bands(r.infectious),
        "examples": r.infectious[:, :12].T, "well_mixed": mixed["I"],
        "attack_rate": {"network": ever / s.people,
                        "well_mixed": mixed.cumulative_infections[-1] / s.people
                        + s.initial / s.people},
        "r0": {"network": net.network_r0(a, s.per_contact_rate, s.infectious_period),
               "well_mixed": params["beta"] * s.infectious_period},
        "network": net.describe(a),
        "degree_distribution": {"degree": np.flatnonzero(counts), "people": counts[counts > 0]},
        "sample": {"edges": [[int(i), int(j)] for i, j in zip(sub.row, sub.col) if i < j],
                   "degree": d[keep], "infected_on": r.infected_on[keep]},
    }


def run_forecast(s: ForecastSpec, load) -> dict:
    ds = load(s.dataset)
    if ds.kind != "incidence":
        raise ValueError("Forecasts need new cases per interval, and this dataset counts people "
                         "currently ill.")
    _usable(ds)
    y = np.asarray(ds.counts)
    last = min(s.last_origin or len(y) - 1, len(y) - 1)
    origins = list(range(s.first_origin, last + 1, s.every))
    if not origins:
        raise ValueError(f"No forecast dates: this series has {len(y)} observations.")
    if len(origins) * len(s.methods) > 200:
        raise ValueError("Too many forecasts for one run. Space the forecast dates further apart.")
    rows = evaluate_rolling(y, s.methods, origins, s.horizon, seed=s.seed,
                            population=ds.population, interval=float(ds.interval),
                            infectious_period=s.infectious_period, latent_period=s.latent_period)
    if not rows:
        raise ValueError("No forecast could be scored because the later counts are missing.")
    return {"kind": "forecast", "simulated": False, "dataset": ds.to_dict(series=False),
            "dates": ds.dates, "observed": y, "origins": origins, "scores": summarise(rows),
            "by_horizon": [{"horizon": h, **r} for h in range(1, s.horizon + 1)
                           for r in summarise([x for x in rows if x["horizon"] == h] or rows)],
            "forecasts": rows}


def run_rt(s: RtSpec, load) -> dict:
    ds = load(s.dataset)
    if ds.kind != "incidence" or ds.interval != 1:
        raise ValueError("R over time needs daily counts of new cases.")
    _usable(ds)
    r = estimate_rt(ds.counts, s.mean_serial_interval, s.sd_serial_interval, s.window)
    return {"kind": "rt", "simulated": False, "dataset": ds.to_dict(series=False),
            "dates": [ds.dates[i] for i in r["day"]], "observed": ds.counts,
            "observed_dates": ds.dates, **{k: r[k] for k in ("mean", "low", "median", "high")}}


_RUN = {"simulate": run_simulate, "fit": run_fit, "network": run_network,
        "forecast": run_forecast, "rt": run_rt}
KINDS = tuple(_RUN)


def to_json(x):
    """Plain JSON types, with missing and infinite numbers as null."""
    if isinstance(x, BaseModel):
        return to_json(x.model_dump())
    if isinstance(x, dict):
        return {str(k): to_json(v) for k, v in x.items()}
    if isinstance(x, np.ndarray):
        return to_json(x.tolist())
    if isinstance(x, (list, tuple)):
        return [to_json(v) for v in x]
    if isinstance(x, (np.bool_, bool)):
        return bool(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x) if math.isfinite(x) else None
    return x


def fingerprint(result) -> str:
    """Hash of a result at 6 significant digits, so harmless last-digit differences between
    machines do not count as a change."""
    def rounded(x):
        if isinstance(x, dict):
            return {k: rounded(v) for k, v in x.items()}
        if isinstance(x, list):
            return [rounded(v) for v in x]
        return float(f"{x:.6g}") if isinstance(x, float) else x
    text = json.dumps(rounded(result), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def environment() -> dict:
    return {"openepi": __version__, "python": platform.python_version(),
            "numpy": np.__version__, "scipy": scipy.__version__}


def run(kind: str, spec: dict | BaseModel, load=get_dataset) -> tuple[dict, dict]:
    """Validate and run. Returns (complete specification, JSON-ready result)."""
    if kind not in SPECS:
        raise ValueError(f"Unknown experiment type '{kind}'. Choose from {', '.join(KINDS)}.")
    s = SPECS[kind].model_validate(spec if isinstance(spec, dict) else spec.model_dump())
    return to_json(s), to_json(_RUN[kind](s, load))
