"""The model catalogue. All rates are per day; all periods are in days."""

from __future__ import annotations

import numpy as np

from .core import CompartmentModel, Parameter, Reaction

_BETA = Parameter("beta", 0.5, 0.01, 5.0, "New infections one infectious person causes per day, early on", "per day")
_INF = Parameter("infectious_period", 5.0, 0.5, 30.0, "Mean time spent infectious", "days")
_INC = Parameter("latent_period", 3.0, 0.2, 21.0, "Mean time from infection to infectious", "days")
_WANE = Parameter("immunity_duration", 180.0, 10.0, 3650.0, "Mean time until immunity is lost", "days")

_MIXING = "Everyone mixes evenly with everyone else."
_EXP = "Time in each stage is exponentially distributed."
_CLOSED = "No births, unrelated deaths or migration."


def _infect(x, p):
    return p["beta"] * x["S"] * x["I"] / x["N"]


def _recover(x, p):
    return x["I"] / p["infectious_period"]


def _progress(x, p):
    return x["E"] / p["latent_period"]


SIR = CompartmentModel(
    "sir", "SIR", "Susceptible, infectious, recovered. The baseline epidemic model.",
    ("S", "I", "R"), ("I",), (_BETA, _INF),
    (Reaction("infection", _infect, {"S": -1, "I": 1}, infection=True),
     Reaction("recovery", _recover, {"I": -1, "R": 1}, leaves="I")),
    ("infection",), {"I": 1.0},
    assumptions=(_MIXING, _EXP, _CLOSED, "Recovery gives permanent immunity.",
                 "People are infectious as soon as they are infected."),
)

SIS = CompartmentModel(
    "sis", "SIS", "Recovery gives no immunity, so infection can settle at a steady level.",
    ("S", "I"), ("I",), (_BETA, _INF),
    (Reaction("infection", _infect, {"S": -1, "I": 1}, infection=True),
     Reaction("recovery", _recover, {"I": -1, "S": 1}, leaves="I")),
    ("infection",), {"I": 1.0},
    assumptions=(_MIXING, _EXP, _CLOSED, "Recovery gives no immunity."),
)

SIRS = CompartmentModel(
    "sirs", "SIRS", "SIR with immunity that wears off, which allows repeated waves.",
    ("S", "I", "R"), ("I",), (_BETA, _INF, _WANE),
    (Reaction("infection", _infect, {"S": -1, "I": 1}, infection=True),
     Reaction("recovery", _recover, {"I": -1, "R": 1}, leaves="I"),
     Reaction("waning", lambda x, p: x["R"] / p["immunity_duration"], {"R": -1, "S": 1},
              leaves="R")),
    ("infection",), {"I": 1.0},
    assumptions=(_MIXING, _EXP, _CLOSED, "Immunity is complete until it is lost."),
)

SEIR = CompartmentModel(
    "seir", "SEIR", "Adds an exposed stage: infected, but not yet infectious.",
    ("S", "E", "I", "R"), ("E", "I"), (_BETA, _INC, _INF),
    (Reaction("infection", _infect, {"S": -1, "E": 1}, infection=True),
     Reaction("onset", _progress, {"E": -1, "I": 1}, leaves="E"),
     Reaction("recovery", _recover, {"I": -1, "R": 1}, leaves="I")),
    ("onset",), {"I": 1.0},
    assumptions=(_MIXING, _EXP, _CLOSED, "Recovery gives permanent immunity.",
                 "Symptoms begin when infectiousness begins."),
)

SEIRD = CompartmentModel(
    "seird", "SEIRD", "SEIR that also tracks deaths from the disease.",
    ("S", "E", "I", "R", "D"), ("E", "I"),
    (_BETA, _INC, _INF,
     Parameter("fatality", 0.02, 0.0, 1.0, "Share of infections that are fatal")),
    (Reaction("infection", _infect, {"S": -1, "E": 1}, infection=True),
     Reaction("onset", _progress, {"E": -1, "I": 1}, leaves="E"),
     Reaction("recovery", lambda x, p: (1 - p["fatality"]) * _recover(x, p), {"I": -1, "R": 1},
              leaves="I"),
     Reaction("death", lambda x, p: p["fatality"] * _recover(x, p), {"I": -1, "D": 1},
              leaves="I")),
    ("onset",), {"I": 1.0},
    assumptions=(_MIXING, _EXP, "No births, unrelated deaths or migration.",
                 "Deaths happen at the same pace as recoveries.", "The dead do not transmit."),
)

SEIAR = CompartmentModel(
    "seiar", "SEIAR", "SEIR where some infections never show symptoms and go uncounted.",
    ("S", "E", "I", "A", "R"), ("E", "I", "A"),
    (_BETA, _INC, _INF,
     Parameter("asymptomatic", 0.35, 0.0, 1.0, "Share of infections without symptoms"),
     Parameter("relative_infectiousness", 0.5, 0.0, 1.0,
               "Infectiousness of asymptomatic people relative to symptomatic people")),
    (Reaction("infection",
              lambda x, p: p["beta"] * x["S"]
              * (x["I"] + p["relative_infectiousness"] * x["A"]) / x["N"],
              {"S": -1, "E": 1}, infection=True),
     Reaction("onset", lambda x, p: (1 - p["asymptomatic"]) * _progress(x, p), {"E": -1, "I": 1},
              leaves="E"),
     Reaction("silent", lambda x, p: p["asymptomatic"] * _progress(x, p), {"E": -1, "A": 1},
              leaves="E"),
     Reaction("recovery", _recover, {"I": -1, "R": 1}, leaves="I"),
     Reaction("silent_recovery", lambda x, p: x["A"] / p["infectious_period"], {"A": -1, "R": 1},
              leaves="A")),
    ("onset",), {"I": 1.0},
    assumptions=(_MIXING, _EXP, _CLOSED, "Only symptomatic infections are reported as cases."),
)

SIR_DEMOGRAPHY = CompartmentModel(
    "sir_demography", "SIR with births and deaths",
    "Births refill the susceptible pool, so the infection can become endemic.",
    ("S", "I", "R"), ("I",),
    (_BETA, _INF, Parameter("lifespan", 70.0, 1.0, 100.0, "Mean lifespan", "years")),
    (Reaction("infection", _infect, {"S": -1, "I": 1}, infection=True),
     Reaction("recovery", _recover, {"I": -1, "R": 1}, leaves="I"),
     Reaction("birth", lambda x, p: x["N"] / (365.25 * p["lifespan"]), {"S": 1}, source=True),
     Reaction("death_s", lambda x, p: x["S"] / (365.25 * p["lifespan"]), {"S": -1}),
     Reaction("death_i", lambda x, p: x["I"] / (365.25 * p["lifespan"]), {"I": -1}),
     Reaction("death_r", lambda x, p: x["R"] / (365.25 * p["lifespan"]), {"R": -1})),
    ("infection",), {"I": 1.0},
    assumptions=(_MIXING, _EXP, "Birth and death rates are equal.", "Everyone is born susceptible."),
)


def _group_activity(p):
    """Activity of the high and low groups, scaled so that average activity is 1."""
    f, r = p["high_fraction"], p["activity_ratio"]
    low = 1.0 / (f * r + 1 - f)
    return low * r, low


def _group_force(x, p):
    # Proportionate mixing: contacts are made in proportion to each group's activity.
    hi, lo = _group_activity(p)
    return p["beta"] * (hi * x["Ih"] + lo * x["Il"]) / x["N"]


SIR_TWO_GROUP = CompartmentModel(
    "sir_two_group", "SIR with two activity groups",
    "A small, highly active group and everyone else, to test what uneven contact does.",
    ("Sh", "Sl", "Ih", "Il", "R"), ("Ih", "Il"),
    (_BETA, _INF,
     Parameter("high_fraction", 0.2, 0.01, 0.99, "Share of people in the high-activity group"),
     Parameter("activity_ratio", 5.0, 1.0, 50.0, "Contacts of the high group relative to the low")),
    (Reaction("infection_high", lambda x, p: _group_activity(p)[0] * x["Sh"] * _group_force(x, p),
              {"Sh": -1, "Ih": 1}, infection=True),
     Reaction("infection_low", lambda x, p: _group_activity(p)[1] * x["Sl"] * _group_force(x, p),
              {"Sl": -1, "Il": 1}, infection=True),
     Reaction("recovery_high", lambda x, p: x["Ih"] / p["infectious_period"], {"Ih": -1, "R": 1},
              leaves="Ih"),
     Reaction("recovery_low", lambda x, p: x["Il"] / p["infectious_period"], {"Il": -1, "R": 1},
              leaves="Il")),
    ("infection_high", "infection_low"), {"Il": 1.0},
    susceptible=lambda p: {"Sh": p["high_fraction"], "Sl": 1 - np.asarray(p["high_fraction"])},
    assumptions=("Contacts are proportionate to activity.", _EXP, _CLOSED,
                 "Average contact rate matches the plain SIR model with the same beta."),
)

def staged_seir(latent_stages: int = 3, infectious_stages: int = 3) -> CompartmentModel:
    """SEIR with each stage split into equal steps, so stage lengths follow a gamma (Erlang) shape.

    With ``n`` steps of mean D/n each, the time spent in a stage still averages D but its
    coefficient of variation falls from 1 to 1/sqrt(n). Real latent and infectious periods are
    much less variable than the exponential of plain SEIR, and that changes the growth rate (and so
    the R0 read from an epidemic curve) while leaving R0 itself, beta times D, unchanged.
    """
    m, n = int(latent_stages), int(infectious_stages)
    if m < 1 or n < 1:
        raise ValueError("Each stage needs at least one step.")
    es = tuple(f"E{k}" for k in range(1, m + 1)) if m > 1 else ("E",)
    is_ = tuple(f"I{k}" for k in range(1, n + 1)) if n > 1 else ("I",)

    def infect(x, p):
        return p["beta"] * x["S"] * sum(x[c] for c in is_) / x["N"]

    def step(c, period, count):
        return lambda x, p: count * x[c] / p[period]

    reactions = [Reaction("infection", infect, {"S": -1, es[0]: 1}, infection=True)]
    for a, b in zip(es[:-1], es[1:]):
        reactions.append(Reaction(f"latent_{a}", step(a, "latent_period", m), {a: -1, b: 1}, leaves=a))
    reactions.append(Reaction("onset", step(es[-1], "latent_period", m), {es[-1]: -1, is_[0]: 1},
                              leaves=es[-1]))
    for a, b in zip(is_[:-1], is_[1:]):
        reactions.append(Reaction(f"infectious_{a}", step(a, "infectious_period", n), {a: -1, b: 1},
                                  leaves=a))
    reactions.append(Reaction("recovery", step(is_[-1], "infectious_period", n), {is_[-1]: -1, "R": 1},
                              leaves=is_[-1]))
    groups = {g: cs for g, cs in (("E", es), ("I", is_)) if len(cs) > 1}
    cv = lambda k: f"{1 / np.sqrt(k):.2f}"  # noqa: E731
    return CompartmentModel(
        "seir_gamma" if (m, n) == (3, 3) else f"seir_gamma_{m}_{n}",
        "SEIR with realistic stage lengths",
        "SEIR where the latent and infectious periods vary less, as real ones do.",
        ("S", *es, *is_, "R"), (*es, *is_), (_BETA, _INC, _INF),
        tuple(reactions), ("onset",), {is_[0]: 1.0}, groups=groups,
        assumptions=(_MIXING, _CLOSED, "Recovery gives permanent immunity.",
                     f"The latent period has a gamma shape with {m} steps (coefficient of "
                     f"variation {cv(m)}), the infectious period {n} steps ({cv(n)}); plain SEIR "
                     "is 1 for both.",
                     "Infectiousness is the same throughout the infectious period."),
    )


SEIR_GAMMA = staged_seir(3, 3)

#: The three age groups of the age-structured model: label and compartment suffix.
AGE_GROUPS = (("Children, 0 to 19", "child"), ("Adults, 20 to 64", "adult"),
              ("Older adults, 65 and over", "older"))


def _age_shares(p):
    c, o = p["child_share"], p["older_share"]
    return {"child": c, "adult": 1 - np.asarray(c) - np.asarray(o), "older": o}


def _age_check(p):
    if np.any(np.asarray(p["child_share"]) + np.asarray(p["older_share"]) >= 0.95):
        raise ValueError("Children and older adults together must be under 95% of the population, "
                         "so that adults are at least 5%.")


def _age_activity(p):
    """Contacts per day of each group, scaled so that the population average is 1."""
    share = _age_shares(p)
    rel = {"child": p["child_contacts"], "adult": 1.0, "older": p["older_contacts"]}
    mean = sum(share[g] * rel[g] for g in rel)
    return {g: rel[g] / mean for g in rel}


def _age_force(x, p, g):
    """Infection pressure on one susceptible person of group g (preferred mixing, Jacquez 1988).

    A share ``within_group`` of each person's contacts is kept for their own group; the rest are
    spread over everyone in proportion to how many contacts each group makes.
    """
    share, act = _age_shares(p), _age_activity(p)
    eps = p["within_group"]
    groups = [s for _, s in AGE_GROUPS]
    size = {h: sum(x[f"{c}_{h}"] for c in "SEIR") for h in groups}
    weight = {h: share[h] * act[h] for h in groups}
    total = sum(weight.values())
    prev = {h: np.divide(x[f"I_{h}"], size[h], out=np.zeros_like(np.asarray(size[h], dtype=float)),
                         where=np.asarray(size[h]) > 0) for h in groups}
    mixed = sum(weight[h] * prev[h] for h in groups) / total
    sus = p["child_susceptibility"] if g == "child" else 1.0
    return p["beta"] * act[g] * sus * (eps * prev[g] + (1 - eps) * mixed)


def _age_reactions():
    out = []
    for _, g in AGE_GROUPS:
        out += [
            Reaction(f"infection_{g}", lambda x, p, g=g: x[f"S_{g}"] * _age_force(x, p, g),
                     {f"S_{g}": -1, f"E_{g}": 1}, infection=True),
            Reaction(f"onset_{g}", lambda x, p, g=g: x[f"E_{g}"] / p["latent_period"],
                     {f"E_{g}": -1, f"I_{g}": 1}, leaves=f"E_{g}"),
            Reaction(f"recovery_{g}", lambda x, p, g=g: x[f"I_{g}"] / p["infectious_period"],
                     {f"I_{g}": -1, f"R_{g}": 1}, leaves=f"I_{g}"),
        ]
    return tuple(out)


_SUFFIXES = tuple(s for _, s in AGE_GROUPS)

SEIR_AGE = CompartmentModel(
    "seir_age", "SEIR by age",
    "Children, adults and older adults with their own contact rates and partly separate mixing.",
    tuple(f"{c}_{g}" for c in "SEIR" for g in _SUFFIXES),
    tuple(f"{c}_{g}" for c in "EI" for g in _SUFFIXES),
    (_BETA, _INC, _INF,
     Parameter("child_share", 0.24, 0.01, 0.6, "Share of the population aged 0 to 19"),
     Parameter("older_share", 0.18, 0.01, 0.4, "Share of the population aged 65 and over"),
     Parameter("child_contacts", 1.4, 0.1, 5.0,
               "Contacts per day of children relative to adults"),
     Parameter("older_contacts", 0.6, 0.1, 5.0,
               "Contacts per day of older adults relative to adults"),
     Parameter("within_group", 0.4, 0.0, 1.0,
               "Share of each person's contacts kept for their own age group"),
     Parameter("child_susceptibility", 1.0, 0.0, 3.0,
               "How easily children are infected, relative to adults")),
    _age_reactions(), tuple(f"onset_{g}" for g in _SUFFIXES), {"I_adult": 1.0},
    susceptible=lambda p: {f"S_{g}": v for g, v in _age_shares(p).items()},
    groups={c: tuple(f"{c}_{g}" for g in _SUFFIXES) for c in "SEIR"},
    strata=AGE_GROUPS, check=_age_check,
    assumptions=(_EXP, _CLOSED, "Recovery gives permanent immunity.",
                 "Mixing is preferred mixing: part of each person's contacts stay within their "
                 "own age group, the rest are spread by how active each group is.",
                 "Contacts are reciprocal: two groups meet each other equally often.",
                 "The first infection is an adult.",
                 "The default shares are roughly those of the United States in 2025; the "
                 "contact and mixing values are assumptions, so set your own."),
)


def _bite(x, p):
    """Bites on people per day, each person bitten equally often."""
    return p["biting_rate"] / x["N"]


VECTOR_SEIR = CompartmentModel(
    "vector_seir", "SEIR with mosquitoes",
    "People and mosquitoes infect each other through bites, as with dengue, Zika or malaria.",
    ("S", "E", "I", "R", "Sv", "Ev", "Iv"), ("E", "I", "Ev", "Iv"),
    (Parameter("biting_rate", 0.5, 0.01, 3.0, "Bites on people per mosquito per day", "per day"),
     Parameter("bite_to_person", 0.4, 0.0, 1.0,
               "Chance that a bite from an infectious mosquito infects the person"),
     Parameter("bite_to_mosquito", 0.4, 0.0, 1.0,
               "Chance that biting an infectious person infects the mosquito"),
     Parameter("mosquitoes_per_person", 2.0, 0.01, 100.0, "Female mosquitoes per person"),
     Parameter("mosquito_lifespan", 10.0, 1.0, 60.0, "Mean adult mosquito lifespan", "days"),
     Parameter("extrinsic_incubation", 10.0, 1.0, 40.0,
               "Mean time from a mosquito's infection until its bites are infectious", "days"),
     _INC, _INF),
    (Reaction("infection", lambda x, p: p["bite_to_person"] * _bite(x, p) * x["Iv"] * x["S"],
              {"S": -1, "E": 1}, infection=True),
     Reaction("onset", _progress, {"E": -1, "I": 1}, leaves="E"),
     Reaction("recovery", _recover, {"I": -1, "R": 1}, leaves="I"),
     Reaction("mosquito_infection",
              lambda x, p: p["bite_to_mosquito"] * _bite(x, p) * x["Sv"] * x["I"],
              {"Sv": -1, "Ev": 1}, infection=True, vector=True),
     Reaction("mosquito_onset", lambda x, p: x["Ev"] / p["extrinsic_incubation"],
              {"Ev": -1, "Iv": 1}),
     Reaction("mosquito_birth", lambda x, p: (x["Sv"] + x["Ev"] + x["Iv"]) / p["mosquito_lifespan"],
              {"Sv": 1}, source=True),
     Reaction("mosquito_death_s", lambda x, p: x["Sv"] / p["mosquito_lifespan"], {"Sv": -1}),
     Reaction("mosquito_death_e", lambda x, p: x["Ev"] / p["mosquito_lifespan"], {"Ev": -1}),
     Reaction("mosquito_death_i", lambda x, p: x["Iv"] / p["mosquito_lifespan"], {"Iv": -1})),
    ("onset",), {"I": 1.0},
    susceptible=lambda p: {"S": 1.0, "Sv": p["mosquitoes_per_person"]},
    people=("S", "E", "I", "R"),
    assumptions=("Every person is bitten equally often, and mosquitoes bite at a fixed rate "
                 "(Ross-Macdonald mixing).", _EXP,
                 "The mosquito population is steady: births equal deaths.",
                 "No transmission from person to person.",
                 "Recovery gives permanent immunity.",
                 "The default mosquito values are illustrative assumptions, not measurements "
                 "for any one disease or place; set them for the vector you model.",
                 "R0 counts one step (person to mosquito, or mosquito to person) as a "
                 "generation, as the next-generation matrix does; the classic Ross-Macdonald "
                 "number is its square (Smith et al. 2012, PLoS Pathog 8:e1002588)."),
)


MODELS = {m.key: m for m in (SIR, SEIR, SEIR_GAMMA, SEIRD, SEIAR, SIRS, SIS, SIR_DEMOGRAPHY,
                                   SIR_TWO_GROUP, SEIR_AGE, VECTOR_SEIR)}


def get_model(key: str) -> CompartmentModel:
    try:
        return MODELS[key]
    except KeyError:
        raise ValueError(f"Unknown model '{key}'. Available: {', '.join(MODELS)}.") from None
