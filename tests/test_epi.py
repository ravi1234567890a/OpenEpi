"""The epidemiologist's tools, checked against published results and known truths."""

import math

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from epiloom.epi import growth, linelist, samplesize, screening, standardize, surveillance, tables

# R's UCBAdmissions: admitted/rejected by sex in six departments, as (a, b, c, d) = men admitted,
# men rejected, women admitted, women rejected.
BERKELEY = [[512, 313, 89, 19], [353, 207, 17, 8], [120, 205, 202, 391], [138, 279, 131, 244],
            [53, 138, 94, 299], [22, 351, 24, 317]]


def test_mantel_haenszel_matches_r():
    r = tables.mantel_haenszel(BERKELEY)
    assert r["odds_ratio"]["estimate"] == pytest.approx(0.9046968, abs=1e-6)
    assert r["odds_ratio"]["low"] == pytest.approx(0.7719074, abs=1e-6)
    assert r["odds_ratio"]["high"] == pytest.approx(1.0603298, abs=1e-6)
    assert r["test_of_association"]["statistic"] == pytest.approx(1.5246, abs=1e-3)
    assert r["test_of_homogeneity"]["p"] == pytest.approx(0.0021, abs=2e-4)
    assert r["percent_change_crude_to_adjusted"] > 50  # the confounding is flagged


def test_oswego_outbreak_points_to_vanilla_ice_cream():
    df, meta = linelist.builtin("oswego_1940")
    assert len(df) == 75
    out = linelist.analyse(df, {"case": "ill", "positive": "Yes", "onset": "onset", "age": "age",
                                "sex": "sex", "exposures": meta["exposures"],
                                "exposure_time": "supper_time"})
    assert out["summary"]["cases"] == 46
    top = out["exposures"][0]
    assert top["exposure"] == "vanilla_ice_cream"
    assert top["cells"] == {"a": 43, "b": 11, "c": 3, "d": 18}  # the figures in the CDC case study
    assert top["risk_ratio"]["estimate"] == pytest.approx(5.574, abs=1e-3)
    assert out["suspect"]["exposure"] == "vanilla_ice_cream"
    assert sum(out["curve"]["total"]) == 46
    assert out["incubation"]["median"] == pytest.approx(4.0)


def test_stratified_analysis_separates_exposures_that_travel_together():
    df, _ = linelist.builtin("oswego_1940")
    r = linelist.stratified(df, "ill", "chocolate_ice_cream", "vanilla_ice_cream", "Yes")
    # Chocolate looks protective crudely only because it mostly went with vanilla; within
    # vanilla-exposure strata the association is far weaker.
    assert r["odds_ratio"]["estimate"] != pytest.approx(r["crude"]["odds_ratio"], rel=0.05)


def test_two_by_two_basic_numbers():
    t = tables.two_by_two(43, 11, 3, 18)
    assert t["risk"]["exposed"] == pytest.approx(43 / 54)
    assert t["risk_ratio"]["estimate"] == pytest.approx((43 / 54) / (3 / 21))
    assert t["tests"]["fisher_exact_p"] < 1e-6
    assert tables.vaccine_effectiveness(5, 95, 20, 80)["effectiveness"]["estimate"] == pytest.approx(0.75)


def test_growth_rate_and_r_recover_seir_truth():
    r0, lat, inf, n = 2.5, 3.0, 4.0, 1e7

    def f(t, y):
        s, e, i, c = y
        new = r0 / inf * s * i / n
        return [-new, new - e / lat, e / lat - i / inf, new]

    sol = solve_ivp(f, [0, 70], [n - 100, 0, 100, 0], t_eval=np.arange(71), rtol=1e-10, atol=1e-8)
    g = growth.fit_growth(np.diff(sol.y[3]), 25, 40)
    assert growth.r_from_growth_seir(g["growth_rate"], lat, inf) == pytest.approx(r0, rel=0.03)
    assert g["direction"] == "growing"


def test_growth_intervals_cover_overdispersed_counts():
    rng = np.random.default_rng(5)
    hits = 0
    for _ in range(200):
        mu = 40 * np.exp(0.07 * np.arange(21))
        y = rng.negative_binomial(10, 10 / (10 + mu))
        lo, hi = growth.fit_growth(y)["ci"]
        hits += lo <= 0.07 <= hi
    assert hits / 200 > 0.86  # quasi-Poisson intervals are a little narrow for very noisy counts


def test_delay_fit_recovers_lognormal():
    x = np.random.default_rng(1).lognormal(math.log(5), 0.4, 500)
    f = growth.fit_delay(x, "all", width=0.0, bootstrap=0)
    assert f["best"] == "lognormal"
    assert f["families"]["lognormal"]["mean"] == pytest.approx(x.mean(), rel=0.02)


def test_delay_fit_handles_whole_day_rounding():
    x = np.random.default_rng(2).lognormal(math.log(5), 0.4, 500)
    f = growth.fit_delay(np.floor(x) + 0.5, "lognormal", width=1.0, bootstrap=30)
    lo, hi = f["families"]["lognormal"]["ci"]["mean"]
    assert lo < x.mean() < hi


def test_direct_standardisation_removes_age_structure():
    rate = np.array([1, 2, 5, 20, 80, 300, 900]) * 1e-5
    w = [12000, 10000, 9000, 9000, 8000, 8000, 10000]
    young, old = np.array([40, 25, 15, 10, 6, 3, 1]) * 1e4, np.array([10, 10, 15, 20, 20, 15, 10]) * 1e4
    r = standardize.compare_direct(np.round(rate * young), young, np.round(rate * old), old, w)
    assert r["crude_ratio"] < 0.3                     # crude rates mislead
    assert r["rate_ratio"]["estimate"] == pytest.approx(1.0, abs=0.02)  # standardised rates agree


def test_standardised_rate_interval_covers():
    rng = np.random.default_rng(3)
    rate = np.array([1, 2, 5, 20, 80, 300, 900]) * 1e-5
    pop = np.array([10, 10, 15, 20, 20, 15, 10]) * 1e4
    w = np.array([12000, 10000, 9000, 9000, 8000, 8000, 10000])
    truth = float((w / w.sum() * rate).sum() * 1e5)
    hits = 0
    for _ in range(600):
        c = standardize.direct(rng.poisson(rate * pop), pop, w)["ci"]
        hits += c[0] <= truth <= c[1]
    assert 0.92 < hits / 600 < 0.98


def test_standardisation_errors_are_readable():
    with pytest.raises(ValueError, match="age groups"):
        standardize.direct([1, 2, 3], [10, 10, 10], [1, 2])
    with pytest.raises(ValueError, match="positive population"):
        standardize.direct([1, 2], [10, 0], [1, 1])


def test_screening_and_prevalence():
    e = screening.evaluate(90, 40, 10, 860)
    assert e["sensitivity"]["estimate"] == pytest.approx(0.9)
    assert e["ppv"]["estimate"] == pytest.approx(90 / 130)
    assert e["lr_positive"]["estimate"] == pytest.approx(0.9 / (40 / 900))
    pv = screening.predictive_values(0.9, 0.95, 0.01)
    assert pv["ppv"] == pytest.approx(0.009 / (0.009 + 0.0495))
    assert screening.rogan_gladen(0.1, 0.9, 0.95)["true_prevalence"] == pytest.approx(0.05 / 0.85)
    with pytest.raises(ValueError, match="no better than chance"):
        screening.rogan_gladen(0.1, 0.5, 0.4)


def test_sample_sizes_match_references():
    assert samplesize.survey_proportion(0.5, 0.05)["n"] == 385
    assert samplesize.compare_proportions(0.5, 0.75, 0.9)["exact_group1"] == pytest.approx(76.7, abs=0.1)
    assert samplesize.final_size(2.5) == pytest.approx(0.8926, abs=1e-4)
    assert samplesize.herd_immunity(3, 0.9)["coverage_needed"] == pytest.approx(2 / 3 / 0.9)
    with pytest.raises(ValueError):
        samplesize.compare_proportions(0.5, 0.5)


def test_surveillance_detects_a_clear_outbreak_and_rarely_cries_wolf():
    rng = np.random.default_rng(4)
    y = rng.poisson(20, 80).astype(float)
    y[70:73] += [40, 80, 60]
    assert any(i >= 70 for i in surveillance.detect(y, "ears_c2")["alarms"])
    quiet = surveillance.evaluate("ears_c2", outbreak_size=0.001, trials=100, dispersion=0.0)
    assert quiet["false_alarm_rate"] < 0.05  # EARS thresholds are loose with a 7-day baseline
    c3 = surveillance.evaluate("ears_c3", trials=100)
    assert c3["sensitivity"] > surveillance.evaluate("ears_c1", trials=100)["sensitivity"]


def test_reading_pasted_data():
    df = linelist.read_csv("id;ill;onset\n1;Y;2020-01-02\n2;N;\n3;Y;2020-01-03\n")
    assert list(df.columns) == ["id", "ill", "onset"]
    prof = {p["name"]: p["kind"] for p in linelist.profile(df)}
    assert prof["ill"] == "binary" and prof["onset"] == "date"
    with pytest.raises(ValueError, match="cannot read as yes or no"):
        linelist.as_binary(df["id"].replace({"1": "maybe"}), None, "x")
    with pytest.raises(ValueError, match="empty"):
        linelist.read_csv("  ")


def test_quasi_poisson_regression_matches_maximum_likelihood():
    from scipy.optimize import minimize

    from epiloom.epi.surveillance import _quasipoisson

    rng = np.random.default_rng(0)
    x = np.arange(40.0)
    y = rng.poisson(np.exp(2 + 0.03 * x)).astype(float)
    X = np.column_stack([np.ones(40), x])
    beta, *_ = _quasipoisson(X, y, np.ones(40))
    best = minimize(lambda b: -np.sum(y * (X @ b) - np.exp(X @ b)), [1, 0], method="BFGS").x
    assert np.allclose(beta, best, atol=1e-4)


def test_published_farrington_algorithm_finds_outbreaks_with_few_false_alarms():
    from epiloom.epi.surveillance import evaluate, farrington_1996

    rng = np.random.default_rng(1)
    y = rng.poisson(20 * (1 + 0.3 * np.cos(2 * np.pi * np.arange(330) / 52)))
    y[320] += 60
    r = farrington_1996(y)
    assert r["alarm"][320] and not any(r["alarm"][:264])
    assert sum(r["alarm"][264:320]) <= 5
    e = evaluate("farrington_1996", n=52 * 6, trials=40, dispersion=0.0, alpha=0.02)
    assert e["sensitivity"] > 0.8 and e["false_alarm_rate"] < 0.03
