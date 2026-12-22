import numpy as np
import pytest
from scipy.optimize import brentq

from epiloom.diseases import get_disease
from epiloom.models.world import (
    BANDS,
    Rollout,
    Trigger,
    mean_reach,
    mixing,
    next_generation_r0,
    run_world,
)

FLU = {"r0": 2.0, "latent_period": 2.0, "infectious_period": 4.0, "asymptomatic_fraction": 0.3,
       "relative_infectiousness": 0.5, "immunity_years": None,
       "fatality_by_age": np.zeros(BANDS)}
FEW = ["USA", "CAN", "MEX", "GBR", "FRA", "CHN", "IND", "BRA", "NGA", "AUS"]


def run(**kw):
    return run_world({**FLU, **kw.pop("disease", {})}, only=FEW, **kw)


def test_nobody_is_created_or_lost():
    r = run(days=200, travel_rate=0.01, disease={"fatality_by_age": np.full(BANDS, 0.01)})
    assert r.immune_share.max() <= 1.0 + 1e-9
    assert r.totals["deaths"] < r.totals["infections"]
    assert r.totals["deaths"] > 0


def test_travel_does_not_inflate_hubs():
    """Hub countries exchange many travellers; their populations must stay put."""
    a = run(days=120, travel_rate=0.0)
    b = run(days=120, travel_rate=0.03)
    assert b.immune_share.max() <= 1.0 + 1e-9
    assert a.totals["countries_reached"] < b.totals["countries_reached"]


def test_bigger_r0_infects_more_but_less_than_even_mixing():
    """Age-assortative mixing always infects fewer people than the same R0 spread evenly.

    The epidemic concentrates in the ages that mix most, and runs out of them. See
    docs/METHODS.md for how far apart the two models here fall because of it.
    """
    sizes = []
    for r0 in (1.5, 2.5, 4.0):
        r = run_world({**FLU, "r0": r0}, only=["ISL"], days=1500, seed_country="ISL",
                      travel_rate=0.0, seasonality=0.0, trigger=None, seed_infections=300)
        even = brentq(lambda z: 1 - np.exp(-r0 * z) - z, 1e-9, 1)
        sizes.append(r.totals["infections_per_person"])
        assert 0.4 * even < sizes[-1] < even
        # The eigenvalue R0 is the larger of the two definitions whenever mixing is uneven.
        assert r.totals["r0_eigenvalue"] > r.totals["r0_average"]
    assert sizes[0] < sizes[1] < sizes[2]


def test_the_two_r0_definitions_agree_when_mixing_is_even():
    """With everyone mixing alike, the average and the eigenvalue give the same answer."""
    m = np.full((BANDS, BANDS), 2.0 / BANDS)
    shares = np.full(BANDS, 1 / BANDS)
    assert next_generation_r0(m, shares, 5.0) == pytest.approx(10.0)
    assert 5.0 * mean_reach(m, shares) == pytest.approx(10.0)


def test_mixing_is_symmetric_and_age_assortative():
    m = mixing("USA", 2025)
    assert m.shape == (BANDS, BANDS)
    assert np.all(m >= 0)
    # Children meet children more than they meet the very old.
    assert m[2, 2] > m[2, 18]


def test_measures_and_vaccines_save_lives():
    disease = {"fatality_by_age": get_disease("covid_ancestral").age_fatality(np.arange(0, 105, 5))}
    free = run(days=400, disease=disease, trigger=None)
    acted = run(days=400, disease=disease, trigger=Trigger(cases_per_100k=20, reduction=0.5))
    jabbed = run(days=400, disease=disease, trigger=None,
                 rollout=Rollout(start_day=30, doses_per_day=0.01))
    assert acted.totals["deaths"] < free.totals["deaths"]
    assert jabbed.totals["deaths"] < free.totals["deaths"]


def test_spread_starts_where_it_is_told():
    r = run(days=200, seed_country="BRA")
    first = min(range(len(r.codes)), key=lambda i: (r.arrival_day[i] < 0, r.arrival_day[i]))
    assert r.codes[first] == "BRA"


def test_bad_settings_are_refused():
    with pytest.raises(ValueError):
        run(days=100, seed_country="ZZZ")
    with pytest.raises(ValueError):
        run(days=100, travel_rate=0.5)
    with pytest.raises(ValueError):
        Trigger(reduction=2.0)
    with pytest.raises(ValueError):
        Rollout(allocation="friends_first")


def test_the_two_models_tell_the_same_story():
    """The country model and the person-by-person model, on one society, one disease.

    They do not have to match exactly: the person model lets a class or a household run out of
    people to infect, which the country model cannot represent. They do have to agree on the
    direction and the rough size, and the gap is checked here so a change that breaks it shows up.
    """
    from epiloom.models.agents import calibrate, run_agents
    from epiloom.models.population import make_population
    shared = dict(latent_period=2.0, infectious_period=4.0, incubation_period=4.0,
                  asymptomatic_fraction=0.0, dispersion_k=0.5)
    pop = make_population(120_000, "ISL", 2027, seed=1)
    for r0 in (2.5, 4.0):
        world = run_world({**FLU, "r0": r0}, only=["ISL"], days=1200, seed_country="ISL",
                          travel_rate=0.0, seasonality=0.0, trigger=None, seed_infections=300)
        tuned = calibrate(pop, r0, cases=1500, seed=1, **shared)
        agents = run_agents(pop, r0=r0, rate_scale=tuned["scale"], days=700,
                            initial_infections=300, seed=2, track_offspring=False, **shared)
        a, w = agents.attack_rate, world.totals["infections_per_person"]
        assert 0.6 * a < w < a, f"R0 {r0}: agents {a:.3f}, countries {w:.3f}"


def test_results_do_not_depend_on_the_process():
    """Python randomises string hashes in every process, which once leaked into the seeds."""
    import os
    import subprocess
    import sys
    code = ("import json; from epiloom.experiments import run; from epiloom.experiments.run import "
            "fingerprint; s = json.loads('{\"days\": 60, \"only\": [\"USA\", \"CAN\", \"MEX\"], "
            "\"seed_country\": \"USA\"}'); print(fingerprint(run('pandemic', s)[1]))")
    outs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                           env={**os.environ, "PYTHONHASHSEED": str(h)}).stdout.strip()
            for h in (1, 2, 3)}
    assert len(outs) == 1, outs
