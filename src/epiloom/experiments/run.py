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
from ..data.world import countries as all_countries
from ..diseases import get_disease
from ..forecast import evaluate_rolling, summarise
from ..models import CompartmentModel, Intervention, get_model, simulate
from ..models import agents as ag
from ..models import network as net
from ..models import world as wd
from ..models.analysis import basic_reproduction_number, summary
from ..models.population import make_population
from ..models.stochastic import chain_binomial
from ..stats import FitProblem, Free, fit, profile, sample
from ..stats.metrics import mae, rmse
from ..stats.rt import estimate_rt
from .specs import (
    SPECS,
    FitSpec,
    ForecastSpec,
    NetworkSpec,
    PandemicSpec,
    PopulationSpec,
    RtSpec,
    ScenarioSpec,
    SimulateSpec,
)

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


#: Quantities where "no value" means something: no deaths, or immunity that never fades.
NULLABLE = {"cfr", "immunity_years", "vaccine_efficacy"}


def _disease_values(key: str, overrides: dict) -> tuple[object, dict, list[str]]:
    """Catalogue values with the user's changes applied, and a note of what was changed."""
    disease = get_disease(key)
    values = dict(disease.values)
    changed = []
    from ..diseases.catalog import FIELDS
    for name, value in (overrides or {}).items():
        if name not in FIELDS:
            raise ValueError(f"'{name}' is not a quantity of a disease. Choose from: "
                             f"{', '.join(FIELDS)}.")
        low, high, _ = FIELDS[name]
        if value is None and name not in NULLABLE:
            raise ValueError(f"'{name}' cannot be left empty. Enter a number between {low} and "
                             f"{high}.")
        if value is not None and not low <= value <= high:
            raise ValueError(f"'{name}' must be between {low} and {high}.")
        if values.get(name) != value:
            changed.append(name)
        values[name] = value
    if not values.get("r0") or values["r0"] <= 0:
        raise ValueError("R0 must be above zero.")
    return disease, values, changed


#: Largest structured model a simulation may build (compartments).
MAX_COMPARTMENTS = 600


def model_for(model: str, structure) -> CompartmentModel:
    """The catalogue model, with the features a StructureSpec asks for."""
    if structure is None:
        return get_model(model)
    from ..models.structure import build_model, gravity_travel

    st = structure
    ages = None
    if st.ages is not None:
        sus = tuple(st.ages.susceptibility) if st.ages.susceptibility else None
        ages = (st.ages.country.upper(), st.ages.year, st.ages.survey, sus)
    regions = None
    if st.regions:
        shares = tuple(r.share for r in st.regions)
        if st.travel is not None:
            matrix = st.travel
        else:
            pos = ([(r.latitude, r.longitude) for r in st.regions]
                   if st.regions[0].latitude is not None else None)
            matrix = gravity_travel(shares, st.travel_share, pos).tolist()
        regions = (tuple(r.name for r in st.regions), shares, tuple(map(tuple, matrix)),
                   tuple(r.response for r in st.regions), st.seed_region)
    m = build_model(model, st.latent_stages, st.infectious_stages, st.waning, st.hospitals,
                    st.vaccination, st.behaviour, st.seasonality, ages, regions)
    if len(m.compartments) > MAX_COMPARTMENTS:
        raise ValueError(f"This combination makes {len(m.compartments)} compartments; keep it at "
                         f"or below {MAX_COMPARTMENTS} (use fewer stages, regions or features).")
    return m


def run_simulate(s: SimulateSpec, _load) -> dict:
    model = model_for(s.model, s.structure)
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
        "compartments": {c: tr[c] for c in model.shown},
        "new_cases": new,
        "analysis": summary(model, p),
        "totals": {"infections": tr.cumulative_infections[-1],
                   "cases": tr.cumulative_cases[-1],
                   "attack_rate": tr.cumulative_infections[-1] / s.population,
                   "peak_day": peak, "peak_new_cases": new[peak],
                   "deaths": tr["D"][-1] if model.has("D") else None},
    }
    if tr.counts:
        out["counts"] = {k: v for k, v in tr.counts.items()
                         if not any(k.endswith(f"_{g}") for _, g in model.strata)}
    if model.has("H"):
        n = s.population
        out["hospital"] = {
            "ward": tr["H"], "icu": tr["C"],
            "ward_beds": p["hospital_beds"] * n / 1e5, "icu_beds": p["icu_beds"] * n / 1e5,
            "days_over_ward_beds": int(np.sum(tr["H"] > p["hospital_beds"] * n / 1e5)),
            "days_over_icu_beds": int(np.sum(tr["C"] > p["icu_beds"] * n / 1e5)),
            "admissions": tr.counts["admissions"][-1],
            "deaths": tr.counts["hospital_deaths"][-1],
        }
    if model.strata and f"infections_{model.strata[0][1]}" in model.counters:
        # Ever infected in each group, from the group's own count of infections.
        out["by_group"] = []
        for label, k in model.strata:
            members = [i for i, c in enumerate(model.compartments) if c.endswith(f"_{k}")]
            people = float(x0[members].sum())
            infected = (model.groups.get(f"I_{k}")
                        or ((f"I_{k}",) if f"I_{k}" in model.compartments else None)
                        or tuple(c for c in model.infected if c.endswith(f"_{k}")))
            series = sum(tr.states[:, model.compartments.index(c)] for c in infected)
            out["by_group"].append({
                "label": label, "people": people,
                "attack_rate": float(tr.counts[f"infections_{k}"][-1] / max(people, 1e-12)),
                "peak_day": int(np.argmax(series)),
            })
    elif model.strata:
        # Ever infected in each group: those who have left the group's susceptible compartment,
        # out of everyone who started in the group.
        out["by_group"] = []
        for label, k in model.strata:
            people = float(sum(x0[model.compartments.index(f"{c}_{k}")] for c in "SEIR"))
            out["by_group"].append({
                "label": label, "people": people,
                "attack_rate": float((tr[f"S_{k}"][0] - tr[f"S_{k}"][-1]) / max(people, 1e-12)),
                "peak_day": int(np.argmax(tr[f"I_{k}"])),
            })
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
    # Errors that persist from one period to the next make a fit look more precise than it is.
    k = f.estimates.get("dispersion")
    pearson = (y - mu) / np.sqrt(mu + (mu ** 2 / k if k else 0.0))
    ok = ~np.isnan(pearson)
    lag1 = (float(np.corrcoef(pearson[ok][:-1], pearson[ok][1:])[0, 1])
            if ok.sum() > 4 and np.std(pearson[ok]) > 0 else None)
    if lag1 is not None and lag1 > 0.3 and s.likelihood != "negbin_ar":
        warnings.append(f"The model's errors carry over from one period to the next (lag-1 "
                        f"correlation {lag1:.2f}), so these intervals are too narrow. Fit again with "
                        "the autoregressive likelihood (negbin_ar).")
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
        "residual_autocorrelation": lag1,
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


def run_population(s: PopulationSpec, _load) -> dict:
    disease, values, changed = _disease_values(s.disease, s.overrides)
    pop = make_population(s.people, s.country, s.year, class_size=s.class_size,
                          workplace_size=s.workplace_size,
                          neighbourhood_size=s.neighbourhood_size, employment=s.employment,
                          household_size=s.household_size, seed=s.seed,
                          cities=[c.share for c in s.cities] or None, commuting=s.commuting,
                          city_names=[c.name for c in s.cities] or None)
    shared = dict(
        r0=values["r0"], latent_period=values["latent_period"],
        infectious_period=values["infectious_period"],
        incubation_period=values["incubation_period"],
        asymptomatic_fraction=values["asymptomatic_fraction"],
        dispersion_k=values["dispersion_k"], weights=s.weights or None)
    # The rate that gives this R0 depends on the population, so it is measured, not assumed.
    tuning = ag.calibrate(pop, cases=min(2000, s.people // 20 or 1), seed=s.seed, **shared)
    policies = tuple(ag.Policy(p.start, p.end, tuple(p.closures), dict(p.reductions), p.isolation,
                               p.isolation_delay, tuple(p.cities)) for p in s.policies)
    vaccination = None
    if s.vaccination and s.vaccination.doses_per_day > 0:
        v = s.vaccination
        vaccination = ag.Vaccination(v.start, v.doses_per_day, v.efficacy, v.oldest_first,
                                     v.minimum_age)
    runs = []
    for i in range(s.runs):
        runs.append(ag.run_agents(
            pop, fatality_by_age=disease.age_fatality(np.arange(101), values["cfr"]),
            cfr=values["cfr"] or 0.0, immunity_years=values["immunity_years"],
            seasonality=s.seasonality, initial_infections=s.initial_infections, days=s.days,
            policies=policies, vaccination=vaccination,
            imported_per_day=s.imported_per_day, rate_scale=tuning["scale"],
            behaviour_threshold=s.behaviour_threshold, behaviour_steepness=s.behaviour_steepness,
            seed_city=s.seed_city, seed=s.seed + i, **shared))
    # Report the run that took off, if any did: a reader who sees only a fizzle learns nothing
    # about the epidemic, and the message below says how often it happened.
    sizes = [r.attack_rate for r in runs]
    first = runs[int(np.argsort(sizes)[len(sizes) // 2])]
    stack = np.stack([r.infections for r in runs])
    died_out = float(np.mean([a < 0.01 for a in sizes]))
    return {
        "kind": "population", "simulated": True,
        "disease": {"key": disease.key, "name": disease.name, "values": values, "changed": changed},
        "population": pop.describe(),
        "calibration": {"intended_r0": values["r0"], "measured_r0": tuning["measured_r0"],
                        "scale": tuning["scale"]},
        "days": first.days, "infections": first.infections,
        "runs": stack if s.runs > 1 else None,
        "compartments": {"Susceptible": first.susceptible, "Exposed": first.exposed,
                         "Infectious": first.infectious, "Recovered": first.recovered,
                         "Died": first.dead},
        "vaccinated": first.vaccinated,
        "by_setting": {k: v for k, v in first.by_setting.items() if v.sum() > 0},
        "infections_by_age": first.infections_by_age, "deaths_by_age": first.deaths_by_age,
        "offspring_counts": np.bincount(first.offspring, minlength=11)[:11],
        "top_fifth_share": first.top_fifth_share,
        "by_city": ([{"name": nm, "infections": first.by_city[:, i],
                      "attack_rate": float(first.by_city[:, i].sum()
                                           / max(1, int((pop.city == i).sum())))}
                     for i, nm in enumerate(pop.city_names)] if pop.city_names else None),
        "died_out": died_out,
        "note": (f"The outbreak died out in {died_out:.0%} of {len(runs)} runs. With strong "
                 "superspreading most introductions fade before they take hold, so a single run "
                 "says little." if died_out else ""),
        "run_shown": "the middle run by size" if len(runs) > 1 else "the only run",
        "totals": {"attack_rate": first.attack_rate, "deaths": first.deaths,
                   "peak_day": first.peak_day, "peak_infections": float(first.infections.max()),
                   "people": first.people,
                   "deaths_per_100k": 1e5 * first.deaths / first.people},
    }


def run_pandemic(s: PandemicSpec, _load) -> dict:
    disease, values, changed = _disease_values(s.disease, s.overrides)
    if not disease.person_to_person:
        raise ValueError(f"{disease.name} does not spread from person to person in the way these "
                         "models assume, so a pandemic run would be misleading.")
    known = all_countries()
    only = [c.upper() for c in s.only] or None
    for c in (only or []):
        if c not in known:
            raise ValueError(f"Unknown country code '{c}'. Use three-letter codes such as USA.")
    seed_country = s.seed_country.upper()
    if seed_country not in known:
        raise ValueError(f"Unknown seed country '{s.seed_country}'. Use a three-letter code such "
                         "as CHN.")
    if only and seed_country not in only:
        raise ValueError(f"The outbreak starts in {seed_country}, so {seed_country} must be one "
                         "of the countries you chose.")
    fatality = disease.age_fatality(np.arange(0, 105, 5), values["cfr"])
    r = wd.run_world(
        {"r0": values["r0"], "latent_period": values["latent_period"],
         "infectious_period": values["infectious_period"],
         "asymptomatic_fraction": values["asymptomatic_fraction"],
         "relative_infectiousness": 0.5, "immunity_years": values["immunity_years"],
         "fatality_by_age": fatality},
        start=s.start, days=s.days, seed_country=seed_country,
        seed_infections=s.seed_infections, travel_rate=s.travel_rate,
        trigger=wd.Trigger(**s.trigger.model_dump()) if s.trigger else None,
        rollout=wd.Rollout(**s.rollout.model_dump()) if s.rollout else None,
        seasonality=s.seasonality, reporting=s.reporting, only=only,
        split=[c.upper() for c in s.split], cities_per_country=s.cities_per_country,
        domestic_travel=s.domestic_travel, seed=s.seed)
    order = np.argsort(-r.deaths_by_country.sum(axis=0))[:15]
    return {
        "kind": "pandemic", "simulated": True,
        "disease": {"key": disease.key, "name": disease.name, "values": values, "changed": changed},
        "dates": r.dates, "infections": r.infections, "deaths": r.deaths,
        "totals": r.totals,
        "countries": [{"code": r.codes[i], "name": r.names[i],
                       "infections": float(r.infections_by_country[:, i].sum()),
                       "deaths": float(r.deaths_by_country[:, i].sum()),
                       "arrival_day": int(r.arrival_day[i]),
                       "peak_day": int(np.argmax(r.infections_by_country[:, i])),
                       "immune_share": float(r.immune_share[-1, i]),
                       "vaccinated_share": float(r.vaccinated_by_country[-1, i]),
                       "population": float(sum(known[r.codes[i]]["ages"][
                           str(min(known[r.codes[i]]["ages"], key=lambda y: abs(int(y) - 2025)))]))}
                      for i in range(len(r.codes))],
        "worst": [{"code": r.codes[i], "name": r.names[i],
                   "deaths": float(r.deaths_by_country[:, i].sum())} for i in order],
        "arrival_day": r.arrival_day,
        "infections_by_age": r.infections_by_age, "deaths_by_age": r.deaths_by_age,
        "daily_by_country": {r.codes[i]: r.infections_by_country[:, i]
                             for i in np.argsort(-r.infections_by_country.sum(axis=0))[:12]},
        "measures_on": r.measures_on.mean(axis=1),
        "note": "Infections per person can be above one when immunity fades and people are "
                "infected more than once.",
        "immune_share": r.immune_share.mean(axis=1),
        "places": r.places,
    }


def run_scenarios(s: ScenarioSpec, _load) -> dict:
    from ..data.world import countries as all_countries
    from ..diseases.catalog import FIELDS
    from ..models import scenarios as sc
    disease, values, changed = _disease_values(s.disease, s.overrides)
    if not disease.person_to_person:
        raise ValueError(f"{disease.name} does not spread from person to person in the way these "
                         "models assume, so a scenario comparison would be misleading.")
    code = s.country.upper()
    if code not in all_countries():
        raise ValueError(f"Unknown country code '{s.country}'. Use a three-letter code such as USA.")
    ranges = {}
    for k in sc.UNCERTAIN:
        p = disease.parameters.get(k, {})
        lo, hi = p.get("low"), p.get("high")
        if k in s.ranges:
            lo, hi = s.ranges[k]
        if values.get(k) is not None and lo is not None and hi is not None:
            if k in s.overrides and k not in s.ranges:  # a new most likely value keeps its range if it fits
                lo, hi = min(lo, values[k]), max(hi, values[k])
            ranges[k] = (float(lo), float(hi))
            if not lo <= values[k] <= hi:
                raise ValueError(f"The most likely {k} ({values[k]}) is outside its range "
                                 f"{lo} to {hi}.")
    for k, (lo, hi) in ranges.items():
        flo, fhi, _ = FIELDS[k]
        if lo < flo or hi > fhi:
            raise ValueError(f"The range for '{k}' must stay between {flo} and {fhi}.")
    fatality = disease.age_fatality(np.arange(0, 105, 5), values["cfr"])
    scenarios = [sc.Scenario(
        x.name, [sc.Measure(m.start, m.end, m.household, m.classroom, m.workplace,
                            m.neighbourhood, m.other) for m in x.measures],
        sc.Vaccination(**x.vaccination.model_dump()) if x.vaccination else None) for x in s.scenarios]
    year = int(s.start[:4])
    res = sc.run_scenarios(
        code, values, ranges, fatality, scenarios, year=year, start=s.start, days=s.days,
        samples=s.samples, seed=s.seed, seed_infections=s.seed_infections,
        seasonality=s.seasonality, hospital=sc.Hospital(**s.hospital.model_dump()),
        vary=list(s.vary), sensitivity=s.sensitivity,
        relative_infectiousness=s.relative_infectiousness)
    return {"kind": "scenarios", "simulated": True, "country": code,
            "country_name": all_countries()[code]["name"],
            "disease": {"key": disease.key, "name": disease.name, "values": values,
                        "changed": changed,
                        "evidence": {k: disease.parameters[k]["evidence"] for k in sc.UNCERTAIN
                                     if k in disease.parameters}},
            "ranges": {k: list(v) for k, v in ranges.items()}, **res}


_RUN = {"simulate": run_simulate, "population": run_population, "pandemic": run_pandemic, "fit": run_fit, "network": run_network,
        "forecast": run_forecast, "rt": run_rt, "scenarios": run_scenarios}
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
    return {"epiloom": __version__, "python": platform.python_version(),
            "numpy": np.__version__, "scipy": scipy.__version__}


def run(kind: str, spec: dict | BaseModel, load=get_dataset) -> tuple[dict, dict]:
    """Validate and run. Returns (complete specification, JSON-ready result)."""
    if kind not in SPECS:
        raise ValueError(f"Unknown experiment type '{kind}'. Choose from {', '.join(KINDS)}.")
    s = SPECS[kind].model_validate(spec if isinstance(spec, dict) else spec.model_dump())
    return to_json(s), to_json(_RUN[kind](s, load))
