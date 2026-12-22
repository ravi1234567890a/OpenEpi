import numpy as np
import pytest

from epiloom.models.agents import Policy, Vaccination, calibrate, measure_r0, run_agents
from epiloom.models.population import make_population

BASE = dict(latent_period=3.0, infectious_period=5.0, incubation_period=5.0, dispersion_k=0.5,
            asymptomatic_fraction=0.0)


@pytest.fixture(scope="module")
def pop():
    return make_population(120_000, "USA", 2025, seed=1)


@pytest.mark.parametrize("r0", [1.5, 2.5, 5.0])
def test_calibrated_r0_is_the_one_asked_for(pop, r0):
    tuned = calibrate(pop, r0, cases=2000, seed=1, **BASE)
    check = measure_r0(pop, cases=4000, seed=99, r0=r0, rate_scale=tuned["scale"], **BASE)
    assert check["r0"] == pytest.approx(r0, rel=0.12)


@pytest.mark.parametrize("r0,expected", [(1.5, 0.583), (2.5, 0.893), (4.0, 0.980)])
def test_final_size_matches_the_textbook_answer(pop, r0, expected):
    """With people mixing freely the share ever infected should follow 1 - exp(-R0 z)."""
    tuned = calibrate(pop, r0, cases=2000, seed=2, **BASE)
    r = run_agents(pop, r0=r0, rate_scale=tuned["scale"], days=400, initial_infections=200,
                   seed=3, track_offspring=False, **BASE)
    assert r.attack_rate == pytest.approx(expected, abs=0.06)


def test_nobody_is_lost_and_counts_add_up(pop):
    r = run_agents(pop, r0=2.0, days=120, seed=4, cfr=0.02, **BASE)
    total = r.susceptible + r.exposed + r.infectious + r.recovered + r.dead
    assert np.all(total == len(pop))
    assert r.infections_by_age.sum() == pytest.approx(len(pop) * r.attack_rate, rel=1e-9)
    assert r.deaths_by_age.sum() == r.deaths
    assert sum(v.sum() for v in r.by_setting.values()) == pytest.approx(
        r.infections.sum() - 20, rel=0.02)


def test_superspreading_follows_the_dispersion_asked_for(pop):
    """Smaller k should mean fewer people causing more of the infections."""
    shares = []
    for k in (0.1, 2.0):
        tuned = calibrate(pop, 2.0, cases=2000, seed=5, **{**BASE, "dispersion_k": k})
        r = run_agents(pop, r0=2.0, rate_scale=tuned["scale"], days=250, initial_infections=200,
                       seed=6, **{**BASE, "dispersion_k": k})
        shares.append(r.top_fifth_share)
    assert shares[0] > shares[1] + 0.1


def test_closing_schools_moves_and_prevents_infections(pop):
    kw = dict(r0=2.5, days=200, initial_infections=100, seed=7, track_offspring=False, **BASE)
    free = run_agents(pop, **kw)
    shut = run_agents(pop, policies=(Policy(0, 200, closures=("classroom",)),), **kw)
    assert shut.by_setting["classroom"].sum() == 0
    assert shut.attack_rate < free.attack_rate


def test_isolation_and_vaccination_reduce_infections(pop):
    kw = dict(r0=2.0, days=220, initial_infections=100, seed=8, track_offspring=False, **BASE)
    free = run_agents(pop, **kw)
    isolated = run_agents(pop, policies=(Policy(0, 220, isolation=0.8, isolation_delay=0),), **kw)
    jabbed = run_agents(pop, vaccination=Vaccination(0, 0.01, 0.9, oldest_first=False), **kw)
    assert isolated.attack_rate < free.attack_rate
    assert jabbed.attack_rate < free.attack_rate
    assert jabbed.vaccinated[-1] > 0


def test_waning_immunity_allows_a_second_wave(pop):
    """Immunity that fades is not enough on its own: once an outbreak burns out in a closed
    population there is nobody left to restart it, so a trickle of arrivals is needed too."""
    kw = dict(r0=2.5, days=1000, initial_infections=100, imported_per_day=0.5, seed=9,
              track_offspring=False, **BASE)
    once = run_agents(pop, **kw)
    again = run_agents(pop, immunity_years=0.5, **kw)
    assert again.infections.sum() > 1.5 * once.infections.sum()
    closed = run_agents(pop, immunity_years=0.5, **{**kw, "imported_per_day": 0.0})
    assert closed.susceptible[-1] > 0.9 * len(pop), "immunity should fade away by the end"


def test_imported_cases_can_restart_an_outbreak(pop):
    r = run_agents(pop, r0=0.6, days=200, initial_infections=1, imported_per_day=2.0, seed=10,
                   track_offspring=False, **BASE)
    assert r.by_setting["imported"].sum() > 100


def test_bad_settings_are_refused(pop):
    with pytest.raises(ValueError):
        run_agents(pop, r0=0, **BASE)
    with pytest.raises(ValueError):
        run_agents(pop, initial_infections=0, **BASE)
    with pytest.raises(ValueError):
        Policy(10, 5)
    with pytest.raises(ValueError):
        Policy(0, 10, closures=("pub",))
    with pytest.raises(ValueError):
        make_population(10, "USA")
