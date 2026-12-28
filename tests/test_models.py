import numpy as np
import pytest

from epiloom.epi.growth import r_from_growth_seir, r_from_growth_staged
from epiloom.models import MODELS, Intervention, get_model, simulate
from epiloom.models.analysis import (
    _linearise,
    basic_reproduction_number,
    final_size,
    growth_rate,
    herd_immunity_threshold,
)
from epiloom.models.library import staged_seir
from epiloom.models.stochastic import chain_binomial, gillespie

ALL = list(MODELS.values())


def _people(m, states):
    """Total people at each time (a model with mosquitoes keeps them apart)."""
    idx = [i for i, c in enumerate(m.compartments) if not m.people or c in m.people]
    return states[:, idx].sum(axis=1)


@pytest.mark.parametrize("m", ALL, ids=lambda m: m.key)
def test_people_are_conserved_and_never_negative(m):
    x0 = m.initial_state(10_000, 10)
    tr = simulate(m, None, x0, np.arange(301))
    assert np.allclose(_people(m, tr.states), 10_000, rtol=1e-6)
    assert tr.states.min() > -1e-4


@pytest.mark.parametrize("m", ALL, ids=lambda m: m.key)
def test_own_solver_matches_scipy(m):
    x0, t = m.initial_state(10_000, 10), np.arange(161)
    ours = simulate(m, None, x0, t, method="dopri5", rtol=1e-9, atol=1e-9)
    ref = simulate(m, None, x0, t, method="lsoda", rtol=1e-11, atol=1e-11)
    assert np.allclose(ours.states, ref.states, atol=1e-4)


@pytest.mark.parametrize("method,order", [("euler", 1), ("rk4", 4)])
def test_fixed_step_solvers_have_the_right_order(method, order):
    m = get_model("sir")
    x0, t = m.initial_state(1, 0.01), [0, 20]
    ref = simulate(m, None, x0, t, method="lsoda", rtol=1e-13, atol=1e-13).states[-1]
    e = [np.abs(simulate(m, None, x0, t, method=method, dt=h).states[-1] - ref).max()
         for h in (0.5, 0.25)]
    assert np.log2(e[0] / e[1]) == pytest.approx(order, abs=0.35)


def test_r0_formulas():
    p = {"beta": 0.6, "infectious_period": 5}
    assert basic_reproduction_number(get_model("sir"), p) == pytest.approx(3)
    assert basic_reproduction_number(get_model("seir"), p) == pytest.approx(3)
    q = {**p, "asymptomatic": 0.4, "relative_infectiousness": 0.5}
    assert basic_reproduction_number(get_model("seiar"), q) == pytest.approx(3 * (0.6 + 0.4 * 0.5))
    # Proportionate mixing: R0 grows with the mean square of activity.
    f, r = 0.2, 5.0
    lo = 1 / (f * r + 1 - f)
    want = 3 * (f * (r * lo) ** 2 + (1 - f) * lo**2)
    two = {**p, "high_fraction": f, "activity_ratio": r}
    assert basic_reproduction_number(get_model("sir_two_group"), two) == pytest.approx(want)


def test_two_group_model_reduces_to_sir():
    p = {"beta": 0.5, "infectious_period": 5}
    a, b = get_model("sir"), get_model("sir_two_group")
    t = np.arange(120)
    x = simulate(a, p, a.initial_state(1e4, 10), t)
    y = simulate(b, {**p, "activity_ratio": 1.0}, b.initial_state(1e4, 10), t)
    assert np.allclose(x["I"], y["Ih"] + y["Il"], atol=1e-2)


def test_final_size_and_growth_match_simulation():
    m, p = get_model("sir"), {"beta": 0.5, "infectious_period": 4}
    tr = simulate(m, p, m.initial_state(1e6, 0.01), np.arange(401))
    assert tr["R"][-1] / 1e6 == pytest.approx(final_size(2), abs=1e-5)
    assert np.log(tr["I"][20] / tr["I"][10]) / 10 == pytest.approx(growth_rate(m, p), rel=1e-3)
    assert final_size(0.9) == 0 and herd_immunity_threshold(4) == 0.75


def test_sis_settles_at_its_known_level():
    m = get_model("sis")
    tr = simulate(m, {"beta": 0.5, "infectious_period": 4}, m.initial_state(1000, 1), [0, 500])
    assert tr["I"][-1] == pytest.approx(500, rel=1e-5)


def test_intervention_applies_only_while_active():
    m = get_model("sir")
    x0, t = m.initial_state(1e5, 10), np.arange(201)
    free = simulate(m, None, x0, t)
    full = simulate(m, None, x0, t, [Intervention(20, 60, 1.0)])
    assert np.allclose(free.states[:21], full.states[:21], rtol=1e-6)
    assert full.cumulative_infections[60] == pytest.approx(full.cumulative_infections[20], rel=1e-6)
    assert full.cumulative_infections[-1] > full.cumulative_infections[60] * 2


def test_batched_run_equals_single_runs():
    m = get_model("seir")
    b = np.array([0.3, 0.7])
    x0 = m.initial_state(np.full(2, 1e4), np.full(2, 5.0))
    both = simulate(m, {"beta": b}, x0, np.arange(50), method="rk4")
    for i in range(2):
        one = simulate(m, {"beta": b[i]}, m.initial_state(1e4, 5), np.arange(50), method="rk4")
        assert np.allclose(both.states[:, :, i], one.states)


@pytest.mark.parametrize("m", ALL, ids=lambda m: m.key)
def test_chain_binomial_mean_follows_the_equations(m):
    x0, t = m.initial_state(20_000, 400), np.arange(31)
    ode = simulate(m, None, x0, t)
    mc = chain_binomial(m, None, x0, t, runs=300, seed=3, dt=0.05)
    assert np.all(mc.states >= 0)
    assert mc.cumulative_infections[-1].mean() == pytest.approx(ode.cumulative_infections[-1], rel=0.04)
    if m.key != "sir_demography":
        assert np.all(_people(m, mc.states) == 20_000)


def test_gillespie_extinction_probability():
    """From one case an SIR outbreak dies out with probability 1/R0."""
    m, p = get_model("sir"), {"beta": 0.5, "infectious_period": 4}
    x0 = m.initial_state(500, 1)
    sizes = [gillespie(m, p, x0, [0, 200], seed=i).cumulative_infections[-1] for i in range(400)]
    assert np.mean(np.array(sizes) < 50) == pytest.approx(0.5, abs=0.08)


def test_gillespie_agrees_with_chain_binomial():
    m, x = get_model("seir"), get_model("seir").initial_state(1000, 50)
    a = np.mean([gillespie(m, None, x, [0, 40], seed=i).cumulative_infections[-1] for i in range(40)])
    b = chain_binomial(m, None, x, [0, 40], runs=400, seed=1, dt=0.05).cumulative_infections[-1].mean()
    assert a == pytest.approx(b, rel=0.05)


def test_bad_inputs_are_refused():
    m = get_model("sir")
    with pytest.raises(ValueError):
        m.complete({"beat": 1})
    with pytest.raises(ValueError):
        m.complete({"beta": -1})
    with pytest.raises(ValueError):
        m.initial_state(100, 200)
    with pytest.raises(ValueError):
        get_model("sis").initial_state(100, 1, immune_fraction=0.5)
    with pytest.raises(ValueError):
        Intervention(10, 5, 0.5)


def test_staged_seir_keeps_r0_and_final_size_but_grows_faster():
    p = {"beta": 0.6, "latent_period": 3, "infectious_period": 5}
    plain, staged = get_model("seir"), get_model("seir_gamma")
    assert basic_reproduction_number(staged, p) == pytest.approx(3)
    tr = simulate(staged, p, staged.initial_state(1e6, 1), np.arange(601))
    assert tr["R"][-1] / 1e6 == pytest.approx(final_size(3), abs=1e-4)
    # Less variable stages shorten the generation interval's spread, so growth is faster.
    assert growth_rate(staged, p) > growth_rate(plain, p) * 1.05  # 0.201 against 0.185
    # The stages are read as one group, so the interface still sees S, E, I and R.
    assert staged.shown == ("S", "E", "I", "R")
    assert np.allclose(tr["I"], tr.states[:, 4:7].sum(axis=1))


@pytest.mark.parametrize("m,n", [(1, 1), (2, 3), (4, 2), (3, 3)])
def test_growth_rate_of_staged_seir_matches_wallinga_lipsitch(m, n):
    """The growth rate of the equations, put through the exact formula, gives back R0."""
    p = {"beta": 0.5, "latent_period": 2.5, "infectious_period": 6}
    model = staged_seir(m, n)
    r = growth_rate(model, p)
    assert r_from_growth_staged(r, 2.5, 6, m, n) == pytest.approx(3, rel=1e-5)
    if (m, n) == (1, 1):
        assert r_from_growth_seir(r, 2.5, 6) == pytest.approx(3, rel=1e-5)


def test_staged_seir_stage_length_has_the_gamma_spread():
    """Everyone starting in E1 with no new infections: the time to onset is Erlang(3, L/3)."""
    m = get_model("seir_gamma")
    x0 = np.zeros(len(m.compartments))
    x0[m.compartments.index("S")] = 1.0  # one susceptible so N > 0; beta 0 keeps it there
    x0[m.compartments.index("E1")] = 1.0
    t = np.linspace(0, 40, 4001)
    tr = simulate(m, {"beta": 0.0, "latent_period": 3}, x0, t, rtol=1e-10, atol=1e-12)
    onset = tr.cumulative_cases
    density = np.diff(onset) / np.diff(t)
    mid = (t[1:] + t[:-1]) / 2
    mean = np.sum(mid * density * np.diff(t))
    var = np.sum((mid - mean) ** 2 * density * np.diff(t))
    assert mean == pytest.approx(3, rel=1e-3)
    assert np.sqrt(var) / mean == pytest.approx(1 / np.sqrt(3), rel=1e-2)


def test_age_model_reduces_to_seir_when_groups_are_alike():
    base = {"beta": 0.5, "latent_period": 3, "infectious_period": 5}
    same = {**base, "child_contacts": 1.0, "older_contacts": 1.0, "within_group": 0.7}
    age = get_model("seir_age")
    assert basic_reproduction_number(age, same) == pytest.approx(2.5)
    t = np.arange(400)
    a = simulate(get_model("seir"), base, get_model("seir").initial_state(1e6, 1), t)
    b = simulate(age, same, age.initial_state(1e6, 1), t)
    assert b["R"][-1] == pytest.approx(a["R"][-1], rel=1e-3)
    assert age.shown == ("S", "E", "I", "R")


def test_age_model_r0_is_the_next_generation_eigenvalue():
    """R0 from the reactions equals the eigenvalue worked out by hand from the mixing rule."""
    age = get_model("seir_age")
    p = age.complete({"beta": 0.4, "infectious_period": 6, "child_susceptibility": 0.7})
    share = np.array([p["child_share"], 1 - p["child_share"] - p["older_share"], p["older_share"]])
    rel = np.array([p["child_contacts"], 1.0, p["older_contacts"]])
    act = rel / np.sum(share * rel)
    sus = np.array([p["child_susceptibility"], 1, 1])
    eps, w = p["within_group"], share * act
    # Next-generation matrix K[g, h]: new infections in group g caused by one case in group h.
    k = np.empty((3, 3))
    for g in range(3):
        for h in range(3):
            per_contact = eps * (g == h) / share[h] + (1 - eps) * w[h] / w.sum() / share[h]
            k[g, h] = p["beta"] * p["infectious_period"] * share[g] * act[g] * sus[g] * per_contact
    want = np.max(np.abs(np.linalg.eigvals(k)))
    assert basic_reproduction_number(age, p) == pytest.approx(want, rel=1e-6)
    # With equal susceptibility, uneven contact raises R0 above the even-mixing value beta * D.
    assert basic_reproduction_number(age, {"beta": 0.4, "infectious_period": 6}) > 0.4 * 6


def test_age_model_contacts_are_reciprocal():
    """Infections passed from children to older adults per case-pair balance the other way."""
    age = get_model("seir_age")
    p = age.complete({"within_group": 0.3})
    # The linearisation works on shares of a population of one.
    x0 = age.initial_state(1.0, 0.0, p)
    f, _ = _linearise(age, p)
    idx = {c: age.infected.index(c) for c in age.infected}
    sizes = {g: x0[age.compartments.index(f"S_{g}")] for g in ("child", "adult", "older")}
    for g, h in [("child", "older"), ("child", "adult"), ("adult", "older")]:
        # Contacts g->h per pair equals h->g per pair once susceptibility is equal.
        a = f[idx[f"E_{g}"], idx[f"I_{h}"]] / sizes[g]
        b = f[idx[f"E_{h}"], idx[f"I_{g}"]] / sizes[h]
        assert a == pytest.approx(b, rel=1e-6)


def test_age_model_refuses_impossible_shares():
    with pytest.raises(ValueError):
        get_model("seir_age").complete({"child_share": 0.6, "older_share": 0.4})
