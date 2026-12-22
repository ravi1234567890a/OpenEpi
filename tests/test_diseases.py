import numpy as np
import pytest

from epiloom.diseases import get_disease, list_diseases
from epiloom.diseases.catalog import FIELDS

NEEDED = ("r0", "latent_period", "infectious_period", "incubation_period", "cfr",
          "asymptomatic_fraction", "dispersion_k")


def test_every_disease_can_drive_a_simulation():
    diseases = list_diseases()
    assert len(diseases) >= 40
    for d in diseases:
        for field in NEEDED:
            p = d.parameters[field]
            low, high, _ = FIELDS[field]
            assert p["value"] is not None, f"{d.key}.{field}"
            assert low <= p["value"] <= high, f"{d.key}.{field} = {p['value']}"
            assert p["source"] and p["evidence"] in (
                "systematic review", "published study", "curated", "assumption")
        assert d.route in ("respiratory", "contact", "faecal_oral", "vector", "sexual", "animal")
        assert d.name and d.route_description


def test_published_values_are_in_the_expected_places():
    """A few values that can be checked against the literature by hand."""
    assert get_disease("measles").value("r0") == pytest.approx(15, abs=3)
    assert get_disease("influenza_seasonal").value("r0") == pytest.approx(1.28, abs=0.1)
    assert get_disease("ebola").value("r0") == pytest.approx(1.8, abs=0.5)
    assert get_disease("smallpox").value("cfr") == pytest.approx(0.3, abs=0.1)
    # Levin et al. 2020: 0.4% at 55, 4.6% at 75, 15% at 85.
    covid = get_disease("covid_ancestral").age_fatality([55, 75, 85])
    assert covid == pytest.approx([0.004, 0.046, 0.153], rel=0.1)


def test_age_curve_is_used_only_where_there_is_one():
    flat = get_disease("measles").age_fatality([5, 80])
    assert flat[0] == flat[1] == pytest.approx(get_disease("measles").value("cfr"))
    rising = get_disease("covid_ancestral").age_fatality(np.arange(0, 100, 10))
    assert np.all(np.diff(rising) > 0) and rising.max() <= 1


def test_unknown_disease_is_refused():
    with pytest.raises(ValueError, match="Unknown disease"):
        get_disease("not_a_disease")
