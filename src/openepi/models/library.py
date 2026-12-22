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
     Reaction("recovery", _recover, {"I": -1, "R": 1})),
    ("infection",), {"I": 1.0},
    assumptions=(_MIXING, _EXP, _CLOSED, "Recovery gives permanent immunity.",
                 "People are infectious as soon as they are infected."),
)

SIS = CompartmentModel(
    "sis", "SIS", "Recovery gives no immunity, so infection can settle at a steady level.",
    ("S", "I"), ("I",), (_BETA, _INF),
    (Reaction("infection", _infect, {"S": -1, "I": 1}, infection=True),
     Reaction("recovery", _recover, {"I": -1, "S": 1})),
    ("infection",), {"I": 1.0},
    assumptions=(_MIXING, _EXP, _CLOSED, "Recovery gives no immunity."),
)

SIRS = CompartmentModel(
    "sirs", "SIRS", "SIR with immunity that wears off, which allows repeated waves.",
    ("S", "I", "R"), ("I",), (_BETA, _INF, _WANE),
    (Reaction("infection", _infect, {"S": -1, "I": 1}, infection=True),
     Reaction("recovery", _recover, {"I": -1, "R": 1}),
     Reaction("waning", lambda x, p: x["R"] / p["immunity_duration"], {"R": -1, "S": 1})),
    ("infection",), {"I": 1.0},
    assumptions=(_MIXING, _EXP, _CLOSED, "Immunity is complete until it is lost."),
)

SEIR = CompartmentModel(
    "seir", "SEIR", "Adds an exposed stage: infected, but not yet infectious.",
    ("S", "E", "I", "R"), ("E", "I"), (_BETA, _INC, _INF),
    (Reaction("infection", _infect, {"S": -1, "E": 1}, infection=True),
     Reaction("onset", _progress, {"E": -1, "I": 1}),
     Reaction("recovery", _recover, {"I": -1, "R": 1})),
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
     Reaction("onset", _progress, {"E": -1, "I": 1}),
     Reaction("recovery", lambda x, p: (1 - p["fatality"]) * _recover(x, p), {"I": -1, "R": 1}),
     Reaction("death", lambda x, p: p["fatality"] * _recover(x, p), {"I": -1, "D": 1})),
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
     Reaction("onset", lambda x, p: (1 - p["asymptomatic"]) * _progress(x, p), {"E": -1, "I": 1}),
     Reaction("silent", lambda x, p: p["asymptomatic"] * _progress(x, p), {"E": -1, "A": 1}),
     Reaction("recovery", _recover, {"I": -1, "R": 1}),
     Reaction("silent_recovery", lambda x, p: x["A"] / p["infectious_period"], {"A": -1, "R": 1})),
    ("onset",), {"I": 1.0},
    assumptions=(_MIXING, _EXP, _CLOSED, "Only symptomatic infections are reported as cases."),
)

SIR_DEMOGRAPHY = CompartmentModel(
    "sir_demography", "SIR with births and deaths",
    "Births refill the susceptible pool, so the infection can become endemic.",
    ("S", "I", "R"), ("I",),
    (_BETA, _INF, Parameter("lifespan", 70.0, 1.0, 100.0, "Mean lifespan", "years")),
    (Reaction("infection", _infect, {"S": -1, "I": 1}, infection=True),
     Reaction("recovery", _recover, {"I": -1, "R": 1}),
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
     Reaction("recovery_high", lambda x, p: x["Ih"] / p["infectious_period"], {"Ih": -1, "R": 1}),
     Reaction("recovery_low", lambda x, p: x["Il"] / p["infectious_period"], {"Il": -1, "R": 1})),
    ("infection_high", "infection_low"), {"Il": 1.0},
    susceptible=lambda p: {"Sh": p["high_fraction"], "Sl": 1 - np.asarray(p["high_fraction"])},
    assumptions=("Contacts are proportionate to activity.", _EXP, _CLOSED,
                 "Average contact rate matches the plain SIR model with the same beta."),
)

MODELS = {m.key: m for m in (SIR, SEIR, SEIRD, SEIAR, SIRS, SIS, SIR_DEMOGRAPHY, SIR_TWO_GROUP)}


def get_model(key: str) -> CompartmentModel:
    try:
        return MODELS[key]
    except KeyError:
        raise ValueError(f"Unknown model '{key}'. Available: {', '.join(MODELS)}.") from None
