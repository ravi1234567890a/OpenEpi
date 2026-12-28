"""Simulating a pandemic across countries.

Every country is a population split into five-year age bands, with its own mixing pattern worked
out from its households and age structure. People fly between countries along real airline routes,
carrying the infection with them. Measures can be set to switch on by themselves when a country's
case rate crosses a threshold, which is closer to how countries actually behaved than fixed dates.

Because it works on 196 countries and 21 age bands rather than on individuals, a run of several
years takes seconds.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache

import numpy as np

from ..data.world import cities_of, countries, country, travel_matrix
from .population import make_population, transmission_matrix

BANDS = 21
SETTINGS = ("household", "classroom", "workplace", "neighbourhood")
#: Share of transmission in each setting, used to weigh the contact matrices together.
WEIGHTS = {"household": 0.3, "classroom": 0.2, "workplace": 0.2, "neighbourhood": 0.3}


@lru_cache(maxsize=512)
def mixing_parts(code: str, year: int, seed: int = 0, sample: int = 60_000):
    """Contacts per day between age bands in a country, one matrix for each setting.

    Returns the weighted matrices (household, classroom, workplace, neighbourhood) and the scale
    that makes their sum average one contact. Keeping the settings apart lets a scenario close
    schools or send people home from work without touching the rest.
    """
    pop = make_population(sample, code, year, seed=(zlib.crc32(f"{code}:{year}".encode()) + seed) % (2**31))
    # Each setting is scaled to the same average reach before the weights are applied, so a weight
    # of 0.3 for homes really does mean 30% of transmission, exactly as in the person-by-person
    # model. The shape of each matrix, which is what carries the age pattern, is untouched.
    parts = []
    for s in SETTINGS:
        m = transmission_matrix(pop, s, bands=BANDS)
        parts.append(WEIGHTS[s] * m / max(m.sum(axis=1).mean(), 1e-12))
    parts = np.stack(parts)
    return parts, float(max(parts.sum(axis=0).sum(axis=1).mean(), 1e-12))


def mixing(code: str, year: int, seed: int = 0, sample: int = 60_000) -> np.ndarray:
    """Contacts per day between age bands in a country, from a sample population of that country.

    The same household, school and workplace rules as the person-by-person model, so the two
    models describe the same society.
    """
    parts, norm = mixing_parts(code, year, seed, sample)
    return parts.sum(axis=0) / norm


def mean_reach(m: np.ndarray, shares: np.ndarray, susceptibility=None) -> float:
    """People a randomly chosen person reaches per day, averaged over the population.

    This is the definition of R0 both models here use: the average number of people one case
    infects when nobody else is immune. It is what you get by releasing one infection at random
    and counting, which is what the person-by-person model measures.
    """
    s = np.ones(BANDS) if susceptibility is None else np.asarray(susceptibility)
    return float(np.sum(shares * (m * s[None, :]).sum(axis=1)))


def next_generation_r0(m: np.ndarray, shares: np.ndarray, infectious_period: float,
                       susceptibility=None) -> float:
    """The textbook R0 for structured populations: the largest eigenvalue of the next-generation
    matrix. It is higher than the average above whenever some ages mix more than others, because
    an epidemic settles into spreading through the busiest group rather than a random one."""
    s = np.ones(BANDS) if susceptibility is None else np.asarray(susceptibility)
    # Reciprocity makes the matrix with population ratios similar to m itself, so m is enough.
    k = infectious_period * (s[:, None] * m)
    return float(np.max(np.abs(np.linalg.eigvals(k))))


@dataclass
class Trigger:
    """A measure a country switches on by itself once cases pass a threshold."""

    #: Weekly reported cases per 100,000 people that switch the measure on.
    cases_per_100k: float = 50.0
    reduction: float = 0.4
    #: Days the measure stays on once triggered.
    duration: int = 60
    #: Share of transmission still prevented after it is lifted (habits that persist).
    afterwards: float = 0.0

    def __post_init__(self):
        if not 0 <= self.reduction <= 0.95 or not 0 <= self.afterwards <= 0.95:
            raise ValueError("Reductions must be between 0 and 0.95.")
        if self.duration < 1:
            raise ValueError("A measure must last at least a day.")


@dataclass
class Rollout:
    """A vaccination campaign across countries."""

    start_day: int = 60
    #: Doses per day, as a share of the world's population.
    doses_per_day: float = 0.004
    efficacy: float = 0.8
    #: "even" gives every country the same share of its people each day. "rich_first" sends doses
    #: to higher-income countries first, which is closer to what happened with COVID-19.
    allocation: str = "even"
    oldest_first: bool = True

    def __post_init__(self):
        if self.allocation not in ("even", "rich_first", "none"):
            raise ValueError("Allocation must be 'even', 'rich_first' or 'none'.")
        if not 0 <= self.doses_per_day <= 0.05 or not 0 <= self.efficacy <= 1:
            raise ValueError("Doses per day must be at most 5% of the world a day.")


@dataclass
class WorldResult:
    codes: list[str]
    names: list[str]
    dates: list[str]
    #: Daily totals for the world.
    infections: np.ndarray
    deaths: np.ndarray
    #: (days, countries)
    infections_by_country: np.ndarray
    deaths_by_country: np.ndarray
    immune_share: np.ndarray
    measures_on: np.ndarray
    vaccinated_by_country: np.ndarray
    #: Day each country passed its first 100 infections, or -1.
    arrival_day: np.ndarray
    infections_by_age: np.ndarray
    deaths_by_age: np.ndarray
    totals: dict
    settings: dict = field(default_factory=dict)
    #: For countries split into cities: each place's name, country, daily infections and the days
    #: its measures were on.
    places: list = field(default_factory=list)


def _allocation(codes, pops, how) -> np.ndarray:
    if how == "none":
        return np.zeros(len(codes))
    if how == "even":
        return pops / pops.sum()
    gdp = np.array([countries()[c].get("gdp_per_capita") or 0.0 for c in codes])
    # Richer countries first: they take doses in proportion to income, so poorer ones wait.
    weight = pops * np.maximum(gdp, 100.0) ** 2
    return weight / weight.sum()


def run_world(disease: dict, start: str = "2027-03-01", days: int = 540,
              seed_country: str = "CHN", seed_infections: int = 100,
              travel_rate: float = 0.0015, trigger: Trigger | None = None,
              rollout: Rollout | None = None, seasonality: float = 0.15,
              susceptibility_by_age=None, reporting: float = 0.3,
              only: list[str] | None = None, split: list[str] | None = None,
              cities_per_country: int = 5, domestic_travel: float = 0.01,
              seed: int = 0) -> WorldResult:
    """Run a pandemic forward from a date, across every country.

    ``disease`` holds r0, latent_period, infectious_period, asymptomatic_fraction,
    relative_infectiousness, immunity_years and fatality_by_age.

    Countries in ``split`` are divided into their ``cities_per_country`` largest cities (Natural
    Earth's approximate metropolitan populations) and the rest of the country. Each place mixes on
    its own, triggers its own measures, and exchanges travellers with the other places of its
    country (``domestic_travel``: share of people travelling each day, by a gravity model) and,
    through the country's flights, with other countries.
    """
    start_date = date.fromisoformat(start)
    if not 1 <= days <= 3650:
        raise ValueError("Choose between 1 and 3,650 days.")
    if not 0 <= travel_rate <= 0.05:
        raise ValueError("Travel must be between 0 and 5% of people flying abroad each day.")
    codes = sorted(only or countries())
    if seed_country not in codes:
        raise ValueError(f"{seed_country} is not in this run.")
    year = start_date.year
    # Seasonality follows the calendar: transmission peaks in mid-January wherever the run starts.
    start_doy = start_date.timetuple().tm_yday - 1
    pops = np.array([[country(c)["ages_in"](year)[min(b, 20)] for b in range(BANDS)] for c in codes])
    pops = np.maximum(pops, 1.0)
    n = pops.sum(axis=1)
    names = [countries()[c]["name"] for c in codes]
    share = travel_matrix(codes)
    # Travel has to be balanced: as many people fly back as fly out, or hub countries would grow
    # without limit. The daily exchange between two countries is the average of what each would
    # send the other, so every country keeps its own population.
    gross = share * n[:, None]
    exchange = travel_rate * (gross + gross.T) / 2
    np.fill_diagonal(exchange, 0.0)

    # Places: a country, or one of its largest cities and the rest of it.
    if not 0 <= domestic_travel <= 0.2:
        raise ValueError("Domestic travel must be between 0 and 20% of people a day.")
    if not 1 <= cities_per_country <= 10:
        raise ValueError("Split a country into between 1 and 10 cities.")
    split = {c.upper() for c in (split or [])}
    unknown = split - set(codes)
    if unknown:
        raise ValueError(f"Cannot split {', '.join(sorted(unknown))}: not in this run.")
    pc, ps, pnames, ppos = [], [], [], []
    for ci, c in enumerate(codes):
        info = countries()[c]
        towns = cities_of(c)[:cities_per_country] if c in split else []
        if c in split and not towns:
            raise ValueError(f"There are no cities on file for {info['name']}.")
        part = np.array([t["people"] for t in towns], dtype=float) / n[ci]
        if part.sum() > 0.9:
            part *= 0.9 / part.sum()
        for t, f in zip(towns, part):
            pc.append(ci)
            ps.append(f)
            pnames.append(t["name"])
            ppos.append((t["lat"], t["lon"]))
        pc.append(ci)
        ps.append(1.0 - part.sum())
        pnames.append(f"Rest of {info['name']}" if towns else info["name"])
        ppos.append((info["lat"], info["lon"]))
    pc, ps = np.array(pc), np.array(ps, dtype=float)
    places = len(pc)
    ppops = pops[pc] * ps[:, None]
    pn = ppops.sum(axis=1)
    # International travellers leave and arrive through a split country's cities (where the
    # airports are), in proportion to their population; the rest of the country is reached by
    # domestic travel.
    gate = np.array([0.0 if (codes[pc[i]] in split and pnames[i].startswith("Rest of ")) else ps[i]
                     for i in range(len(pc))])
    gate = gate / np.bincount(pc, weights=gate, minlength=len(codes))[pc]
    flows = exchange[pc][:, pc] * gate[:, None] * gate[None, :]
    if split and domestic_travel > 0:
        from .structure import gravity_travel

        for c in split:
            idx = np.flatnonzero(pc == codes.index(c))
            w = gravity_travel(pn[idx] / pn[idx].sum(), 1.0, [ppos[i] for i in idx])
            home = domestic_travel * pn[idx, None] * w
            flows[np.ix_(idx, idx)] = (home + home.T) / 2
    np.fill_diagonal(flows, 0.0)
    moving = flows / np.maximum(pn[:, None], 1.0)

    def by_country(x):
        """Sum a value per place into a value per country."""
        return np.bincount(pc, weights=x, minlength=len(codes))

    r0 = float(disease["r0"])
    latent = max(float(disease.get("latent_period", 3.0)), 0.1)
    infectious = max(float(disease.get("infectious_period", 5.0)), 0.1)
    asymptomatic = float(disease.get("asymptomatic_fraction", 0.3))
    rel = float(disease.get("relative_infectiousness", 0.5))
    immunity = disease.get("immunity_years")
    fatality = np.asarray(disease.get("fatality_by_age", np.full(BANDS, 0.01)), dtype=float)
    if fatality.shape != (BANDS,):
        raise ValueError(f"Fatality by age needs {BANDS} values, one per five-year band.")
    sus = np.ones(BANDS) if susceptibility_by_age is None else np.asarray(susceptibility_by_age)

    # One transmission rate per country, set so that each country's own mixing gives this R0.
    # People without symptoms pass on less, which lowers the average, so it is divided out here.
    catching = (1 - asymptomatic) + asymptomatic * rel
    # The seed changes the sample population each country's mixing is worked out from, which is
    # the only randomness in this model; everything after it is deterministic.
    country_matrices = np.stack([mixing(c, year, seed) for c in codes])
    country_betas = np.array([r0 / (catching * infectious * mean_reach(m, pops[i] / n[i], sus))
                              for i, m in enumerate(country_matrices)])
    # The eigenvalue version of R0, reported so the difference is visible rather than hidden.
    eigen = [float(country_betas[i] * catching * next_generation_r0(m, pops[i] / n[i], infectious, sus))
             for i, m in enumerate(country_matrices)]
    # A city mixes like the rest of its country.
    matrices, betas = country_matrices[pc], country_betas[pc]

    S = ppops.copy()
    E = np.zeros_like(S)
    I = np.zeros_like(S)
    A = np.zeros_like(S)
    R = np.zeros_like(S)
    Dead = np.zeros_like(S)
    V = np.zeros_like(S)
    # The outbreak starts in the seed country's largest city, or the country if it is not split.
    start_c = codes.index(seed_country)
    start_i = int(np.flatnonzero(pc == start_c)[np.argmax(gate[pc == start_c])])
    seed_share = ppops[start_i] / pn[start_i]
    E[start_i] += seed_infections * seed_share
    S[start_i] -= seed_infections * seed_share

    out = {k: np.zeros((days + 1, len(codes))) for k in
           ("infections", "deaths", "immune", "measures", "vaccinated")}
    place_infections = np.zeros((days + 1, places)) if split else None
    place_measures = np.zeros(places)
    infections_by_age = np.zeros(BANDS)
    deaths_by_age = np.zeros(BANDS)
    arrival = np.full(len(codes), -1)
    measure_until = np.full(places, -1.0)
    ever_triggered = np.zeros(places, dtype=bool)
    recent = np.zeros((7, places))
    doses_share = _allocation(codes, n, rollout.allocation if rollout else "none")
    total_infections = np.zeros(len(codes))

    for day in range(days + 1):
        out["immune"][day] = by_country(R.sum(axis=1) + V.sum(axis=1)) / n
        on_now = (measure_until >= day).astype(float)
        out["measures"][day] = by_country(on_now * pn) / n
        place_measures += on_now
        out["vaccinated"][day] = by_country(V.sum(axis=1)) / n
        if day == days:
            break
        season = 1.0 + seasonality * np.cos(2 * np.pi * (day + start_doy - 15) / 365.25)

        on = on_now
        after = np.where(ever_triggered & (measure_until < day), 1.0, 0.0)
        cut = 1.0
        if trigger is not None:
            cut = 1 - (on * trigger.reduction + after * trigger.afterwards)
        infectious_people = I + rel * A
        # force[c, a] = beta * sum_b contacts(a, b) * infectious share of band b
        shares = infectious_people / np.maximum(ppops, 1)
        force = season * (betas * cut)[:, None] * np.einsum("cab,cb->ca", matrices, shares)
        new = S * -np.expm1(-force * sus[None, :])
        new = np.minimum(new, S)

        S -= new
        E += new
        new_place = new.sum(axis=1)
        new_country = by_country(new_place)
        total_infections += new_country
        infections_by_age += new.sum(axis=0)
        out["infections"][day + 1] = new_country
        if place_infections is not None:
            place_infections[day + 1] = new_place
        recent[day % 7] = new_place

        # Travel: people move and the same number move back, carrying whatever they have.
        if travel_rate > 0 or (split and domestic_travel > 0):
            # A place with measures in force cuts its travel, and so does travel towards it.
            open_now = 1 - np.where(on > 0, 0.6, 0.0)
            pairs = moving * np.minimum(open_now[:, None], open_now[None, :])
            leaving_share = pairs.sum(axis=1)[:, None]
            for compartment in (S, E, I, A, R, V):
                arriving = pairs.T @ compartment
                compartment -= leaving_share * compartment
                compartment += arriving

        progressing = E / latent
        E -= progressing
        I += (1 - asymptomatic) * progressing
        A += asymptomatic * progressing
        recovering_i = I / infectious
        recovering_a = A / infectious
        I -= recovering_i
        A -= recovering_a
        died = recovering_i * fatality[None, :]
        Dead += died
        deaths_by_age += died.sum(axis=0)
        out["deaths"][day + 1] = by_country(died.sum(axis=1))
        R += recovering_i - died + recovering_a
        if immunity:
            back = R / (immunity * 365.25)
            R -= back
            S += back

        if rollout and day >= rollout.start_day and rollout.doses_per_day > 0:
            # Each country shares its doses between its places by population.
            doses = rollout.doses_per_day * n.sum() * doses_share[pc] * ps
            for c in np.flatnonzero(doses > 0):
                left = doses[c]
                order = range(BANDS - 1, -1, -1) if rollout.oldest_first else range(BANDS)
                for b in order:
                    if left <= 0:
                        break
                    give = min(left, S[c, b])
                    works = give * rollout.efficacy
                    S[c, b] -= works
                    V[c, b] += works
                    left -= give

        if trigger is not None:
            weekly = recent.sum(axis=0) * reporting / pn * 1e5
            fire = (weekly >= trigger.cases_per_100k) & (measure_until < day)
            measure_until[fire] = day + trigger.duration
            ever_triggered |= fire
        arrived = (total_infections >= 100) & (arrival < 0)
        arrival[arrived] = day

    place_list = []
    if split:
        for i in range(places):
            if codes[pc[i]] in split:
                place_list.append({
                    "name": pnames[i], "country": codes[pc[i]], "people": float(pn[i]),
                    "infections": place_infections[:, i],
                    "peak_day": int(np.argmax(place_infections[:, i])),
                    "measure_days": int(place_measures[i])})
    totals = {
        "infections": float(total_infections.sum()),
        "deaths": float(Dead.sum()),
        "infections_per_person": float(total_infections.sum() / n.sum()),
        "peak_day": int(np.argmax(out["infections"].sum(axis=1))),
        "peak_infections": float(out["infections"].sum(axis=1).max()),
        "countries_reached": int((arrival >= 0).sum()),
        "days_to_half_the_world": int(np.median(arrival[arrival >= 0])) if (arrival >= 0).any() else -1,
        "population": float(n.sum()),
        "r0_average": r0,
        "r0_eigenvalue": float(np.mean(eigen)),
    }
    dates = [(start_date + timedelta(days=d)).isoformat() for d in range(days + 1)]
    return WorldResult(
        codes, names, dates, out["infections"].sum(axis=1), out["deaths"].sum(axis=1),
        out["infections"], out["deaths"], out["immune"], out["measures"], out["vaccinated"],
        arrival, infections_by_age, deaths_by_age, totals,
        {"r0": r0, "start": start, "days": days, "seed_country": seed_country,
         "travel_rate": travel_rate, "seasonality": seasonality, "split": sorted(split)},
        place_list)
