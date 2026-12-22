import numpy as np
import pytest

from epiloom.data.world import countries, country, travel_matrix
from epiloom.models.population import contact_matrix, make_population


def test_population_matches_the_country_it_is_built_from():
    for code, year in (("USA", 2025), ("IND", 2040), ("JPN", 2060), ("NGA", 2080)):
        pop = make_population(100_000, code, year, seed=1)
        info = country(code)
        shares = info["age_shares"](year)
        got = np.bincount(np.minimum(pop.age // 5, 20), minlength=21) / len(pop)
        assert np.abs(got - shares).max() < 0.01
        assert pop.describe()["mean_household_size"] == pytest.approx(info["household_size"],
                                                                      rel=0.05)


def test_everyone_has_a_home_and_the_right_groups():
    pop = make_population(50_000, "USA", 2025, seed=2)
    assert np.all(pop.household >= 0)
    assert np.all(pop.classroom[(pop.age < 5) | (pop.age >= 19)] == -1)
    at_school = pop.classroom >= 0
    assert at_school.sum() > 0
    assert np.all((pop.age[at_school] >= 5) & (pop.age[at_school] < 19))
    assert np.all(pop.workplace[pop.age >= 66] == -1)
    # Classes hold one age group each.
    for c in np.unique(pop.classroom[at_school])[:50]:
        assert len(np.unique(pop.age[pop.classroom == c])) == 1


def test_households_mix_ages():
    pop = make_population(100_000, "USA", 2025, seed=3)
    with_children = np.unique(pop.household[pop.age < 15])
    sizes = np.bincount(pop.household)
    bigger = with_children[sizes[with_children] > 1]
    adults = np.isin(pop.household, bigger) & (pop.age >= 20)
    assert adults.sum() > 0.5 * len(bigger), "most homes with children should hold an adult"


def test_contacts_are_symmetric_in_total():
    pop = make_population(60_000, "USA", 2025, seed=4)
    sizes = np.bincount(np.minimum(pop.age // 5, 15), minlength=16)
    for setting in ("household", "classroom", "workplace", "neighbourhood"):
        m = contact_matrix(pop, setting)
        total = m * sizes[:, None]
        assert np.allclose(total, total.T, rtol=1e-6, atol=1e-6)
    home = contact_matrix(pop, "household").sum(axis=1).mean()
    assert 1 < home < 6


def test_country_projections_and_travel():
    us = country("USA")
    assert us["population_in"](2025) == pytest.approx(3.4e8, rel=0.1)
    assert us["population_in"](2050) > us["population_in"](2025) * 0.9
    assert len(countries()) > 180
    codes = ["USA", "CAN", "MEX", "JPN"]
    m = travel_matrix(codes)
    assert np.allclose(m.sum(axis=1), 1, atol=1e-9)
    assert m[0, 1] > 0 and m[0, 0] == 0
    with pytest.raises(ValueError, match="Unknown country"):
        country("XXX")
