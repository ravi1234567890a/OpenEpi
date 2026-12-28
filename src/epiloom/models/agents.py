"""Simulating an epidemic person by person.

Everyone has an age, a household, a classroom or workplace, and a neighbourhood. Each day, every
infectious person puts pressure on the people in their groups, and susceptible people catch the
infection with a probability that follows from that pressure. People differ in how infectious they
are, so a few cause many infections and most cause none, as real outbreaks show.

The work per day is a handful of passes over arrays, so millions of people are practical on an
ordinary machine. See ``docs/SCALE.md`` for measured speeds.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .population import SETTINGS, Population

S, E, I, R, D = 0, 1, 2, 3, 4
#: How transmission splits between settings when the user gives no other split. Roughly the
#: proportions used in household-and-community influenza models such as FluTE.
WEIGHTS = {"household": 0.3, "classroom": 0.2, "workplace": 0.2, "neighbourhood": 0.3}
#: Household transmission grows with household size more slowly than the number of people in it.
HOUSEHOLD_EXPONENT = 0.5


@dataclass
class Policy:
    """A measure in force between two days.

    ``closures`` are settings that stop entirely. ``reductions`` scale transmission in a setting.
    ``isolation`` is the share of transmission prevented from people with symptoms, after
    ``isolation_delay`` days of symptoms.
    """

    start: float = 0.0
    end: float = np.inf
    closures: tuple[str, ...] = ()
    reductions: dict[str, float] = field(default_factory=dict)
    isolation: float = 0.0
    isolation_delay: float = 1.0
    #: Cities (by number) where the measure applies, to the people who live there. Empty means
    #: everywhere.
    cities: tuple[int, ...] = ()

    def __post_init__(self):
        if self.end <= self.start:
            raise ValueError("A measure must end after it starts.")
        for s in (*self.closures, *self.reductions):
            if s not in SETTINGS:
                raise ValueError(f"'{s}' is not a place people meet. Use: {', '.join(SETTINGS)}.")
        if not 0 <= self.isolation <= 1 or any(not 0 <= v <= 1 for v in self.reductions.values()):
            raise ValueError("Reductions and isolation must be between 0 and 1.")


@dataclass
class Vaccination:
    """A campaign giving ``doses_per_day`` doses, as a share of the population each day."""

    start: float = 0.0
    doses_per_day: float = 0.0
    efficacy: float = 0.9
    oldest_first: bool = True
    minimum_age: int = 0
    #: Days from the dose until it protects.
    delay: float = 14.0

    def __post_init__(self):
        if not 0 <= self.doses_per_day <= 0.2 or not 0 <= self.efficacy <= 1:
            raise ValueError("Doses per day must be at most 20% of the population, and efficacy "
                             "between 0 and 1.")


@dataclass
class AgentResult:
    days: np.ndarray
    #: Counts each day.
    susceptible: np.ndarray
    exposed: np.ndarray
    infectious: np.ndarray
    recovered: np.ndarray
    dead: np.ndarray
    infections: np.ndarray
    symptomatic: np.ndarray
    vaccinated: np.ndarray
    #: Infections each day by the place they happened.
    by_setting: dict[str, np.ndarray]
    #: Infections and deaths by five-year age band over the whole run.
    infections_by_age: np.ndarray
    deaths_by_age: np.ndarray
    #: Secondary infections caused by each person who was infected (0 for most).
    offspring: np.ndarray
    #: Share of infections caused by the most infectious fifth of cases.
    top_fifth_share: float
    peak_day: int
    attack_rate: float
    deaths: int
    people: int
    #: New infections each day in each city, (days + 1, cities), when there are cities.
    by_city: np.ndarray | None = None

    def to_dict(self) -> dict:
        return {
            "days": self.days, "susceptible": self.susceptible, "exposed": self.exposed,
            "infectious": self.infectious, "recovered": self.recovered, "dead": self.dead,
            "infections": self.infections, "symptomatic": self.symptomatic,
            "vaccinated": self.vaccinated, "by_setting": self.by_setting,
            "infections_by_age": self.infections_by_age, "deaths_by_age": self.deaths_by_age,
            "offspring_counts": np.bincount(self.offspring, minlength=11)[:11],
            "top_fifth_share": self.top_fifth_share, "peak_day": self.peak_day,
            "attack_rate": self.attack_rate, "deaths": self.deaths, "people": self.people,
            "by_city": self.by_city,
        }


def _pick_infector(new, chosen_setting, groups, weight, sick, rng):
    """For each new infection, name one infectious person in the group it happened in.

    Infectious people in the group are picked in proportion to how infectious they are, which is
    what makes the record of who-infected-whom match the model's own assumptions.
    """
    source = np.full(len(new), -1, dtype=np.int32)
    spreaders = np.flatnonzero(sick)
    if not len(spreaders):
        return source
    for i, setting in enumerate(SETTINGS):
        want = np.flatnonzero(chosen_setting == i)
        if not len(want):
            continue
        g = groups[setting]
        # Sort the infectious people by group, so each group occupies one slice.
        order = spreaders[np.argsort(g[spreaders], kind="stable")]
        gs = g[order]
        cumulative = np.cumsum(weight[order])
        start = np.searchsorted(gs, g[new[want]], side="left")
        stop = np.searchsorted(gs, g[new[want]], side="right")
        before = np.where(start > 0, cumulative[np.maximum(start - 1, 0)], 0.0)
        total = np.where(stop > start, cumulative[np.minimum(stop, len(cumulative)) - 1] - before, 0)
        target = before + rng.random(len(want)) * np.maximum(total, 1e-12)
        at = np.clip(np.searchsorted(cumulative, target, side="left"), 0, len(order) - 1)
        source[want] = np.where(total > 0, order[at], -1)
    return source


def _gamma(rng, mean, n, shape=4.0):
    """Durations with a realistic spread: never negative, rarely far from the mean."""
    if mean <= 0:
        return np.zeros(n)
    return rng.gamma(shape, mean / shape, n)


def setting_rates(pop: Population, r0: float, infectious_period: float,
                  weights: dict[str, float] | None = None, scale: float = 1.0) -> dict[str, float]:
    """Daily transmission rates per setting that give the wanted R0.

    In a group where contacts are shared out among everyone present (a class, a workplace, a
    neighbourhood), one infectious person causes about ``rate x infectious period`` infections
    whatever the group's size. In a household the number grows with the square root of the
    household size. Adding those up over the settings a person belongs to gives R0.
    """
    w = {**WEIGHTS, **(weights or {})}
    if abs(sum(w.values())) < 1e-9:
        raise ValueError("The settings must carry some transmission between them.")
    sizes = np.bincount(pop.household)
    household_factor = float(np.mean(np.sqrt(np.maximum(sizes[pop.household] - 1, 0))))
    share = {s: (pop.group(s) >= 0).mean() if s != "household" else 1.0 for s in SETTINGS}
    per_unit = {s: (household_factor if s == "household" else 1.0) * share[s] for s in SETTINGS}
    total = sum(w[s] * per_unit[s] for s in SETTINGS)
    if total <= 0:
        raise ValueError("Nobody belongs to any of the settings that carry transmission.")
    factor = scale * r0 / (infectious_period * total)
    return {s: factor * w[s] for s in SETTINGS}


def run_agents(pop: Population, r0: float = 2.5, latent_period: float = 3.0,
               infectious_period: float = 5.0, incubation_period: float = 5.0,
               asymptomatic_fraction: float = 0.3, relative_infectiousness: float = 0.5,
               dispersion_k: float = 0.5, fatality_by_age=None, cfr: float = 0.0,
               immunity_years: float | None = None, seasonality: float = 0.0,
               peak_day: int = 15, initial_infections: int = 20, days: int = 180,
               policies: tuple[Policy, ...] = (), vaccination: Vaccination | None = None,
               weights: dict[str, float] | None = None, imported_per_day: float = 0.0,
               track_offspring: bool = True, index_only: bool = False, rate_scale: float = 1.0,
               behaviour_threshold: float | None = None, behaviour_steepness: float = 2.0,
               seed_city: int | None = None, seed: int = 0) -> AgentResult:
    """Run one epidemic through a population. Returns daily counts and summaries.

    With ``index_only``, people infected during the run never become infectious themselves. That
    leaves exactly the first generation of infections, which is how R0 is measured.

    With ``behaviour_threshold``, people outside their homes cut contacts as illness becomes common:
    transmission outside the household is multiplied by 1 / (1 + (share ill in their city /
    threshold) ^ steepness), the same rule as the compartmental models. ``seed_city`` starts the
    outbreak in one city of a population that has several.
    """
    n = len(pop)
    if not 1 <= initial_infections <= n:
        raise ValueError("Initial infections must fit inside the population.")
    if days < 1 or days > 3650:
        raise ValueError("Choose between 1 and 3,650 days.")
    for value, name in ((r0, "R0"), (infectious_period, "infectious period")):
        if value <= 0:
            raise ValueError(f"The {name} must be above zero.")
    rng = np.random.default_rng(seed)
    rates = setting_rates(pop, r0, infectious_period, weights, rate_scale)
    groups = {s: pop.group(s) for s in SETTINGS}
    sizes = {s: np.bincount(np.maximum(g, 0), minlength=1).astype(np.float32) for s, g in groups.items()}
    inside = {s: g >= 0 for s, g in groups.items()}

    state = np.zeros(n, dtype=np.int8)
    # How infectious each person is, relative to average. A small k means a few people do most of
    # the infecting, which is what makes superspreading possible.
    k = max(float(dispersion_k), 0.01)
    infectiousness = rng.gamma(k, 1 / k, n).astype(np.float32)
    symptomatic = rng.random(n) > asymptomatic_fraction
    infectiousness[~symptomatic] *= relative_infectiousness
    protected = np.zeros(n, dtype=bool)
    timer = np.full(n, np.iinfo(np.int32).max, dtype=np.int32)
    symptom_day = np.full(n, np.iinfo(np.int32).max, dtype=np.int32)
    wane_day = np.full(n, np.iinfo(np.int32).max, dtype=np.int32)
    offspring = np.zeros(n, dtype=np.int32) if track_offspring else np.zeros(0, dtype=np.int32)
    infector = np.full(n, -1, dtype=np.int32) if track_offspring else None

    fatality = (np.asarray(fatality_by_age, dtype=float) if fatality_by_age is not None
                else np.full(101, float(cfr)))
    death_risk = fatality[np.clip(pop.age, 0, len(fatality) - 1)]

    never = np.iinfo(np.int32).max

    def infect(who, day, source=None, first_generation=False):
        state[who] = E
        if index_only and not first_generation:
            timer[who] = never  # they stay infected but never pass it on
        else:
            timer[who] = day + np.maximum(1, np.round(_gamma(rng, latent_period, len(who))))
        symptom_day[who] = day + np.maximum(1, np.round(_gamma(rng, incubation_period, len(who))))
        if track_offspring and source is not None:
            infector[who] = source
            np.add.at(offspring, source[source >= 0], 1)

    n_cities = len(pop.city_names) if pop.city_names else 1
    city = pop.city if pop.city is not None else np.zeros(n, dtype=np.int16)
    city_size = np.bincount(city, minlength=n_cities).astype(float)
    by_city = np.zeros((days + 1, n_cities)) if pop.city_names else None
    if behaviour_threshold is not None and behaviour_threshold <= 0:
        raise ValueError("The behaviour threshold must be above zero.")
    for p in policies:
        if any(not 0 <= c < n_cities for c in p.cities):
            raise ValueError(f"A measure names a city that is not there (there are {n_cities}).")

    if seed_city is None:
        first = rng.choice(n, min(initial_infections, n), replace=False)
    else:
        if not 0 <= seed_city < n_cities:
            raise ValueError("The first infections must start in one of the cities.")
        home = np.flatnonzero(city == seed_city)
        first = rng.choice(home, min(initial_infections, len(home)), replace=False)
    infect(first, 0, first_generation=True)
    if by_city is not None:
        by_city[0] += np.bincount(city[first], minlength=n_cities)
    band = np.minimum(pop.age // 5, 20).astype(int)
    out = {key: np.zeros(days + 1) for key in
           ("susceptible", "exposed", "infectious", "recovered", "dead", "infections",
            "symptomatic", "vaccinated")}
    by_setting = {s: np.zeros(days + 1) for s in SETTINGS}
    by_setting["imported"] = np.zeros(days + 1)
    infections_by_age = np.zeros(21)
    deaths_by_age = np.zeros(21)
    infections_by_age += np.bincount(band[first], minlength=21)
    vaccinated_so_far = 0
    order = np.argsort(-pop.age) if vaccination and vaccination.oldest_first else rng.permutation(n)

    for day in range(days + 1):
        out["susceptible"][day] = np.count_nonzero(state == S)
        out["exposed"][day] = np.count_nonzero(state == E)
        out["infectious"][day] = infectious_now = np.count_nonzero(state == I)
        out["recovered"][day] = np.count_nonzero(state == R)
        out["dead"][day] = np.count_nonzero(state == D)
        out["vaccinated"][day] = vaccinated_so_far
        if day == days:
            break

        # Vaccination: doses go to people who are not already protected.
        if vaccination and day >= vaccination.start and vaccination.doses_per_day > 0:
            n_doses = int(round(vaccination.doses_per_day * n))
            eligible = order[(state[order] != D) & ~protected[order]
                             & (pop.age[order] >= vaccination.minimum_age)][:n_doses]
            if len(eligible):
                works = eligible[rng.random(len(eligible)) < vaccination.efficacy]
                protected[works] = True
                vaccinated_so_far += len(eligible)

        active = [p for p in policies if p.start <= day < p.end]
        local = any(p.cities for p in active)
        if not local:
            closed = {s for p in active for s in p.closures}
            reduce = {s: float(np.prod([1 - p.reductions.get(s, 0.0) for p in active]))
                      for s in SETTINGS}
        else:
            # Measures that apply only in some cities: a factor for each city, given to the
            # people who live there.
            per_city = {s: np.ones(n_cities, dtype=np.float32) for s in SETTINGS}
            for p in active:
                where = list(p.cities) or list(range(n_cities))
                for s in SETTINGS:
                    per_city[s][where] *= 0.0 if s in p.closures else 1 - p.reductions.get(s, 0.0)
            closed = {s for s in SETTINGS if not per_city[s].any()}
            reduce = {s: per_city[s][city] for s in SETTINGS}
        iso_city = np.ones(n_cities)
        for p in active:
            iso_city[list(p.cities) or slice(None)] *= 1 - p.isolation
        delay = min((p.isolation_delay for p in active if p.isolation > 0), default=0.0)

        sick = state == I
        weight = np.where(sick, infectiousness, 0).astype(np.float32)
        if (iso_city < 1).any():
            noticed = sick & symptomatic & (day >= symptom_day + delay)
            weight[noticed] *= iso_city[city[noticed]].astype(np.float32)
        caution = 1.0
        if behaviour_threshold is not None and infectious_now:
            ill = np.bincount(city[sick], minlength=n_cities) / np.maximum(city_size, 1)
            caution = (1.0 / (1.0 + (ill / behaviour_threshold) ** behaviour_steepness))[city]
        season = 1.0 + seasonality * np.cos(2 * np.pi * (day - peak_day) / 365.25)
        force = np.zeros(n, dtype=np.float32)
        contributions = {}
        for s in SETTINGS:
            if s in closed or np.all(reduce[s] <= 0) or rates[s] <= 0 or not infectious_now:
                continue
            g = groups[s]
            total = np.bincount(np.maximum(g, 0), weights=weight, minlength=len(sizes[s]))
            here = np.where(inside[s], total[np.maximum(g, 0)] - weight, 0.0)
            if s == "household":
                denom = np.maximum(sizes[s][np.maximum(g, 0)] - 1, 1) ** HOUSEHOLD_EXPONENT
            else:
                denom = np.maximum(sizes[s][np.maximum(g, 0)], 1)
            part = rates[s] * reduce[s] * season * here / denom
            if s != "household":
                part = part * caution
            part = part.astype(np.float32)
            force += part
            contributions[s] = part

        at_risk = (state == S) & ~protected
        p_infect = -np.expm1(-force)
        caught = at_risk & (rng.random(n) < p_infect)
        new = np.flatnonzero(caught)
        if len(new):
            # Decide where each infection happened, in proportion to the pressure from each place.
            if contributions:
                parts = np.stack([contributions.get(s, np.zeros(1, dtype=np.float32))[new]
                                  if s in contributions else np.zeros(len(new), dtype=np.float32)
                                  for s in SETTINGS])
                pick = (np.cumsum(parts, axis=0) / np.maximum(parts.sum(axis=0), 1e-12)
                        < rng.random(len(new))).sum(axis=0)
                for i, s in enumerate(SETTINGS):
                    by_setting[s][day + 1] += np.count_nonzero(pick == i)
            source = None
            if track_offspring and contributions:
                source = _pick_infector(new, pick, groups, weight, sick, rng)
            infect(new, day, source)
            infections_by_age += np.bincount(band[new], minlength=21)

        if imported_per_day > 0:
            arrivals = rng.poisson(imported_per_day)
            free = np.flatnonzero((state == S) & ~protected)
            if arrivals and len(free):
                who = rng.choice(free, min(arrivals, len(free)), replace=False)
                infect(who, day)
                by_setting["imported"][day + 1] += len(who)
                if by_city is not None:
                    by_city[day + 1] += np.bincount(city[who], minlength=n_cities)
                infections_by_age += np.bincount(band[who], minlength=21)

        out["infections"][day + 1] = len(new) + by_setting["imported"][day + 1]
        if by_city is not None and len(new):
            by_city[day + 1] += np.bincount(city[new], minlength=n_cities)
        out["symptomatic"][day + 1] = np.count_nonzero(symptomatic[new]) if len(new) else 0

        # Move people on: exposed become infectious, infectious recover or die.
        becoming = np.flatnonzero((state == E) & (timer <= day + 1))
        if len(becoming):
            state[becoming] = I
            timer[becoming] = day + 1 + np.maximum(
                1, np.round(_gamma(rng, infectious_period, len(becoming))))
        leaving = np.flatnonzero((state == I) & (timer <= day + 1))
        if len(leaving):
            dies = leaving[symptomatic[leaving] & (rng.random(len(leaving)) < death_risk[leaving])]
            lives = np.setdiff1d(leaving, dies, assume_unique=True)
            state[dies] = D
            state[lives] = R
            deaths_by_age += np.bincount(band[dies], minlength=21)
            if immunity_years:
                wane_day[lives] = day + 1 + np.maximum(
                    1, np.round(_gamma(rng, immunity_years * 365.25, len(lives), shape=2.0)))
        if immunity_years:
            back = np.flatnonzero((state == R) & (wane_day <= day + 1))
            if len(back):
                state[back] = S
                wane_day[back] = np.iinfo(np.int32).max

    ever = infections_by_age.sum()
    share = 0.0
    caused = np.zeros(0, dtype=np.int32)
    if track_offspring:
        # Only people who were themselves infected can have passed it on.
        caught_it = state != S
        caught_it |= wane_day < never
        caused = np.sort(offspring[caught_it])[::-1]
        if caused.sum() > 0:
            top = max(1, int(round(0.2 * len(caused))))
            share = float(caused[:top].sum() / caused.sum())
    return AgentResult(
        np.arange(days + 1), out["susceptible"], out["exposed"], out["infectious"],
        out["recovered"], out["dead"], out["infections"], out["symptomatic"], out["vaccinated"],
        by_setting, infections_by_age, deaths_by_age, offspring, share,
        int(np.argmax(out["infections"])), float(ever / n), int(out["dead"][-1]), n, by_city)


def calibrate(pop: Population, r0: float, cases: int = 1500, rounds: int = 4, seed: int = 0,
              **params) -> dict:
    """Find the rate scale that makes the simulated R0 match the one asked for.

    The simple formula behind ``setting_rates`` overshoots, because two infectious people in the
    same small group compete for the same susceptible people, and because a day's exposure cannot
    infect someone more than once. How much it overshoots depends on the population and on R0, so
    it is measured here rather than derived: a few short runs, each with the second generation
    frozen, and a secant search on the scale.
    """
    history = []
    scale = 1.0
    measured = measure_r0(pop, cases=cases, seed=seed, r0=r0, rate_scale=scale, **params)["r0"]
    history.append((scale, measured))
    if measured <= 0:
        return {"scale": 1.0, "measured_r0": 0.0, "target": r0, "history": history}
    scale = r0 / measured
    for i in range(rounds - 1):
        measured = measure_r0(pop, cases=cases, seed=seed + 100 * (i + 1), r0=r0,
                              rate_scale=scale, **params)["r0"]
        history.append((scale, measured))
        if abs(measured - r0) < 0.02 * r0 or measured <= 0:
            break
        (s1, m1), (s2, m2) = history[-2], history[-1]
        step = (r0 - m2) * (s2 - s1) / (m2 - m1) if abs(m2 - m1) > 1e-9 else 0.0
        scale = float(np.clip(s2 + step, 0.2 * s2, 5 * s2))
    best = min(history, key=lambda h: abs(h[1] - r0))
    return {"scale": best[0], "measured_r0": best[1], "target": r0,
            "history": [{"scale": s, "r0": m} for s, m in history]}


def measure_r0(pop: Population, cases: int = 400, seed: int = 0, **params) -> dict:
    """Measure R0 by counting who the first cases infect, with nobody else passing it on.

    This is the definition of R0: the average number of people one case infects in a population
    where everyone else is susceptible. Because the second generation is frozen, the count cannot
    be inflated by onward spread.
    """
    p = {**params, "initial_infections": cases, "index_only": True, "track_offspring": False,
         "imported_per_day": 0.0, "vaccination": None, "policies": (),
         "days": int(np.ceil(params.get("latent_period", 3)
                             + 6 * params.get("infectious_period", 5))) + 5}
    r = run_agents(pop, seed=seed, **p)
    secondary = r.infections[1:].sum()
    return {"r0": float(secondary / cases), "cases": cases,
            "standard_error": float(np.sqrt(secondary) / cases)}
