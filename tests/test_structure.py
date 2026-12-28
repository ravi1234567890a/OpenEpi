"""The features that can be added to any model: stages, age groups, regions, hospitals, vaccines,
waning immunity, seasons, behaviour, and the mosquito model."""

import numpy as np
import pytest

from epiloom.data.contacts import age_contacts, population_by_band, reciprocal
from epiloom.models import Intervention, get_model, simulate
from epiloom.models.analysis import basic_reproduction_number, final_size, summary
from epiloom.models.library import SEIR, SEIR_GAMMA
from epiloom.models.stochastic import chain_binomial
from epiloom.models.structure import build_model, gravity_travel, staged, stratified

T = np.arange(201)


@pytest.fixture
def client(tmp_path):
    from fastapi.testclient import TestClient

    from epiloom.api.app import create_app

    return TestClient(create_app(f"sqlite:///{tmp_path}/t.db", frontend=tmp_path / "none"))


def run(m, params=None, days=T, n=1e5, i0=10, controls=()):
    p = m.complete(params or {})
    return simulate(m, p, m.initial_state(n, i0, p), days, controls)


def people(m, tr):
    idx = [i for i, c in enumerate(m.compartments) if not m.people or c in m.people]
    return tr.states[:, idx].sum(axis=1)


def test_general_staging_reproduces_the_hand_written_staged_seir():
    m = staged(SEIR, {"E": 3, "I": 3})
    a, b = run(m), run(SEIR_GAMMA)
    assert np.allclose(a["I"], b["I"], atol=1e-6)
    assert np.allclose(a.cumulative_cases, b.cumulative_cases, atol=1e-6)


@pytest.mark.parametrize("key", ["sir", "seir", "seird", "seiar", "sirs", "sis", "sir_two_group",
                                 "seir_age", "vector_seir"])
def test_stages_keep_r0_and_people(key):
    base = get_model(key)
    m = build_model(key, 3 if base.has("E") else 1, 4)
    p = base.defaults
    assert basic_reproduction_number(m, p) == pytest.approx(basic_reproduction_number(base, p),
                                                            rel=1e-6)
    tr = run(m, p)
    assert np.allclose(people(m, tr), 1e5, rtol=1e-6) and tr.states.min() > -1e-4


def test_stages_make_growth_faster_but_keep_the_final_size():
    """Less variable stages speed growth for the same R0 (Wallinga & Lipsitch 2007), and the final
    size depends on R0 alone (Ma & Earn 2006)."""
    sir, staged_sir = get_model("sir"), build_model("sir", 1, 5)
    p = {"beta": 0.5, "infectious_period": 4}
    assert summary(staged_sir, p)["growth_rate"] > summary(sir, p)["growth_rate"]
    tr = run(staged_sir, p, np.arange(400), n=1e6, i0=1)
    assert tr["R"][-1] / 1e6 == pytest.approx(final_size(2.0), abs=2e-3)
    assert summary(staged_sir, p)["final_size"] == pytest.approx(final_size(2.0))


def test_contact_matrices_are_reciprocal_and_from_polymod():
    shares, c = age_contacts("USA", 2025, "All")
    n = population_by_band("USA", 2025)
    assert shares.sum() == pytest.approx(1) and len(shares) == 8
    assert np.allclose(c * n[:, None], (c * n[:, None]).T)
    # Germany reported the fewest contacts and Italy the most (Mossong et al. 2008, Table 1).
    de, it = age_contacts("DEU", 2025, "Germany")[1], age_contacts("ITA", 2025, "Italy")[1]
    assert (de.sum(axis=1) < it.sum(axis=1)).all()
    m = np.array([[2.0, 1.0], [3.0, 4.0]])
    r = reciprocal(m, np.array([1.0, 3.0]))
    assert np.allclose(r * [[1], [3]], (r * [[1], [3]]).T)


@pytest.mark.parametrize("key", ["sir", "seir", "seird", "seiar", "sirs", "sis"])
def test_age_groups_keep_r0_with_equal_susceptibility(key):
    base = get_model(key)
    m = build_model(key, ages=("GBR", 2025, "United Kingdom"))
    p = base.defaults
    assert basic_reproduction_number(m, p) == pytest.approx(basic_reproduction_number(base, p),
                                                            rel=1e-5)
    assert np.allclose(people(m, run(m, p)), 1e5, rtol=1e-6)


def test_age_groups_differ_and_unsusceptible_groups_stay_uninfected():
    m = build_model("seir", ages=("USA", 2025, "All"))
    tr = run(m)
    shares = age_contacts("USA", 2025, "All")[0]
    rates = [tr.counts[f"infections_a{i}"][-1] / (1e5 * shares[i]) for i in range(8)]
    # School ages mix most, so they are hit hardest; the oldest band least.
    assert np.argmax(rates) in (1, 2) and np.argmin(rates) == 7
    sus = (0.0, 1, 1, 1, 1, 1, 1, 1)
    m0 = build_model("seir", ages=("USA", 2025, "All", sus))
    assert run(m0).counts["infections_a0"][-1] < 1e-6


def test_regions_spread_only_through_travel():
    shut = ((1.0, 0.0), (0.0, 1.0))
    m = build_model("seir", regions=(("A", "B"), (0.5, 0.5), shut, None, 0))
    tr = run(m)
    assert tr.counts["infections_r1"][-1] < 1e-9 < tr.counts["infections_r0"][-1]
    p = get_model("seir").defaults
    assert basic_reproduction_number(m, p) == pytest.approx(basic_reproduction_number(SEIR, p),
                                                            rel=1e-6)
    linked = build_model("seir", regions=(("A", "B"), (0.5, 0.5),
                                          tuple(map(tuple, gravity_travel([0.5, 0.5], 0.01))),
                                          None, 0))
    tr = run(linked)
    assert tr.counts["infections_r1"][-1] > 1000
    # The region it starts in peaks first.
    assert np.argmax(tr["I_r0"]) < np.argmax(tr["I_r1"])


def test_gravity_travel_rows_add_up_and_favour_near_big_places():
    t = gravity_travel([0.6, 0.3, 0.1], 0.1, [(40, -74), (40.5, -74.5), (34, -118)])
    assert np.allclose(t.sum(axis=1), 1) and np.allclose(np.diag(t), 0.9)
    assert t[1, 0] > t[1, 2]


def test_places_can_respond_differently_to_the_same_measure():
    shut = ((1.0, 0.0), (0.0, 1.0))
    m = build_model("seir", regions=(("A", "B"), (0.5, 0.5), shut, (1.0, 0.0), None))
    measure = [Intervention(0, 200, 0.5)]
    on, off = run(m, controls=measure), run(m)
    assert on.counts["infections_r0"][-1] < 0.5 * off.counts["infections_r0"][-1]
    assert on.counts["infections_r1"][-1] == pytest.approx(off.counts["infections_r1"][-1])


def test_hospitals_follow_their_shares_and_beds_change_deaths():
    m = build_model("seir", hospitals=True)
    plenty = {"hospital_beds": 5000, "icu_beds": 500}
    tr = run(m, plenty, np.arange(500))
    p = m.complete(plenty)
    admitted = tr.counts["admissions"][-1]
    assert admitted == pytest.approx(p["hospital_share"] * tr.cumulative_cases[-1], rel=1e-3)
    expected = admitted * ((1 - p["icu_share"]) * p["hospital_fatality"]
                           + p["icu_share"] * p["icu_fatality"])
    assert tr["D"][-1] == pytest.approx(expected, rel=1e-3)
    short = run(m, {"hospital_beds": 10, "icu_beds": 1}, np.arange(500))
    assert short["D"][-1] > 1.5 * tr["D"][-1]
    assert basic_reproduction_number(m, p) == pytest.approx(2.5, rel=1e-6)
    assert np.allclose(people(m, tr), 1e5, rtol=1e-6)


def test_hospital_beds_are_shared_across_age_groups():
    m = build_model("seir", hospitals=True, ages=("USA", 2025, "All"))
    tr = run(m, {"hospital_beds": 30, "icu_beds": 3}, np.arange(300))
    base = run(build_model("seir", hospitals=True), {"hospital_beds": 30, "icu_beds": 3},
               np.arange(300))
    assert tr["D"][-1] > 0 and base["D"][-1] > 0 and np.allclose(people(m, tr), 1e5, rtol=1e-6)


def test_vaccination_with_waning():
    m = build_model("seir", vaccination=True)
    p = get_model("seir").defaults
    none = run(m, {"vaccination_rate": 0})
    assert none.cumulative_infections[-1] == pytest.approx(run(SEIR, p).cumulative_infections[-1],
                                                           rel=1e-6)
    early = run(m, {"vaccination_start": 0, "vaccination_rate": 0.05, "vaccine_efficacy": 1.0,
                    "vaccine_protection": 36500})
    assert early.cumulative_infections[-1] < 0.2 * none.cumulative_infections[-1]
    fading = run(m, {"vaccination_start": 0, "vaccination_length": 20, "vaccination_rate": 0.05,
                     "vaccine_efficacy": 1.0, "vaccine_protection": 30})
    assert fading.cumulative_infections[-1] > early.cumulative_infections[-1]
    assert fading.counts["vaccinations"][-1] > 0
    assert basic_reproduction_number(m, m.complete({})) == pytest.approx(2.5, rel=1e-6)


def test_waning_immunity_matches_sirs():
    p = {"beta": 0.4, "infectious_period": 5, "immunity_duration": 120}
    a, b = run(build_model("sir", waning=True), p, np.arange(800)), run(get_model("sirs"), p,
                                                                         np.arange(800))
    assert np.allclose(a["I"], b["I"], atol=1e-6)


def test_seasons_and_behaviour():
    flat = run(build_model("seir", seasonality=True), {"seasonal_amplitude": 0})
    assert np.allclose(flat["I"], run(SEIR)["I"], atol=1e-6)
    early = run(build_model("seir", seasonality=True), {"seasonal_peak_day": 0})
    late = run(build_model("seir", seasonality=True), {"seasonal_peak_day": 180})
    assert np.argmax(early.incidence) < np.argmax(late.incidence)
    calm = run(build_model("seir", behaviour=True), {"behaviour_threshold": 0.005})
    assert calm.incidence.max() < 0.5 * run(SEIR).incidence.max()
    m = build_model("seir", behaviour=True, seasonality=True)
    assert basic_reproduction_number(m, m.complete({})) == pytest.approx(2.5, rel=1e-6)


def test_mosquito_model_r0_is_the_ross_macdonald_square_root():
    m = get_model("vector_seir")
    p = m.defaults
    mu, n = 1 / p["mosquito_lifespan"], p["extrinsic_incubation"]
    classic = (p["mosquitoes_per_person"] * p["biting_rate"] ** 2 * p["bite_to_person"]
               * p["bite_to_mosquito"] * p["infectious_period"] * (1 / n) / (1 / n + mu) / mu)
    assert basic_reproduction_number(m, p) == pytest.approx(np.sqrt(classic), rel=1e-6)
    tr = run(m, p, np.arange(366))
    assert np.allclose(people(m, tr), 1e5) and tr.cumulative_infections[-1] > 1000
    with pytest.raises(ValueError, match="cannot be split"):
        build_model("vector_seir", ages=("USA", 2025, "All"))


def test_random_runs_of_a_structured_model_follow_the_equations():
    m = build_model("seir", 2, 2, hospitals=True)
    p = m.complete({})
    x0 = m.initial_state(20_000, 400, p)
    ode = simulate(m, p, x0, np.arange(31))
    mc = chain_binomial(m, p, x0, np.arange(31), runs=200, seed=2, dt=0.05)
    assert mc.cumulative_infections[-1].mean() == pytest.approx(ode.cumulative_infections[-1],
                                                                rel=0.04)
    assert mc.counts["admissions"][-1].mean() == pytest.approx(ode.counts["admissions"][-1],
                                                               rel=0.1)


def test_bad_structures_are_refused():
    with pytest.raises(ValueError, match="has no recovery"):
        build_model("sis", hospitals=True)
    with pytest.raises(ValueError, match="no latent"):
        build_model("sir", latent_stages=3)
    with pytest.raises(ValueError, match="add up to 1"):
        stratified(SEIR, [("A", "a"), ("B", "b")], [1, 1], "travel", [[0.5, 0.4], [0, 1]])


def test_api_builds_and_runs_structured_models(client):
    opts = client.get("/api/structure").json()
    assert "All" in opts["surveys"] and opts["contact_source"]["license"] == "CC BY-NC 4.0"
    q = {"model": "seir", "structure": {"latent_stages": 2, "hospitals": True,
                                        "ages": {"country": "ITA", "survey": "Italy"}}}
    preview = client.post("/api/structure", json=q).json()
    assert preview["compartments"] == ["S", "E", "I", "H", "C", "R", "D"]
    assert preview["analysis"]["r0"] == pytest.approx(2.5, rel=1e-5)
    r = client.post("/api/run/simulate", json={**q, "days": 100}).json()["result"]
    assert len(r["by_group"]) == 8 and r["hospital"]["admissions"] > 0
    regions = {"regions": [{"name": "A", "share": 2}, {"name": "B", "share": 1}]}
    r = client.post("/api/run/simulate", json={"model": "sir", "structure": regions,
                                               "days": 60}).json()["result"]
    assert [g["label"] for g in r["by_group"]] == ["A", "B"]
    bad = client.post("/api/run/simulate", json={"structure": {"regions": [{"name": "A",
                                                                             "share": 1}]}})
    assert bad.status_code == 422


def test_cities_in_the_person_model_are_linked_only_by_commuting():
    from epiloom.models import agents as ag
    from epiloom.models.population import make_population

    alone = make_population(30_000, "USA", 2025, seed=2, cities=[1, 1], commuting=0.0)
    r = ag.run_agents(alone, days=150, seed=1, initial_infections=30, seed_city=0)
    assert r.by_city[:, 1].sum() == 0 < r.by_city[:, 0].sum()
    linked = make_population(30_000, "USA", 2025, seed=2, cities=[1, 1], commuting=0.05)
    r = ag.run_agents(linked, days=200, seed=1, initial_infections=30, seed_city=0)
    assert r.by_city[:, 1].sum() > 1000
    assert np.argmax(r.by_city[:, 0]) < np.argmax(r.by_city[:, 1])
    # Homes and neighbourhoods never cross a city boundary; commuters' workplaces are elsewhere.
    for k in range(0, linked.neighbourhood.max() + 1, 7):
        assert len(set(linked.city[linked.neighbourhood == k])) == 1
    assert ((linked.work_city != linked.city) & (linked.workplace >= 0)).any()


def test_one_city_population_is_unchanged_by_the_city_code():
    from epiloom.models.population import make_population

    a = make_population(5000, "GBR", 2025, seed=4)
    assert a.city_names == () and np.all(a.city == 0) and a.describe()["cities"] == []


def test_measures_can_apply_to_one_city_only():
    from epiloom.models import agents as ag
    from epiloom.models.population import make_population

    pop = make_population(40_000, "USA", 2025, seed=3, cities=[1, 1], commuting=0.0)
    hard = {"workplace": 0.9, "neighbourhood": 0.9, "classroom": 0.9}
    free = ag.run_agents(pop, days=120, seed=5, initial_infections=40)
    local = ag.run_agents(pop, days=120, seed=5, initial_infections=40,
                          policies=(ag.Policy(0, 120, (), hard, 0.0, 1.0, (0,)),))
    assert local.by_city[:, 0].sum() < 0.5 * free.by_city[:, 0].sum()
    assert local.by_city[:, 1].sum() > 0.7 * free.by_city[:, 1].sum()
    with pytest.raises(ValueError, match="not there"):
        ag.run_agents(pop, days=5, policies=(ag.Policy(0, 5, cities=(3,)),))


def test_behaviour_in_the_person_model_flattens_the_peak():
    from epiloom.models import agents as ag
    from epiloom.models.population import make_population

    pop = make_population(30_000, "USA", 2025, seed=1)
    a = ag.run_agents(pop, days=150, seed=2, initial_infections=30)
    b = ag.run_agents(pop, days=150, seed=2, initial_infections=30, behaviour_threshold=0.005)
    assert b.infections.max() < 0.5 * a.infections.max()


def test_country_model_can_split_countries_into_cities():
    from epiloom.models import world as w

    disease = {"r0": 2.5, "latent_period": 3, "infectious_period": 5, "immunity_years": 2,
               "fatality_by_age": np.full(21, 0.005)}
    only = ["BRA", "ARG", "CHL"]
    plain = w.run_world(disease, days=150, only=only, seed_country="BRA")
    none = w.run_world(disease, days=150, only=only, seed_country="BRA", split=[])
    assert np.array_equal(plain.infections, none.infections) and plain.places == []
    cut = w.run_world(disease, days=300, only=only, seed_country="BRA", split=["BRA"],
                      domestic_travel=0.0)
    rest = [p for p in cut.places if p["name"].startswith("Rest of")][0]
    assert len(cut.places) == 6 and rest["infections"].sum() == 0
    linked = w.run_world(disease, days=300, only=only, seed_country="BRA", split=["BRA"],
                         domestic_travel=0.001)
    rest = [p for p in linked.places if p["name"].startswith("Rest of")][0]
    sao = linked.places[0]
    assert rest["infections"].sum() > 0 and rest["peak_day"] > sao["peak_day"]
    assert linked.infections_by_country.shape[1] == plain.infections_by_country.shape[1] == 3


def test_vector_borne_diseases_are_not_called_respiratory():
    from epiloom.diseases import get_disease

    for key in ("dengue", "zika", "malaria", "chikungunya", "yellow_fever", "west_nile"):
        d = get_disease(key)
        assert d.route == "vector" and not d.person_to_person
