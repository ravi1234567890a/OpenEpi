"""Stochastic versions of the same models.

``gillespie`` is exact but slow for big outbreaks. ``chain_binomial`` takes fixed steps and draws
the people leaving each compartment from a binomial, so counts can never go negative.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

from .core import CompartmentModel, Intervention, Trajectory, transmission_modifier


def _setup(model, params, state0, times):
    x = np.rint(np.asarray(state0, dtype=float))
    # Rounding must not create or lose people.
    x[0] += np.rint(np.sum(state0)) - np.sum(x)
    times = np.asarray(times, dtype=float)
    inf = np.array([r.infection and not r.vector for r in model.reactions])
    case = np.array([r.name in model.case_reactions for r in model.reactions])
    return model.complete(params), x, times, inf, case


def gillespie(model: CompartmentModel, params: Mapping[str, float], state0, times,
              interventions: Sequence[Intervention] = (), seed=None,
              max_events: int = 2_000_000) -> Trajectory:
    """Exact simulation, one event at a time (Gillespie's direct method)."""
    p, x, times, inf, case = _setup(model, params, state0, times)
    rng = np.random.default_rng(seed)
    change = model.stoichiometry.T
    states = np.empty((len(times), len(x)))
    ci, cc = np.empty(len(times)), np.empty(len(times))
    switches = sorted({b for i in interventions for b in (i.start, i.end)}
                      | set(map(float, model.switches(p) if model.switches else ())))
    t, k, n_inf, n_case, events = times[0], 0, 0, 0, 0
    while k < len(times):
        rates = model.rates(x, p, transmission_modifier(interventions, t), t)
        total = rates.sum()
        next_t = t + rng.exponential(1 / total) if total > 0 else np.inf
        # Rates jump when an intervention switches, so restart the clock there. This is exact
        # because exponential waiting times have no memory.
        switch = next((b for b in switches if t < b < next_t), None)
        if switch is not None:
            next_t = switch
        while k < len(times) and times[k] < next_t:
            states[k], ci[k], cc[k] = x, n_inf, n_case
            k += 1
        if k >= len(times):
            break
        t = next_t
        if switch is None:
            j = min(int(np.searchsorted(np.cumsum(rates), rng.random() * total)), len(rates) - 1)
            x = x + change[j]
            n_inf += inf[j]
            n_case += case[j]
            events += 1
            if events > max_events:
                raise RuntimeError("Too many events for an exact simulation; use chain_binomial.")
    return Trajectory(model.key, times, states, model.compartments, ci, cc, model.groups)


def chain_binomial(model: CompartmentModel, params: Mapping[str, float], state0, times,
                   interventions: Sequence[Intervention] = (), seed=None, runs: int = 1,
                   dt: float = 0.1) -> Trajectory:
    """Fixed-step simulation of ``runs`` independent outbreaks at once."""
    p, x0, times, inf, case = _setup(model, params, state0, times)
    rng = np.random.default_rng(seed)
    x = np.repeat(x0[:, None], runs, axis=1)
    change = model.stoichiometry
    source = [next((model.compartments.index(c) for c, d in r.change.items() if d < 0), None)
              for r in model.reactions]
    states = np.empty((len(times), len(x), runs))
    names = [r.name for r in model.reactions]
    tally = [np.array([n in m for n in names]) for m in model.counters.values()]
    counts = np.zeros((2 + len(tally), runs))
    cum = np.zeros((len(times), 2 + len(tally), runs))
    states[0] = x
    for k, (a, b) in enumerate(zip(times[:-1], times[1:]), start=1):
        steps = max(1, int(np.ceil((b - a) / dt - 1e-9)))
        h = (b - a) / steps
        for s in range(steps):
            rates = model.rates(x, p, transmission_modifier(interventions, a + s * h), a + s * h)
            events = np.zeros((len(source), runs))
            for c in range(len(x)):
                js = [j for j, src in enumerate(source) if src == c]
                if not js:
                    continue
                r = rates[js]
                total = r.sum(axis=0)
                hazard = np.divide(total, x[c], out=np.zeros(runs), where=x[c] > 0)
                left = rng.binomial(x[c].astype(np.int64), -np.expm1(-hazard * h))
                # Split the leavers between competing exits with successive binomials.
                remaining = total.copy()
                for i, j in enumerate(js):
                    if i == len(js) - 1:
                        events[j] = left
                    else:
                        q = np.divide(r[i], remaining, out=np.zeros(runs), where=remaining > 0)
                        events[j] = rng.binomial(left, np.clip(q, 0, 1))
                        left = left - events[j].astype(np.int64)
                        remaining = remaining - r[i]
            for j, src in enumerate(source):
                if src is None:
                    events[j] = rng.poisson(np.maximum(rates[j], 0) * h)
            x = x + change @ events
            counts[0] += events[inf].sum(axis=0)
            counts[1] += events[case].sum(axis=0)
            for i, m in enumerate(tally):
                counts[2 + i] += events[m].sum(axis=0)
        states[k] = x
        cum[k] = counts
    return Trajectory(model.key, times, states, model.compartments, cum[:, 0], cum[:, 1],
                      model.groups, {k: cum[:, 2 + i] for i, k in enumerate(model.counters)})
