"""Richer models built from the simple ones.

Each function here takes a model from the catalogue and returns a new model with one more feature:
gamma-shaped stage lengths, age groups that mix by a measured contact matrix, regions linked by
travel, hospitals with a limited number of beds, contacts that fall when infection is common,
vaccination with protection that fades, immunity that fades, or seasons. They can be stacked, and
because the result is an ordinary ``CompartmentModel`` the solver, the random simulations, fitting
and the next-generation R0 all work on it unchanged.

The features are written once, in general form, rather than once per model, so every model in the
catalogue gets every feature and they cannot drift apart. Every number a feature adds is an ordinary
parameter with a default that is an assumption unless the docstring of the function says otherwise.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from functools import lru_cache

import numpy as np

from .core import CompartmentModel, Parameter, Reaction, is_dead
from .library import get_model

# ---------------------------------------------------------------------------------------- helpers


def _ratio(a, b):
    """a / b, and 0 where b is exactly 0 (an empty compartment). Negative b is allowed so that
    the finite differences used for R0 see a smooth function around zero."""
    if np.ndim(a) == 0 and np.ndim(b) == 0:
        b = float(b)
        return float(a) / b if b != 0 else 0.0
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = a / b
    return np.where(b != 0, out, 0.0)


def complete_view(model: CompartmentModel, d: dict, t, carry: Mapping | None = None) -> dict:
    """Add group totals, N and t to a dictionary of compartment values, as ``model.values`` does."""
    for g, cs in model.groups.items():
        if g not in d:
            d[g] = sum(d[c] for c in cs)
    d["N"] = sum(d[c] for c in model.compartments
                 if not is_dead(c) and (not model.people or c in model.people))
    d["t"] = t
    if carry:
        d.update(carry)
    return d


def _susceptible_side(r: Reaction) -> str:
    out = [c for c, v in r.change.items() if v < 0]
    if len(out) != 1:
        raise ValueError(f"Infection reaction '{r.name}' must take people from one compartment.")
    return out[0]


def _immune_map(model: CompartmentModel, p) -> dict[str, str]:
    """Where people who start immune go, for each susceptible compartment."""
    sus = list(model.susceptible(p))
    if model.immune_map is not None:
        return dict(model.immune_map)
    if "R" in model.compartments:
        return {c: "R" for c in sus}
    if "R" in model.groups:
        return dict(zip(sus, model.groups["R"]))
    return {}


def _rekey(model: CompartmentModel, suffix: str) -> str:
    return f"{model.key}+{suffix}"


def _add_parameters(model, *extra: Parameter) -> tuple[Parameter, ...]:
    have = {p.name for p in model.parameters}
    return model.parameters + tuple(p for p in extra if p.name not in have)


# --------------------------------------------------------------------------------- stage lengths


def staged(model: CompartmentModel, stages: Mapping[str, int]) -> CompartmentModel:
    """Split compartments into equal steps so the time spent there has a gamma (Erlang) shape.

    ``stages`` maps a compartment, or a group such as "I", to its number of steps. The mean time in
    the compartment is unchanged and its coefficient of variation becomes 1/sqrt(steps). Every way
    out of the compartment must be marked with ``Reaction.leaves``; reactions that remove people for
    other reasons (background deaths, say) take them from every step in proportion.
    """
    target: dict[str, int] = {}
    for c, k in stages.items():
        k = int(k)
        if k < 1:
            raise ValueError("Each stage needs at least one step.")
        if k == 1:
            continue
        members = (c,) if c in model.compartments else model.groups.get(c)
        if members is None:
            raise ValueError(f"{model.name} has no compartment or group '{c}'.")
        for m in members:
            target[m] = k
    if not target:
        return model
    sus = set(model.susceptible(model.defaults))
    for c in target:
        if c in sus:
            raise ValueError("Susceptible compartments cannot be split into steps.")
        if not any(r.leaves == c for r in model.reactions):
            raise ValueError(f"{model.name} does not mark how people leave '{c}', so it cannot be "
                             "given gamma-shaped stays.")

    def label(c, j):
        return f"{c}{j}" if len(c) == 1 else f"{c}.{j}"

    names = {c: tuple(label(c, j) for j in range(1, k + 1)) for c, k in target.items()}

    def expand(cs):
        return tuple(x for c in cs for x in names.get(c, (c,)))

    def entry(change, out_c=None, out_to=None):
        new = {}
        for c, v in change.items():
            if c in names:
                c = out_to if (c == out_c and v < 0) else names[c][0]
            new[c] = new.get(c, 0) + v
        return new

    reactions: list[Reaction] = []
    renamed: dict[str, list[str]] = {}
    for r in model.reactions:
        removes = [c for c, v in r.change.items() if v < 0 and c in names]
        if r.leaves in names:
            c, k = r.leaves, target[r.leaves]
            last = names[c][-1]
            reactions.append(replace(
                r, rate=lambda x, p, r=r, c=c, last=last, k=k: r.rate(x, p) * k * _ratio(x[last], x[c]),
                change=entry(r.change, c, last), leaves=last))
            renamed[r.name] = [r.name]
        elif removes:
            c = removes[0]
            renamed[r.name] = []
            for j, part in enumerate(names[c]):
                nm = f"{r.name}.{j + 1}"
                reactions.append(replace(
                    r, name=nm, rate=lambda x, p, r=r, c=c, part=part: r.rate(x, p) * _ratio(x[part], x[c]),
                    change=entry(r.change, c, part)))
                renamed[r.name].append(nm)
        else:
            reactions.append(replace(r, change=entry(r.change)))
            renamed[r.name] = [r.name]
    for c, k in target.items():
        exits = [r for r in model.reactions if r.leaves == c]
        for j, (a, b) in enumerate(zip(names[c][:-1], names[c][1:])):
            reactions.append(Reaction(
                f"{c}_step{j + 1}",
                lambda x, p, a=a, c=c, k=k, exits=exits: k * _ratio(x[a], x[c]) * sum(e.rate(x, p) for e in exits),
                {a: -1, b: 1}, leaves=a))

    def rename(rs):
        return tuple(n for r in rs for n in renamed.get(r, [r]))

    old_sus = model.susceptible
    base_map = _immune_map(model, model.defaults)
    immune = ({a: names.get(b, (b,))[0] for a, b in base_map.items()}
              if model.immune_map is not None or any(b in names for b in base_map.values())
              else None)
    groups = {c: names[c] for c in names}
    groups.update({g: expand(cs) for g, cs in model.groups.items()})
    detail = ", ".join(f"{c} {k}" for c, k in target.items())
    return replace(
        model, key=_rekey(model, "stages(" + ",".join(f"{c}{k}" for c, k in target.items()) + ")"),
        compartments=expand(model.compartments), infected=expand(model.infected),
        people=expand(model.people),
        reactions=tuple(reactions), case_reactions=rename(model.case_reactions),
        seed={names.get(c, (c,))[0]: v for c, v in model.seed.items()},
        susceptible=old_sus, groups=groups,
        counters={k: rename(v) for k, v in model.counters.items()},
        immune_map=immune,
        assumptions=tuple(a for a in model.assumptions if "exponentially distributed" not in a)
        + (f"Stays have a gamma shape with this many steps: {detail} (coefficient of variation "
           "1/sqrt(steps)); other stays are exponential.",),
    )


# ------------------------------------------------------------------------- groups and regions


class _Mixing:
    """How people of one group meet people of the others."""

    def __init__(self, kind: str, matrix: np.ndarray):
        if kind not in ("contacts", "travel"):
            raise ValueError("Mixing must be 'contacts' or 'travel'.")
        m = np.asarray(matrix, dtype=float)
        if m.ndim != 2 or m.shape[0] != m.shape[1] or np.any(m < 0) or not np.all(np.isfinite(m)):
            raise ValueError("The mixing matrix must be square, finite and non-negative.")
        if kind == "travel" and not np.allclose(m.sum(axis=1), 1, atol=1e-6):
            raise ValueError("Each row of a travel matrix gives where a region's people spend "
                             "their time, so it must add up to 1.")
        self.kind, self.m = kind, m


def stratified(model: CompartmentModel, strata: Sequence[tuple[str, str]], shares: Sequence[float],
               kind: str, matrix, susceptibility: Sequence[float] | None = None,
               response: Sequence[float] | None = None, seed_in: int | None = None,
               name: str = "groups") -> CompartmentModel:
    """Copy a model into several groups of people that mix with each other.

    ``kind="contacts"`` is for age groups: ``matrix[a, b]`` is the mean number of contacts a person
    in group a has with people in group b each day, reciprocal for the given shares. The
    transmission rate is rescaled by the matrix's largest eigenvalue, so with equal susceptibility
    the R0 of the model is unchanged and only who infects whom changes.

    ``kind="travel"`` is for places: ``matrix[a, b]`` is the share of their time the people of
    region a spend in region b (rows add to 1). Infection happens where people are, among whoever
    else is there (a commuting model in the style of Sattenspiel and Dietz, 1995).

    ``response`` sets, for each group, how strongly its infections follow control measures (1 in
    full, 0 not at all). Hospitals share beds across age groups but not across regions.
    """
    if model.people:
        raise ValueError(f"{model.name} cannot be split into age groups or regions yet.")
    k = len(strata)
    shares = np.asarray(shares, dtype=float)
    if k < 2 or shares.shape != (k,) or np.any(shares <= 0):
        raise ValueError("Give at least two groups, each with a share above zero.")
    shares = shares / shares.sum()
    mix = _Mixing(kind, matrix)
    if mix.m.shape != (k, k):
        raise ValueError(f"The mixing matrix must be {k} by {k}, one row and column per group.")
    sus = np.ones(k) if susceptibility is None else np.asarray(susceptibility, dtype=float)
    resp = np.ones(k) if response is None else np.asarray(response, dtype=float)
    if sus.shape != (k,) or np.any(sus < 0) or resp.shape != (k,) or np.any((resp < 0) | (resp > 1)):
        raise ValueError("Give one susceptibility (zero or above) and one response (0 to 1) per group.")
    suffix = [s for _, s in strata]
    if len(set(suffix)) != k:
        raise ValueError("Each group needs its own suffix.")
    token = object()
    shared = kind == "contacts"
    inner = model

    if kind == "contacts":
        c = mix.m
        # Largest eigenvalue of the next-generation structure; see the docstring.
        scale = float(np.max(np.abs(np.linalg.eigvals(c))))
        if scale <= 0:
            raise ValueError("The contact matrix has no contacts.")
        activity = c.sum(axis=1) / scale

    def cache(x):
        return x.setdefault("__cache", {})

    def carry_of(x):
        if not shared:
            return {}
        out = {key: v for key, v in x.items() if key.startswith("__") and key != "__cache"}
        for nm in ("H", "C"):
            if f"__{nm}" not in out and nm in x:
                out[f"__{nm}"] = x[nm]
        out.setdefault("__N", x["N"])
        return out

    def local(x, s):
        key = (token, "local", s)
        store = cache(x)
        if key not in store:
            d = {cc: x[f"{cc}_{suffix[s]}"] for cc in inner.compartments}
            store[key] = complete_view(inner, d, x["t"], carry_of(x))
        return store[key]

    def fractions(x, b):
        key = (token, "fractions", b)
        store = cache(x)
        if key not in store:
            v = local(x, b)
            inv = _ratio(1.0, v["N"])
            store[key] = {cc: v[cc] * inv for cc in inner.compartments}
        return store[key]

    def contact_pool(x, s):
        key = (token, "pool", s)
        store = cache(x)
        if key not in store:
            fr = [fractions(x, b) for b in range(k)]
            d = {cc: sum(c[s, b] * fr[b][cc] for b in range(k) if c[s, b])
                 for cc in inner.compartments}
            store[key] = complete_view(inner, d, x["t"], carry_of(x))
        return store[key]

    def present(x, b):
        key = (token, "present", b)
        store = cache(x)
        if key not in store:
            views = [local(x, r) for r in range(k)]
            d = {cc: sum(mix.m[r, b] * views[r][cc] for r in range(k) if mix.m[r, b])
                 for cc in inner.compartments}
            store[key] = complete_view(inner, d, x["t"])
        return store[key]

    def at(name, s):
        return f"{name}_{suffix[s]}"

    reactions: list[Reaction] = []
    for s in range(k):
        for r in inner.reactions:
            change = {at(cc, s): v for cc, v in r.change.items()}
            leaves = at(r.leaves, s) if r.leaves else ""
            if not r.infection:
                def rate(x, p, r=r, s=s):
                    return r.rate(local(x, s), p)
            elif kind == "contacts":
                sig = _susceptible_side(r)

                def rate(x, p, r=r, s=s, sig=sig):
                    pool = contact_pool(x, s)
                    force = _ratio(r.rate(pool, p), pool[sig])
                    return force * local(x, s)[sig] * activity[s] * sus[s]
            else:
                sig = _susceptible_side(r)

                def rate(x, p, r=r, s=s, sig=sig):
                    total = 0.0
                    for b in range(k):
                        if mix.m[s, b]:
                            here = present(x, b)
                            total = total + mix.m[s, b] * _ratio(r.rate(here, p), here[sig])
                    return total * local(x, s)[sig] * sus[s]
            reactions.append(replace(r, name=at(r.name, s), rate=rate, change=change, leaves=leaves,
                                     response=r.response * resp[s] if r.infection else r.response))

    def expand(cs):
        return tuple(at(cc, s) for cc in cs for s in range(k))

    groups: dict[str, tuple[str, ...]] = {}
    for s in range(k):
        for g, cs in inner.groups.items():
            groups[at(g, s)] = tuple(at(cc, s) for cc in cs)
    for cc in inner.compartments:
        groups[cc] = tuple(at(cc, s) for s in range(k))
    for g, cs in inner.groups.items():
        groups[g] = expand(cs)
    infections = [r.name for r in inner.reactions if r.infection]
    counters = {key: expand(v) for key, v in inner.counters.items()}
    for s in range(k):
        counters[f"infections_{suffix[s]}"] = tuple(at(n, s) for n in infections)
        for key, v in inner.counters.items():
            counters[f"{key}_{suffix[s]}"] = tuple(at(n, s) for n in v)

    def susceptible(p):
        base = inner.susceptible(p)
        return {at(cc, s): shares[s] * v for s in range(k) for cc, v in base.items()}

    def immune(p):
        base = _immune_map(inner, p)
        return {at(a, s): at(b, s) for s in range(k) for a, b in base.items()}

    if seed_in is None:
        seed = {at(cc, s): shares[s] * v for s in range(k) for cc, v in inner.seed.items()}
    else:
        seed = {at(cc, seed_in): v for cc, v in inner.seed.items()}
    return replace(
        model, key=_rekey(model, f"{name}{k}"),
        compartments=expand(inner.compartments), infected=expand(inner.infected),
        reactions=tuple(reactions), case_reactions=expand(inner.case_reactions), seed=seed,
        susceptible=susceptible, groups=groups, strata=tuple(strata), counters=counters,
        immune_map=immune(inner.defaults),
        assumptions=tuple(a for a in inner.assumptions if a != "Everyone mixes evenly with everyone else.")
        + (("People mix by the contact matrix given; within a group they mix evenly.",)
           if kind == "contacts" else
           ("People spend set shares of their time in each region and are infected where they "
            "are; within a region everyone present mixes evenly.",)),
    )


# ----------------------------------------------------------------------------------- features

_HOSPITAL = (
    Parameter("hospital_share", 0.05, 0.0, 1.0, "Share of symptomatic cases admitted to hospital"),
    Parameter("icu_share", 0.2, 0.0, 1.0, "Share of admissions that need intensive care"),
    Parameter("hospital_stay", 7.0, 0.5, 60.0, "Mean stay on a ward", "days"),
    Parameter("icu_stay", 10.0, 0.5, 90.0, "Mean stay in intensive care", "days"),
    Parameter("hospital_fatality", 0.1, 0.0, 1.0, "Share of ward patients who die, with a bed"),
    Parameter("icu_fatality", 0.3, 0.0, 1.0, "Share of intensive care patients who die, with a bed"),
    Parameter("hospital_fatality_no_bed", 0.2, 0.0, 1.0,
              "Share of ward patients who die when no bed is free"),
    Parameter("icu_fatality_no_bed", 0.9, 0.0, 1.0,
              "Share of intensive care patients who die when no bed is free"),
    Parameter("hospital_beds", 250.0, 0.0, 5000.0, "Ward beds free for this disease",
              "per 100,000 people"),
    Parameter("icu_beds", 25.0, 0.0, 500.0, "Intensive care beds free for this disease",
              "per 100,000 people"),
)


def _served(x, p, ward: bool):
    """Share of patients who have a bed: all of them while beds last, then beds over patients."""
    name = "H" if ward else "C"
    beds = p["hospital_beds" if ward else "icu_beds"] * 1e-5 * x.get("__N", x["N"])
    occupied = x.get(f"__{name}", x[name])
    return np.where(np.asarray(occupied) > 0, np.minimum(1.0, _ratio(beds, occupied)), 1.0)


def with_hospitals(model: CompartmentModel) -> CompartmentModel:
    """Add hospital wards (H) and intensive care (C) with a limited number of beds.

    A share of the people who would recover from the symptomatic compartment I are admitted at the
    end of their infectious period instead. Patients do not transmit. While patients outnumber
    beds, the ones without a bed die at a higher rate. All the hospital values are assumptions to
    set for the disease and place being modelled; the catalogue has none.
    """
    if "I" not in model.compartments:
        raise ValueError(f"{model.name} has no symptomatic compartment I to admit patients from.")
    exits = [r for r in model.reactions if r.leaves == "I" and r.change.get("R", 0) > 0]
    if not exits:
        raise ValueError(f"{model.name} has no recovery from I to divert into hospital.")
    reactions: list[Reaction] = []
    admit_ward, admit_icu = [], []
    for r in model.reactions:
        if any(r is e for e in exits):
            reactions.append(replace(
                r, rate=lambda x, p, r=r: (1 - p["hospital_share"]) * r.rate(x, p)))
            w, u = f"{r.name}_to_ward", f"{r.name}_to_icu"
            reactions.append(Reaction(
                w, lambda x, p, r=r: p["hospital_share"] * (1 - p["icu_share"]) * r.rate(x, p),
                {"I": -1, "H": 1}, leaves="I"))
            reactions.append(Reaction(
                u, lambda x, p, r=r: p["hospital_share"] * p["icu_share"] * r.rate(x, p),
                {"I": -1, "C": 1}, leaves="I"))
            admit_ward.append(w)
            admit_icu.append(u)
        else:
            reactions.append(r)

    def fatality(x, p, ward):
        f = p["hospital_fatality" if ward else "icu_fatality"]
        g = p["hospital_fatality_no_bed" if ward else "icu_fatality_no_bed"]
        s = _served(x, p, ward)
        return s * f + (1 - s) * g

    reactions += [
        Reaction("ward_discharge", lambda x, p: (1 - fatality(x, p, True)) * x["H"] / p["hospital_stay"],
                 {"H": -1, "R": 1}, leaves="H"),
        Reaction("ward_death", lambda x, p: fatality(x, p, True) * x["H"] / p["hospital_stay"],
                 {"H": -1, "D": 1}, leaves="H"),
        Reaction("icu_discharge", lambda x, p: (1 - fatality(x, p, False)) * x["C"] / p["icu_stay"],
                 {"C": -1, "R": 1}, leaves="C"),
        Reaction("icu_death", lambda x, p: fatality(x, p, False) * x["C"] / p["icu_stay"],
                 {"C": -1, "D": 1}, leaves="C"),
    ]
    comps = list(model.compartments)
    at = comps.index("R")
    for c in ("H", "C"):
        comps.insert(at, c)
        at += 1
    if "D" not in comps:
        comps.append("D")
    return replace(
        model, key=_rekey(model, "hospitals"), compartments=tuple(comps),
        people=model.people + ("H", "C", "D") if model.people else (),
        parameters=_add_parameters(model, *_HOSPITAL), reactions=tuple(reactions),
        counters={**model.counters, "admissions": tuple(admit_ward + admit_icu),
                  "icu_admissions": tuple(admit_icu),
                  "hospital_deaths": ("ward_death", "icu_death")},
        assumptions=model.assumptions + (
            "Admission comes at the end of the infectious period; patients do not transmit.",
            "Hospital shares, stays, fatality and beds are assumptions to set; the catalogue has none.",
            "Patients without a free bed die at the 'no bed' rate until a bed frees up."),
    )


_VACCINE = (
    Parameter("vaccination_rate", 0.01, 0.0, 1.0,
              "Share of the still-susceptible people vaccinated each day while the campaign runs"),
    Parameter("vaccination_start", 30.0, 0.0, 3650.0, "Day the campaign starts", "day"),
    Parameter("vaccination_length", 120.0, 1.0, 3650.0, "How long the campaign runs", "days"),
    Parameter("vaccine_efficacy", 0.8, 0.0, 1.0,
              "How much a dose cuts the chance of infection while it protects"),
    Parameter("vaccine_protection", 365.0, 1.0, 36500.0, "Mean time a dose keeps protecting",
              "days"),
)


def _campaign(x, p):
    t = x["t"]
    if t is None:
        return 0.0
    start = p["vaccination_start"]
    return np.where((t >= start) & (t < start + p["vaccination_length"]), 1.0, 0.0)


def with_vaccination(model: CompartmentModel) -> CompartmentModel:
    """Add a vaccination campaign with protection that fades.

    Susceptible people move to V at ``vaccination_rate`` per day during the campaign. Vaccinated
    people can still be infected, at ``1 - vaccine_efficacy`` of the usual rate (a "leaky"
    vaccine), and return to S after a mean of ``vaccine_protection`` days. Doses go to susceptible
    people only, as if those already immune were known and skipped.
    """
    if "S" not in model.compartments:
        raise ValueError(f"{model.name} has no single susceptible compartment S to vaccinate.")
    reactions = list(model.reactions)
    for r in model.reactions:
        if r.infection and _susceptible_side(r) == "S":
            change = {("V" if c == "S" else c): v for c, v in r.change.items()}
            reactions.append(replace(
                r, name=f"{r.name}_vaccinated",
                rate=lambda x, p, r=r: (1 - p["vaccine_efficacy"]) * r.rate({**x, "S": x["V"]}, p),
                change=change))
    reactions += [
        Reaction("vaccination", lambda x, p: p["vaccination_rate"] * _campaign(x, p) * x["S"],
                 {"S": -1, "V": 1}),
        Reaction("vaccine_waning", lambda x, p: x["V"] / p["vaccine_protection"],
                 {"V": -1, "S": 1}, leaves="V"),
    ]
    comps = list(model.compartments)
    comps.insert(comps.index("S") + 1, "V")
    old = model.switches
    return replace(
        model, key=_rekey(model, "vaccination"), compartments=tuple(comps),
        people=model.people + ("V",) if model.people else (),
        parameters=_add_parameters(model, *_VACCINE), reactions=tuple(reactions),
        case_reactions=model.case_reactions,
        counters={**model.counters, "vaccinations": ("vaccination",)},
        switches=lambda p: [*(old(p) if old else ()), p["vaccination_start"],
                            p["vaccination_start"] + p["vaccination_length"]],
        assumptions=model.assumptions + (
            "The vaccine is leaky: it cuts each vaccinated person's chance of infection by its "
            "efficacy, rather than fully protecting some of them.",
            "Doses go only to susceptible people.",
            "Protection fades after an exponentially distributed time."),
    )


_WANE = Parameter("immunity_duration", 365.0, 10.0, 36500.0,
                  "Mean time until immunity after infection is lost", "days")


def with_waning(model: CompartmentModel) -> CompartmentModel:
    """Let immunity after infection fade: recovered people return to S."""
    if "R" not in model.compartments or "S" not in model.compartments:
        raise ValueError(f"{model.name} needs S and R compartments for immunity to fade.")
    if any(r.leaves == "R" for r in model.reactions):
        return model
    return replace(
        model, key=_rekey(model, "waning"), parameters=_add_parameters(model, _WANE),
        reactions=model.reactions + (
            Reaction("immunity_waning", lambda x, p: x["R"] / p["immunity_duration"],
                     {"R": -1, "S": 1}, leaves="R"),),
        assumptions=tuple(a for a in model.assumptions if "permanent immunity" not in a)
        + ("Immunity after infection fades after an exponentially distributed time.",),
    )


_SEASON = (
    Parameter("seasonal_amplitude", 0.2, 0.0, 0.95,
              "How far transmission rises above and falls below its yearly average"),
    Parameter("seasonal_peak_day", 0.0, 0.0, 365.0, "Day of the run when transmission peaks",
              "day"),
)


def _season(x, p):
    t = x["t"]
    if t is None:
        return 1.0
    return 1.0 + p["seasonal_amplitude"] * np.cos(2 * np.pi * (t - p["seasonal_peak_day"]) / 365.25)


def with_seasonality(model: CompartmentModel) -> CompartmentModel:
    """Make transmission rise and fall once a year, as a cosine around its average.

    This is the usual sinusoidal forcing of seasonal models (for example Dushoff et al. 2004,
    PNAS 101:16915). R0 is reported at the yearly average.
    """
    return replace(
        model, key=_rekey(model, "seasons"), parameters=_add_parameters(model, *_SEASON),
        reactions=tuple(
            replace(r, rate=lambda x, p, r=r: r.rate(x, p) * _season(x, p)) if r.infection else r
            for r in model.reactions),
        assumptions=model.assumptions + (
            "Transmission follows a yearly cosine; R0 is given at its yearly average.",),
    )


_BEHAVIOUR = (
    Parameter("behaviour_threshold", 0.01, 1e-5, 0.5,
              "Share of people infectious at which contacts fall by half"),
    Parameter("behaviour_steepness", 2.0, 0.5, 10.0,
              "How sharply contacts fall around that level (1 gradual, higher steeper)"),
)


def _caution(x, p, infectious):
    if x["t"] is None:
        return 1.0  # R0 is for people behaving as usual
    level = x["I"] if "I" in x else sum(x[c] for c in infectious)
    share = np.maximum(_ratio(level, x["N"]), 0.0)
    return 1.0 / (1.0 + (share / p["behaviour_threshold"]) ** p["behaviour_steepness"])


def with_behaviour(model: CompartmentModel) -> CompartmentModel:
    """Let people cut their contacts when infection is common, and resume when it falls.

    Transmission is multiplied by 1 / (1 + (prevalence / threshold) ^ steepness), where prevalence
    is the share of people currently ill (in I where the model has it). This is the awareness
    feedback of Weitz et al. (2020, PNAS 117:32764), driven here by current illness rather than
    recent deaths. It turns a single sharp peak into a flatter peak or a plateau.
    """
    infectious = tuple(c for c in model.infected)
    return replace(
        model, key=_rekey(model, "behaviour"), parameters=_add_parameters(model, *_BEHAVIOUR),
        reactions=tuple(
            replace(r, rate=lambda x, p, r=r: r.rate(x, p) * _caution(x, p, infectious))
            if r.infection else r for r in model.reactions),
        assumptions=model.assumptions + (
            "Contacts fall as illness becomes common and recover as it falls, without delay.",),
    )


# ----------------------------------------------------------------------------- building models


def gravity_travel(shares: Sequence[float], travel_share: float,
                   positions: Sequence[tuple[float, float]] | None = None,
                   exponent: float = 2.0) -> np.ndarray:
    """A travel matrix from population sizes and, if given, positions.

    Each region keeps ``1 - travel_share`` of its people's time at home and spreads the rest over
    the other regions in proportion to their population, divided by distance to the power
    ``exponent`` when positions (latitude, longitude) are given. This is a gravity model, the usual
    first description of travel between places (Viboud et al. 2006, Science 312:447).
    """
    n = np.asarray(shares, dtype=float)
    k = len(n)
    if not 0 <= travel_share <= 1:
        raise ValueError("Travel share must be between 0 and 1.")
    w = np.tile(n, (k, 1))
    if positions is not None:
        pos = np.radians(np.asarray(positions, dtype=float))
        if pos.shape != (k, 2):
            raise ValueError("Give one (latitude, longitude) per region.")
        lat, lon = pos[:, 0], pos[:, 1]
        cos = (np.sin(lat[:, None]) * np.sin(lat[None, :])
               + np.cos(lat[:, None]) * np.cos(lat[None, :]) * np.cos(lon[:, None] - lon[None, :]))
        km = 6371.0 * np.arccos(np.clip(cos, -1, 1))
        np.fill_diagonal(km, 1.0)
        w = w / np.maximum(km, 1.0) ** exponent
    np.fill_diagonal(w, 0.0)
    w = w / np.maximum(w.sum(axis=1, keepdims=True), 1e-300)
    return (1 - travel_share) * np.eye(k) + travel_share * w


AGE_LABELS = ("0 to 9", "10 to 19", "20 to 29", "30 to 39", "40 to 49", "50 to 59", "60 to 69",
              "70 and over")


@lru_cache(maxsize=64)
def build_model(base: str, latent_stages: int = 1, infectious_stages: int = 1,
                waning: bool = False, hospitals: bool = False, vaccination: bool = False,
                behaviour: bool = False, seasonality: bool = False,
                ages: tuple | None = None, regions: tuple | None = None) -> CompartmentModel:
    """A catalogue model with any of the features above, in a fixed order.

    ``ages`` is (country code, year, survey) to split by eight ten-year age bands, with that
    country's population (UN WPP 2024) and the POLYMOD contacts of ``survey`` ("All" or one of the
    eight countries), plus optionally a tuple of eight susceptibilities. ``regions`` is (names,
    shares, travel matrix as nested tuples, responses or None, seed region index).
    """
    m = get_model(base)
    if waning:
        m = with_waning(m)
    if hospitals:
        m = with_hospitals(m)
    if vaccination:
        m = with_vaccination(m)
    stages: dict[str, int] = {}
    persons = [c for c in m.infected if not m.people or c in m.people]
    latent = [c for c in persons if c.startswith("E")]
    infectious = [c for c in persons if not c.startswith("E")]
    for members, k, what in ((latent, latent_stages, "latent"),
                             (infectious, infectious_stages, "infectious")):
        if k > 1:
            if not members:
                raise ValueError(f"{m.name} has no {what} stage to split.")
            stages.update({c: k for c in members})
    if stages:
        m = staged(m, stages)
    if behaviour:
        m = with_behaviour(m)
    if seasonality:
        m = with_seasonality(m)
    if ages is not None:
        from ..data.contacts import age_contacts

        code, year, survey, *rest = ages
        shares, matrix = age_contacts(code, int(year), survey)
        sus = rest[0] if rest and rest[0] is not None else None
        m = stratified(m, [(lab, f"a{i}") for i, lab in enumerate(AGE_LABELS)], shares,
                       "contacts", matrix, susceptibility=sus, name="ages")
        m = replace(m, assumptions=m.assumptions + (
            f"Age groups use {code}'s population in {year} (UN WPP 2024) and the POLYMOD diary "
            f"contacts ({survey}, Mossong et al. 2008), made reciprocal for that population.",))
    if regions is not None:
        names, shares, matrix, response, seed_in = regions
        m = stratified(m, [(nm, f"r{i}") for i, nm in enumerate(names)], shares, "travel",
                       np.array(matrix, dtype=float), response=response, seed_in=seed_in,
                       name="regions")
    return m
