"""Planning scenarios: an age-structured epidemic run many times with uncertain inputs.

One country, 21 five-year age bands, the same mixing, step and conventions as the worldwide model
(`world.py`), so a single run with fixed inputs reproduces `run_world` for one country exactly.
What this adds is what planners need and a single run cannot give:

* every uncertain input is drawn from the range in the disease catalogue (a triangular distribution
  with the catalogue value as its most likely point), by Latin hypercube, so a few hundred runs
  cover the ranges evenly;
* each intervention scenario is run on the **same draws** as the baseline, so the difference
  between them (deaths averted, say) is not blurred by the unrelated uncertainty in the inputs;
* hospital demand against a capacity, and which inputs the answer depends on most (rank correlation
  after removing the effect of the others, and a one-at-a-time tornado).

Nothing here is a forecast of a particular outbreak. Hospital use, the delay to admission and the
length of stay are assumptions, flagged as such in the output.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
from scipy import stats

from ..data.world import country
from .world import BANDS, SETTINGS, mean_reach, mixing_parts

#: The inputs that can be drawn from a range, with the catalogue field each comes from.
UNCERTAIN = ("r0", "latent_period", "infectious_period", "asymptomatic_fraction", "immunity_years",
             "cfr")
ORDERS = ("oldest_first", "youngest_first", "adults_first", "everyone")
MAX_SAMPLES = 2000


@dataclass
class Measure:
    """A period of reduced contact. Each setting's contacts are multiplied by its value (1 means
    unchanged, 0 means none). ``other`` multiplies everything on top, which is how masks or
    distancing at large are expressed."""

    start: int = 0
    end: int | None = None
    household: float = 1.0
    classroom: float = 1.0
    workplace: float = 1.0
    neighbourhood: float = 1.0
    other: float = 1.0


@dataclass
class Vaccination:
    start: int = 0
    doses_per_day: float = 0.002  # share of the population offered a dose each day
    efficacy: float = 0.8
    order: str = "oldest_first"
    uptake: float = 0.8  # most of any age group that will accept


@dataclass
class Scenario:
    name: str
    measures: list[Measure] = field(default_factory=list)
    vaccination: Vaccination | None = None


@dataclass
class Hospital:
    """Assumptions, not catalogue values: the catalogue has no hospital figures."""

    fraction: float = 0.04  # share of infections admitted
    delay: int = 7  # days from infection to admission
    stay: int = 7  # days in hospital
    beds_per_100k: float | None = None


# ----------------------------------------------------------------------------- drawing inputs ---

def _triangular(u, low, mode, high):
    """Quantile function of the triangular distribution; collapses to a point if the range does."""
    if high <= low:
        return np.full_like(u, mode)
    mode = min(max(mode, low), high)
    c = (mode - low) / (high - low)
    return np.where(u < c, low + np.sqrt(u * (high - low) * (mode - low)),
                    high - np.sqrt((1 - u) * (high - low) * (high - mode)))


def latin_hypercube(n: int, d: int, rng) -> np.ndarray:
    """n points in d dimensions with one point in each of n equal slices of every dimension."""
    cut = (np.arange(n)[:, None] + rng.random((n, d))) / n
    for j in range(d):
        cut[:, j] = cut[rng.permutation(n), j]
    return cut


def draw_inputs(values: dict, ranges: dict, n: int, seed: int, vary: list[str] | None = None) -> dict:
    """Draw ``n`` sets of inputs. ``values`` are the most likely values, ``ranges`` maps a field to
    (low, high). Fields not in ``vary`` are held at their values. Independent draws, apart from a
    note: infectious period and r0 are drawn separately, so a draw can pair a long infectious period
    with a low R0. That is what the ranges say when nothing is known about how they relate."""
    rng = np.random.default_rng(seed)
    vary = [v for v in (vary if vary is not None else UNCERTAIN) if v in ranges]
    u = latin_hypercube(n, max(len(vary), 1), rng)
    out = {k: np.full(n, float(values[k]) if values.get(k) is not None else np.nan) for k in UNCERTAIN}
    for j, k in enumerate(vary):
        low, high = ranges[k]
        mode = values.get(k)
        if mode is None:
            continue
        out[k] = _triangular(u[:, j], low, float(mode), high)
    return out


# ------------------------------------------------------------------------------- the epidemic ---

def _prepare(code: str, year: int, mixing_seed: int):
    parts, norm = mixing_parts(code, year, mixing_seed)
    pops = np.maximum(np.array([country(code)["ages_in"](year)[min(b, 20)] for b in range(BANDS)],
                               float), 1.0)
    return parts, norm, pops


def _matrix(parts, norm, m: Measure | None) -> np.ndarray:
    if m is None:
        return parts.sum(axis=0) / norm
    scale = np.array([getattr(m, s) for s in SETTINGS])
    return m.other * np.tensordot(scale, parts, axes=1) / norm


def _vaccinate(S, V, offered, doses, vac: Vaccination, pops):
    """Offer ``doses`` people a dose in priority order, up to each age group's uptake. A dose given to
    someone who is not protected by it (1 - efficacy) is used up but does nothing."""
    if vac.order == "oldest_first":
        order = np.arange(BANDS - 1, -1, -1)
    elif vac.order == "youngest_first":
        order = np.arange(BANDS)
    elif vac.order == "adults_first":
        order = np.array(list(range(4, 13)) + list(range(13, BANDS)) + list(range(0, 4)))
    else:
        order = None
    room = np.minimum(S, np.maximum(vac.uptake * pops[None, :] - offered, 0.0))
    if order is None:
        total = room.sum(axis=1, keepdims=True)
        give = room * np.minimum(1.0, doses / np.maximum(total, 1e-12))
    else:
        r = room[:, order]
        before = np.cumsum(r, axis=1) - r
        take = np.clip(doses - before, 0.0, r)
        give = np.zeros_like(room)
        give[:, order] = take
    works = give * vac.efficacy
    S -= works
    V += works
    offered += give
    return give.sum(axis=1)


def simulate_batch(inputs: dict, pops, parts, norm, days: int, scenario: Scenario,
                   seed_infections: float, seasonality: float, fatality, start_year_day: int,
                   hospital: Hospital, relative_infectiousness: float = 0.5,
                   susceptibility=None):
    """Run all draws at once. Returns daily infections, deaths and hospital occupancy, each
    (draws, days+1), plus totals by age, as arrays."""
    n = len(inputs["r0"])
    sus = np.ones(BANDS) if susceptibility is None else np.asarray(susceptibility, float)
    r0 = inputs["r0"][:, None]
    latent = np.maximum(inputs["latent_period"], 0.1)[:, None]
    infectious = np.maximum(inputs["infectious_period"], 0.1)[:, None]
    asym = inputs["asymptomatic_fraction"][:, None]
    rel = relative_infectiousness
    immunity = inputs["immunity_years"]
    waning = np.where(np.isnan(immunity) | (immunity <= 0), 0.0, 1.0 / (np.nan_to_num(immunity, nan=1.0) * 365.25 + 1e-12))[:, None]
    total = pops.sum()
    shares = pops / total
    base = parts.sum(axis=0) / norm
    catching = (1 - asym) + asym * rel
    reach = mean_reach(base, shares, sus)
    beta = r0 / (catching * infectious * reach)
    fat = inputs["cfr_scale"][:, None] * np.asarray(fatality, float)[None, :]
    fat = np.clip(fat, 0.0, 1.0)

    S = np.tile(pops, (n, 1))
    E = np.zeros_like(S)
    I = np.zeros_like(S)
    A = np.zeros_like(S)
    R = np.zeros_like(S)
    V = np.zeros_like(S)
    offered = np.zeros_like(S)
    E += seed_infections * shares[None, :]
    S -= seed_infections * shares[None, :]
    new_inf = np.zeros((n, days + 1))
    deaths = np.zeros((n, days + 1))
    p_lat = np.minimum(1.0, 1.0 / latent)
    p_inf = np.minimum(1.0, 1.0 / infectious)
    by_age_inf = np.zeros((n, BANDS))
    by_age_dead = np.zeros((n, BANDS))
    doses_given = np.zeros(n)
    matrices = {}

    def matrix_on(day):
        active = None
        for m in scenario.measures:
            if day >= m.start and (m.end is None or day < m.end):
                # overlapping measures multiply; the first is used as the template
                active = m if active is None else Measure(
                    0, None, active.household * m.household, active.classroom * m.classroom,
                    active.workplace * m.workplace, active.neighbourhood * m.neighbourhood,
                    active.other * m.other)
        key = None if active is None else (active.household, active.classroom, active.workplace,
                                          active.neighbourhood, active.other)
        if key not in matrices:
            matrices[key] = _matrix(parts, norm, active)
        return matrices[key]

    vac = scenario.vaccination
    for day in range(days):
        season = 1.0 + seasonality * np.cos(2 * np.pi * (day + start_year_day - 15) / 365.25)
        M = matrix_on(day)
        infectious_people = I + rel * A
        share = infectious_people / pops[None, :]
        force = season * beta * (share @ M.T)
        new = np.minimum(S * -np.expm1(-force * sus[None, :]), S)
        S -= new
        E += new
        new_inf[:, day + 1] = new.sum(axis=1)
        by_age_inf += new
        prog = E * p_lat
        E -= prog
        I += (1 - asym) * prog
        A += asym * prog
        rec_i = I * p_inf
        rec_a = A * p_inf
        I -= rec_i
        A -= rec_a
        died = rec_i * fat
        deaths[:, day + 1] = died.sum(axis=1)
        by_age_dead += died
        R += rec_i - died + rec_a
        back = R * waning
        R -= back
        S += back
        if vac is not None and day >= vac.start and vac.doses_per_day > 0:
            doses_given += _vaccinate(S, V, offered, vac.doses_per_day * total, vac, pops)

    # hospital: admissions follow infections after a delay; occupancy is admissions over the stay
    adm = hospital.fraction * new_inf
    if hospital.delay > 0:
        adm = np.concatenate([np.zeros((n, hospital.delay)), adm[:, :-hospital.delay]], axis=1)
    c = np.cumsum(adm, axis=1)
    lag = np.concatenate([np.zeros((n, hospital.stay)), c[:, :-hospital.stay]], axis=1) if hospital.stay > 0 else 0
    occupancy = c - lag
    return {"infections": new_inf, "deaths": deaths, "hospital": occupancy,
            "by_age_infections": by_age_inf, "by_age_deaths": by_age_dead,
            "vaccinated": V.sum(axis=1), "doses": doses_given}


# ----------------------------------------------------------------------------------- summaries ---

def _band(a: np.ndarray, qs=(2.5, 25, 50, 75, 97.5)):
    q = np.percentile(a, qs, axis=0)
    return {"p025": q[0], "p25": q[1], "median": q[2], "p75": q[3], "p975": q[4]}


def _dist(x: np.ndarray) -> dict:
    q = np.percentile(x, [2.5, 25, 50, 75, 97.5])
    return {"median": float(q[2]), "lo": float(q[0]), "hi": float(q[4]), "q25": float(q[1]),
            "q75": float(q[3]), "mean": float(x.mean())}


def _outcomes(res: dict, pops, hospital: Hospital, capacity: float | None) -> dict:
    inf = res["infections"].sum(axis=1)
    dead = res["deaths"].sum(axis=1)
    peak_day = res["infections"].argmax(axis=1)
    out = {"infections": inf, "deaths": dead, "attack_rate": inf / pops.sum(),
           "peak_infections": res["infections"].max(axis=1), "peak_day": peak_day.astype(float),
           "peak_hospital": res["hospital"].max(axis=1)}
    if capacity is not None:
        over = res["hospital"] > capacity
        out["days_over_capacity"] = over.sum(axis=1).astype(float)
        out["capacity_exceeded"] = over.any(axis=1).astype(float)
    return out


def prcc(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Partial rank correlation of each column of X with y, removing the others' effect."""
    n, d = X.shape
    R = np.column_stack([stats.rankdata(X[:, j]) for j in range(d)])
    ry = stats.rankdata(y)
    out = np.zeros(d)
    for j in range(d):
        others = np.delete(R, j, axis=1)
        Z = np.column_stack([np.ones(n), others])
        res_x = R[:, j] - Z @ np.linalg.lstsq(Z, R[:, j], rcond=None)[0]
        res_y = ry - Z @ np.linalg.lstsq(Z, ry, rcond=None)[0]
        den = math.sqrt((res_x ** 2).sum() * (res_y ** 2).sum())
        out[j] = float((res_x * res_y).sum() / den) if den > 0 else 0.0
    return out


def run_scenarios(country_code: str, values: dict, ranges: dict, fatality_by_age,
                  scenarios: list[Scenario], *, year: int = 2027, start: str = "2027-03-01",
                  days: int = 365, samples: int = 300, seed: int = 1, seed_infections: float = 50,
                  seasonality: float = 0.15, hospital: Hospital | None = None,
                  vary: list[str] | None = None, sensitivity: bool = True,
                  mixing_seed: int = 0, relative_infectiousness: float = 0.5,
                  cfr_ratio_range: tuple[float, float] | None = None) -> dict:
    """Run a baseline (no measures) and each scenario on the same draws, then summarise."""
    if not 1 <= samples <= MAX_SAMPLES:
        raise ValueError(f"Use between 1 and {MAX_SAMPLES} samples.")
    if not 1 <= days <= 1500:
        raise ValueError("Choose between 1 and 1,500 days.")
    if not scenarios:
        raise ValueError("Add at least one scenario to compare against the baseline.")
    for r in ("r0", "latent_period", "infectious_period", "asymptomatic_fraction"):
        if values.get(r) is None:
            raise ValueError(f"'{r}' has no value, so there is nothing to simulate.")
    hospital = hospital or Hospital()
    start_day = date.fromisoformat(start).timetuple().tm_yday - 1
    parts, norm, pops = _prepare(country_code, year, mixing_seed)
    capacity = (hospital.beds_per_100k * pops.sum() / 1e5) if hospital.beds_per_100k else None

    inputs = draw_inputs(values, ranges, samples, seed, vary)
    cfr_mode = values.get("cfr")
    if cfr_mode and "cfr" in ranges and (vary is None or "cfr" in vary):
        inputs["cfr_scale"] = inputs["cfr"] / cfr_mode
    else:
        inputs["cfr_scale"] = np.ones(samples)

    base_sc = Scenario("Baseline: no measures")
    runs = {}
    for sc in [base_sc] + list(scenarios):
        runs[sc.name] = simulate_batch(inputs, pops, parts, norm, days, sc, seed_infections,
                                       seasonality, fatality_by_age, start_day, hospital,
                                       relative_infectiousness)
    outcomes = {k: _outcomes(v, pops, hospital, capacity) for k, v in runs.items()}
    dates = [(date.fromisoformat(start) + timedelta(days=d)).isoformat() for d in range(days + 1)]

    result = {"dates": dates, "population": float(pops.sum()), "samples": samples, "scenarios": []}
    base = outcomes[base_sc.name]
    for sc in [base_sc] + list(scenarios):
        o, r = outcomes[sc.name], runs[sc.name]
        item = {"name": sc.name,
                "summary": {k: _dist(v) for k, v in o.items() if k not in ("capacity_exceeded",)},
                "series": {"infections": {k: v.tolist() for k, v in _band(r["infections"]).items()},
                           "deaths": {k: v.tolist() for k, v in _band(r["deaths"]).items()},
                           "hospital": {k: v.tolist() for k, v in _band(r["hospital"]).items()}},
                "deaths_by_age": r["by_age_deaths"].mean(axis=0).tolist(),
                "infections_by_age": r["by_age_infections"].mean(axis=0).tolist()}
        if capacity is not None:
            item["probability_capacity_exceeded"] = float(o["capacity_exceeded"].mean())
        if sc.vaccination:
            item["doses_given"] = _dist(r["doses"])
        if sc is not base_sc:
            diff = {}
            for key in ("infections", "deaths", "peak_hospital"):
                averted = base[key] - o[key]
                diff[key + "_averted"] = {**_dist(averted),
                                          "probability_positive": float((averted > 0).mean()),
                                          "percent_median": float(np.median(
                                              averted / np.maximum(base[key], 1e-9)) * 100)}
            item["versus_baseline"] = diff
        result["scenarios"].append(item)
    result["capacity"] = capacity
    result["assumptions"] = {
        "hospital": {"fraction": hospital.fraction, "delay_days": hospital.delay,
                     "stay_days": hospital.stay, "beds_per_100k": hospital.beds_per_100k},
        "note": ("Hospital fraction, delay and stay are assumptions chosen by the user, not "
                 "catalogue values. Set them for the place and disease you are planning for."),
        "paired": "Every scenario uses the same input draws as the baseline.",
        "relative_infectiousness": relative_infectiousness,
    }
    # sampled input ranges actually used
    result["inputs"] = {k: _dist(inputs[k]) for k in UNCERTAIN if not np.isnan(inputs[k]).all()
                        and np.ptp(inputs[k]) > 0}
    if sensitivity and samples >= 30:
        result["sensitivity"] = _sensitivity(inputs, outcomes, base_sc.name, scenarios, values,
                                             ranges, vary, pops, parts, norm, days, seed_infections,
                                             seasonality, fatality_by_age, start_day, hospital,
                                             relative_infectiousness, cfr_mode)
    return result


def _sensitivity(inputs, outcomes, base_name, scenarios, values, ranges, vary, pops, parts, norm,
                 days, seed_infections, seasonality, fatality, start_day, hospital, rel, cfr_mode):
    varying = [k for k in UNCERTAIN if k in ranges and np.ptp(inputs[k]) > 0
               and (vary is None or k in vary)]
    out = {"inputs": varying}
    if not varying:
        return out
    X = np.column_stack([inputs[k] for k in varying])
    targets = {"deaths": "deaths", "infections": "infections", "peak hospital demand": "peak_hospital"}
    out["prcc"] = {label: dict(zip(varying, prcc(X, outcomes[base_name][key]).tolist(), strict=True))
                   for label, key in targets.items()}
    # tornado: one input at a time to its low and high value, the rest at their most likely
    tornado = []
    point = {k: np.array([float(values[k])]) if values.get(k) is not None else np.array([np.nan])
             for k in UNCERTAIN}
    for k in varying:
        row = {"input": k, "most_likely": values[k]}
        res = []
        for bound in ranges[k]:
            d = {kk: v.copy() for kk, v in point.items()}
            d[k] = np.array([float(bound)])
            d["cfr_scale"] = np.array([d["cfr"][0] / cfr_mode]) if cfr_mode and not np.isnan(d["cfr"][0]) else np.ones(1)
            r = simulate_batch(d, pops, parts, norm, days, Scenario(""), seed_infections,
                               seasonality, fatality, start_day, hospital, rel)
            res.append({"value": float(bound), "deaths": float(r["deaths"].sum()),
                        "infections": float(r["infections"].sum())})
        row["low"], row["high"] = res
        tornado.append(row)
    d = {kk: v.copy() for kk, v in point.items()}
    d["cfr_scale"] = np.ones(1)
    mid = simulate_batch(d, pops, parts, norm, days, Scenario(""), seed_infections, seasonality,
                         fatality, start_day, hospital, rel)
    out["tornado"] = {"deaths_at_most_likely": float(mid["deaths"].sum()),
                      "infections_at_most_likely": float(mid["infections"].sum()),
                      "rows": tornado}
    return out
