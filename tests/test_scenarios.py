"""The scenario engine must agree with the worldwide model and behave sensibly."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from epiloom.api import create_app
from epiloom.diseases.catalog import get_disease
from epiloom.experiments import run
from epiloom.models import scenarios as sc
from epiloom.models import world as wd

D = get_disease("covid_ancestral")
FAT = D.age_fatality(np.arange(0, 105, 5))
RANGES = {k: (D.parameters[k]["low"], D.parameters[k]["high"]) for k in sc.UNCERTAIN}


def _point():
    v = D.values
    x = {k: np.array([float(v[k])]) for k in sc.UNCERTAIN}
    x["cfr_scale"] = np.ones(1)
    return x


def test_one_run_reproduces_the_worldwide_model_for_a_country():
    v = D.values
    disease = {"r0": v["r0"], "latent_period": v["latent_period"],
               "infectious_period": v["infectious_period"],
               "asymptomatic_fraction": v["asymptomatic_fraction"], "relative_infectiousness": 0.5,
               "immunity_years": v["immunity_years"], "fatality_by_age": FAT}
    ref = wd.run_world(disease, start="2027-02-10", days=200, seed_country="GBR", seed_infections=50,
                       travel_rate=0, only=["GBR"], seasonality=0.15)
    parts, norm, pops = sc._prepare("GBR", 2027, 0)
    mine = sc.simulate_batch(_point(), pops, parts, norm, 200, sc.Scenario("x"), 50, 0.15, FAT,
                             40, sc.Hospital())
    assert mine["infections"].sum() == pytest.approx(ref.totals["infections"], rel=1e-9)
    assert mine["deaths"].sum() == pytest.approx(ref.totals["deaths"], rel=1e-9)


def test_people_are_conserved_and_measures_help():
    parts, norm, pops = sc._prepare("GBR", 2027, 0)
    base = sc.simulate_batch(_point(), pops, parts, norm, 300, sc.Scenario("b"), 50, 0.1, FAT, 0,
                             sc.Hospital())
    assert base["infections"].sum() <= pops.sum() * 3  # reinfection allowed, but bounded
    shut = sc.Scenario("s", [sc.Measure(10, None, classroom=0, workplace=0.3, other=0.8)])
    cut = sc.simulate_batch(_point(), pops, parts, norm, 300, shut, 50, 0.1, FAT, 0, sc.Hospital())
    assert cut["infections"].max() < base["infections"].max()


def test_vaccination_goes_to_the_priority_group_first():
    parts, norm, pops = sc._prepare("GBR", 2027, 0)
    vac = sc.Scenario("v", vaccination=sc.Vaccination(0, 0.001, 1.0, "oldest_first", 1.0))
    r = sc.simulate_batch(_point(), pops, parts, norm, 30, vac, 50, 0, FAT, 0, sc.Hospital())
    assert r["doses"][0] == pytest.approx(30 * 0.001 * pops.sum(), rel=1e-6)
    young = sc.Scenario("v", vaccination=sc.Vaccination(0, 0.001, 1.0, "youngest_first", 1.0))
    r2 = sc.simulate_batch(_point(), pops, parts, norm, 30, young, 50, 0, FAT, 0, sc.Hospital())
    assert r["deaths"].sum() < r2["deaths"].sum()


def test_latin_hypercube_covers_each_slice_once():
    u = sc.latin_hypercube(50, 3, np.random.default_rng(1))
    for j in range(3):
        assert sorted((u[:, j] * 50).astype(int)) == list(range(50))


def test_draws_are_reproducible_and_inside_their_ranges():
    a = sc.draw_inputs(D.values, RANGES, 100, 7)
    b = sc.draw_inputs(D.values, RANGES, 100, 7)
    assert all(np.array_equal(a[k], b[k]) for k in sc.UNCERTAIN)
    for k, (lo, hi) in RANGES.items():
        assert a[k].min() >= lo and a[k].max() <= hi


def test_prcc_finds_the_driver():
    rng = np.random.default_rng(2)
    X = rng.random((400, 3))
    y = 5 * X[:, 0] + 0.1 * X[:, 1] + 0.05 * rng.standard_normal(400)
    p = sc.prcc(X, y)
    assert p[0] > 0.95 and abs(p[2]) < 0.2


def test_experiment_runs_and_is_reproducible():
    spec = {"country": "GBR", "samples": 60, "days": 200,
            "scenarios": [{"name": "Close schools", "measures": [{"start": 20, "classroom": 0}]}]}
    _, a = run("scenarios", spec)
    _, b = run("scenarios", spec)
    assert a == b
    s = a["scenarios"][1]
    assert s["versus_baseline"]["infections_averted"]["median"] > 0
    assert a["assumptions"]["note"]
    assert set(a["sensitivity"]["prcc"]["deaths"]) == set(a["sensitivity"]["inputs"])


@pytest.mark.parametrize("spec,message", [
    ({"scenarios": [{"name": "Baseline: x"}]}, "baseline is added"),
    ({"scenarios": [{"name": "a"}, {"name": "a"}]}, "own name"),
    ({"scenarios": [{"name": "a", "measures": [{"start": 9, "end": 3}]}]}, "end after it starts"),
    ({"scenarios": [{"name": "a"}], "country": "ZZZ"}, "Unknown country"),
    ({"scenarios": [{"name": "a"}], "ranges": {"r0": [5, 2]}}, "low value above"),
    ({"scenarios": [{"name": "a"}], "overrides": {"r0": 9}, "ranges": {"r0": [2, 3]}}, "outside its range"),
    ({"scenarios": [{"name": "a"}], "disease": "malaria"}, "person to person"),
])
def test_bad_scenarios_give_readable_errors(spec, message):
    with pytest.raises(ValueError, match=message):
        run("scenarios", spec)


def test_api_serves_the_tools():
    c = TestClient(create_app("sqlite://"))
    assert len(c.get("/api/epi/linelists").json()) == 4
    r = c.post("/api/epi/table", json={"a": 43, "b": 11, "c": 3, "d": 18})
    assert r.status_code == 200 and r.json()["risk_ratio"]["estimate"] > 5
    bad = c.post("/api/epi/table", json={"a": -1, "b": 1, "c": 1, "d": 1})
    assert bad.status_code == 422 and "greater than or equal to 0" in bad.json()["detail"]
    r = c.post("/api/epi/investigate", json={"source": "oswego_1940", "case": "ill",
                                              "positive": "Yes", "exposures": ["vanilla_ice_cream"]})
    assert r.json()["exposures"][0]["cells"]["a"] == 43
    assert c.post("/api/epi/samplesize", json={"kind": "survey"}).json()["n"] == 385
    r = c.post("/api/epi/investigate", json={"text": "a,b\n1,2\n", "case": "zzz"})
    assert r.status_code == 422 and "no column called" in r.json()["detail"]
