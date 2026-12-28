from pathlib import Path

import numpy as np
import pytest

from epiloom.diseases import get_disease, list_diseases
from epiloom.diseases.catalog import FIELDS, assumption_report, evidence_counts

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
    # Checked against the papers; see docs/VALUE_CHECKS.md.
    assert get_disease("covid_ancestral").value("r0") == pytest.approx(2.79, abs=0.05)
    assert get_disease("covid_omicron").value("incubation_period") == pytest.approx(3.42)
    assert get_disease("smallpox").parameters["r0"]["high"] == 6.0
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


def test_assumption_list_is_up_to_date():
    """docs/ASSUMPTIONS.md is what the README points to; it must match the catalogue."""
    doc = Path(__file__).resolve().parents[1] / "docs/ASSUMPTIONS.md"
    assert doc.read_text() == assumption_report(), "run python scripts/list_assumptions.py"


def test_readme_states_the_real_evidence_counts():
    counts = evidence_counts()["total"]
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text()
    total = sum(counts.values())
    assert f"{total} values" in readme
    assert f"{counts['assumption']} ({100 * counts['assumption'] / total:.0f}%)" in readme
    # No R0 comes from a single published study, as the README says.
    r0 = {d.parameters["r0"]["evidence"] for d in list_diseases()}
    assert "published study" not in r0


def test_every_r0_and_incubation_value_has_a_check_status():
    import importlib.util
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("value_checks", root / "scripts/value_checks.py")
    vc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vc)
    doc = (root / "docs/VALUE_CHECKS.md").read_text()
    assert doc == vc.report(), "run python scripts/value_checks.py"
    for key, field in vc.CHECKED:
        assert field in get_disease(key).parameters
    rows = [line for line in doc.splitlines() if "| R0 |" in line or "| Incubation (days) |" in line]
    assert len(rows) == 2 * len(list_diseases())


def test_catalogue_rejects_entries_without_sources():
    import copy
    import json

    from epiloom.diseases.catalog import FILE, problems

    entries = json.loads(FILE.read_text())["diseases"]
    assert all(problems(e) == [] for e in entries)
    bad = copy.deepcopy(entries[0])
    bad["parameters"]["r0"]["source"] = ""
    assert any("has no source" in p for p in problems(bad))
    bad = copy.deepcopy(entries[0])
    bad["parameters"]["r0"]["evidence"] = "a friend told me"
    assert any("evidence must be" in p for p in problems(bad))
    bad = copy.deepcopy(entries[0])
    bad["parameters"]["r0"].update(value=9.0, low=1.0, high=2.0)
    assert any("outside its own range" in p for p in problems(bad))
    bad = copy.deepcopy(entries[0])
    del bad["parameters"]["infectious_period"]
    assert any("'infectious_period' is missing" in p for p in problems(bad))
    bad = copy.deepcopy(entries[0])
    bad["parameters"]["r0"]["source"] = "No value for this was found in the sources above."
    bad["parameters"]["r0"]["evidence"] = "curated"
    assert any("not marked as an assumption" in p for p in problems(bad))


def test_every_value_has_a_check_status():
    from epiloom.diseases import list_diseases

    seen = set()
    for d in list_diseases():
        for field, c in d.checks().items():
            seen.add(c["status"])
            if d.parameters[field]["evidence"] == "assumption":
                assert c["status"] == "assumption"
    assert seen == {"checked", "database", "assumption", "unverified"}
