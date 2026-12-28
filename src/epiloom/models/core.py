"""Compartmental models described as reactions.

A model is a list of compartments and a list of reactions. Each reaction has a rate (events per
day) and a change it makes to the compartments. That one description drives the deterministic ODE
solution, the exact and approximate stochastic simulations and the next-generation-matrix R0, so
the versions of a model cannot drift apart.

Every rate function broadcasts: states may have shape ``(compartments,)`` or
``(compartments, batch)``, and parameters may be scalars or arrays of length ``batch``. The fitting
code relies on this to integrate thousands of parameter sets at once.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from .solvers import integrate

Rate = Callable[[Mapping[str, np.ndarray], Mapping[str, float]], np.ndarray]


@dataclass(frozen=True)
class Parameter:
    name: str
    default: float
    low: float
    high: float
    description: str
    unit: str = ""


@dataclass(frozen=True)
class Reaction:
    name: str
    rate: Rate
    change: Mapping[str, int]
    #: True when the reaction creates a new infection (used for incidence and for R0).
    infection: bool = False
    #: True when the event is a birth/import, so no compartment is depleted by it.
    source: bool = False
    #: The compartment this reaction ends a stay in, when its rate is (share) x compartment /
    #: (mean time there). Splitting that compartment into gamma-shaped steps needs to know this.
    leaves: str = ""
    #: How strongly an infection reaction follows control measures: 1 fully, 0 not at all. Lets
    #: places respond differently to the same measure.
    response: float = 1.0
    #: True when the infection is of a vector (a mosquito), not a person. It still counts for R0
    #: but not in the count of infections.
    vector: bool = False


@dataclass(frozen=True)
class Intervention:
    """Multiplies transmission by ``1 - reduction`` while ``start <= t < end``."""

    start: float
    end: float
    reduction: float

    def __post_init__(self):
        # An array is allowed so that fitting can try many values at once.
        if np.any(np.asarray(self.reduction) < 0) or np.any(np.asarray(self.reduction) > 1):
            raise ValueError("Intervention reduction must be between 0 and 1.")
        if self.end <= self.start:
            raise ValueError("Intervention must end after it starts.")


@dataclass(frozen=True)
class CompartmentModel:
    key: str
    name: str
    description: str
    compartments: tuple[str, ...]
    infected: tuple[str, ...]
    parameters: tuple[Parameter, ...]
    reactions: tuple[Reaction, ...]
    #: Reactions whose events surveillance would count as a new case.
    case_reactions: tuple[str, ...]
    #: Where initial infections are placed, compartment -> share.
    seed: Mapping[str, float]
    #: How susceptible people are split at the start, given the parameters.
    susceptible: Callable[[Mapping[str, float]], Mapping[str, float]] = field(
        default=lambda p: {"S": 1.0}
    )
    assumptions: tuple[str, ...] = ()
    #: Compartments shown and read together under one name, such as the stages E1, E2 and E3 as
    #: "E". A model with stages or groups still reports S, E, I and R, so fitting to prevalence,
    #: charts and the interface keep working.
    groups: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    #: Population groups (for example age groups), each a label and its own compartments' suffix.
    strata: tuple[tuple[str, str], ...] = ()
    #: Extra check on a complete set of parameters; raises ValueError when they do not fit together.
    check: Callable[[Mapping[str, float]], None] | None = None
    #: Named running totals of reactions (for example hospital admissions), reported by
    #: ``simulate`` alongside infections and cases.
    counters: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    #: Days on which rates jump (a campaign starting, say), given the parameters. The solver
    #: restarts there to stay accurate.
    switches: Callable[[Mapping[str, float]], Sequence[float]] | None = None
    #: Where people who start immune go: susceptible compartment -> recovered compartment.
    immune_map: Mapping[str, str] | None = None
    #: The compartments that hold people, when some do not (mosquitoes, say). Empty means all.
    #: ``N`` counts only these.
    people: tuple[str, ...] = ()

    @property
    def shown(self) -> tuple[str, ...]:
        """Compartment names as reported: each group once, in the place of its first member."""
        member = {c: g for g, cs in self.groups.items() for c in cs}
        out: list[str] = []
        for c in self.compartments:
            name = member.get(c, c)
            if name not in out:
                out.append(name)
        return tuple(out)

    def has(self, name: str) -> bool:
        return name in self.compartments or name in self.groups

    @property
    def defaults(self) -> dict[str, float]:
        return {p.name: p.default for p in self.parameters}

    def parameter(self, name: str) -> Parameter:
        for p in self.parameters:
            if p.name == name:
                return p
        raise KeyError(f"{self.key} has no parameter '{name}'.")

    def complete(self, params: Mapping[str, float] | None) -> dict[str, float]:
        """Fill in defaults and reject unknown, negative or non-finite values."""
        out = self.defaults
        for name, value in (params or {}).items():
            if name not in out:
                raise ValueError(f"{self.key} has no parameter '{name}'. It has: {', '.join(out)}.")
            if not np.all(np.isfinite(value)) or np.any(np.asarray(value) < 0):
                raise ValueError(f"Parameter '{name}' must be a finite number, zero or above.")
            if self.parameter(name).unit in ("days", "years") and np.any(np.asarray(value) == 0):
                raise ValueError(f"Parameter '{name}' is a length of time and must be above zero.")
            if self.parameter(name).high == 1 and np.any(np.asarray(value) > 1):
                raise ValueError(f"Parameter '{name}' is a share and cannot be above 1.")
            out[name] = value
        if self.check is not None:
            self.check(out)
        return out

    @property
    def stoichiometry(self) -> np.ndarray:
        m = np.zeros((len(self.compartments), len(self.reactions)))
        for j, r in enumerate(self.reactions):
            for c, d in r.change.items():
                m[self.compartments.index(c), j] = d
        return m

    def initial_state(self, population, infected0, params=None, immune_fraction=0.0) -> np.ndarray:
        p = self.complete(params)
        n, i0, imm = np.broadcast_arrays(
            *(np.asarray(v, dtype=float) for v in (population, infected0, immune_fraction))
        )
        if np.any(n <= 0) or np.any(i0 < 0) or np.any(i0 > n):
            raise ValueError("Need population > 0 and 0 <= initial infections <= population.")
        if np.any(imm < 0) or np.any(imm > 1):
            raise ValueError("Immune fraction must be between 0 and 1.")
        state = np.zeros((len(self.compartments),) + n.shape)
        rest = n - i0
        immune = rest * imm
        if np.any(imm > 0) and not self.has("R"):
            raise ValueError(f"{self.key} has no recovered compartment, so nobody can start immune.")
        susceptible = self.susceptible(p)
        if self.immune_map is not None:
            for c, share in susceptible.items():
                if c in self.immune_map:
                    state[self.compartments.index(self.immune_map[c])] += immune * share
        elif "R" in self.compartments:
            state[self.compartments.index("R")] += immune
        elif "R" in self.groups:
            # Immunity is spread over the groups in the same shares as susceptibility, so the
            # recovered compartments are listed in the same order as the susceptible ones.
            for c, share in zip(self.groups["R"], susceptible.values()):
                state[self.compartments.index(c)] += immune * share
        for c, share in susceptible.items():
            state[self.compartments.index(c)] += (rest - immune) * share
        for c, share in self.seed.items():
            state[self.compartments.index(c)] += i0 * share
        return state

    def values(self, state, t=None) -> dict:
        """The state as a dictionary that rate functions read: every compartment, every group's
        total, ``N`` (everyone alive) and ``t`` (the day, or None for "no particular day", which
        R0 uses so that seasons and campaigns do not change it)."""
        x = dict(zip(self.compartments, state))
        for g, cs in self.groups.items():
            if g not in x:
                x[g] = sum(x[c] for c in cs)
        # Deceased people no longer mix, so they are left out of the contact denominator.
        x["N"] = sum(v for c, v in zip(self.compartments, state)
                     if not is_dead(c) and (not self.people or c in self.people))
        x["t"] = t
        return x

    def rates(self, state: np.ndarray, params: Mapping[str, float], modifier=1.0,
              t=None) -> np.ndarray:
        x = self.values(state, t)
        return np.array([
            r.rate(x, params) * (_respond(modifier, r.response) if r.infection else 1.0)
            for r in self.reactions
        ])


def is_dead(compartment: str) -> bool:
    """Deaths are kept in D, or in D with a group suffix such as D_a0."""
    return compartment == "D" or compartment.startswith("D_")


def _respond(modifier, response):
    if response == 1.0:
        return modifier
    return 1.0 - response * (1.0 - modifier)


@dataclass
class Trajectory:
    model: str
    t: np.ndarray
    #: (time, compartments) or (time, compartments, batch)
    states: np.ndarray
    compartments: tuple[str, ...]
    #: Cumulative counts at each output time.
    cumulative_infections: np.ndarray
    cumulative_cases: np.ndarray
    groups: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    #: Running totals named by the model's counters, (time,) or (time, batch) each.
    counts: Mapping[str, np.ndarray] = field(default_factory=dict)

    def __getitem__(self, compartment: str) -> np.ndarray:
        """One compartment, or the sum of a group of them (such as all infectious stages)."""
        if compartment in self.groups:
            idx = [self.compartments.index(c) for c in self.groups[compartment]]
            return self.states[:, idx].sum(axis=1)
        return self.states[:, self.compartments.index(compartment)]

    @property
    def incidence(self) -> np.ndarray:
        """New cases in each interval; element k covers t[k] to t[k+1]."""
        return np.diff(self.cumulative_cases, axis=0)


def transmission_modifier(interventions: Sequence[Intervention], t: float) -> float:
    m = 1.0
    for i in interventions:
        if i.start <= t < i.end:
            m *= 1.0 - i.reduction
    return m


def simulate(
    model: CompartmentModel,
    params: Mapping[str, float] | None,
    state0: np.ndarray,
    times: Sequence[float],
    interventions: Sequence[Intervention] = (),
    method: str = "dopri5",
    dt: float = 0.25,
    rtol: float = 1e-7,
    atol: float = 1e-7,
) -> Trajectory:
    """Solve the deterministic model and report the state at each of ``times``."""
    p = model.complete(params)
    times = np.asarray(times, dtype=float)
    if times.ndim != 1 or len(times) < 2 or np.any(np.diff(times) <= 0):
        raise ValueError("Times must be strictly increasing, with at least two values.")
    s = model.stoichiometry
    inf = np.array([r.infection and not r.vector for r in model.reactions], dtype=float)
    case = np.array([r.name in model.case_reactions for r in model.reactions], dtype=float)
    names = [r.name for r in model.reactions]
    counters = [np.array([n in members for n in names], dtype=float)
                for members in model.counters.values()]
    # Extra equations count infections, cases and the model's own counters, so incidence is
    # integrated, not differenced from a compartment that also loses people.
    full = np.vstack([s, inf, case, *counters])
    y0 = np.concatenate([state0, np.zeros((full.shape[0] - len(state0),) + state0.shape[1:])])
    n = len(model.compartments)

    # Integrating piecewise between switches keeps the solver accurate across the jumps.
    own = model.switches(p) if model.switches is not None else ()
    breaks = sorted({float(b) for i in interventions for b in (i.start, i.end)} | set(map(float, own)))
    breaks = [b for b in breaks if times[0] < b < times[-1]]
    edges = [times[0], *breaks, times[-1]]
    out = np.empty((len(times),) + y0.shape)
    out[0] = y0
    y = y0
    for a, b in zip(edges[:-1], edges[1:]):
        mod = transmission_modifier(interventions, a)

        def rhs(t, y, mod=mod):
            return full @ model.rates(y[:n], p, mod, t)

        idx = np.where((times > a) & (times <= b))[0]
        grid = np.unique(np.concatenate([[a], times[idx], [b]]))
        seg = integrate(rhs, y, grid, method=method, dt=dt, rtol=rtol, atol=atol)
        out[idx] = seg[np.searchsorted(grid, times[idx])]
        y = seg[-1]
    counts = {k: out[:, n + 2 + j] for j, k in enumerate(model.counters)}
    return Trajectory(model.key, times, out[:, :n], model.compartments, out[:, n], out[:, n + 1],
                      model.groups, counts)
