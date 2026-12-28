import numpy as np
import pytest
from scipy.stats import nbinom, norm

from epiloom.data import get_dataset
from epiloom.models import get_model
from epiloom.stats import FitProblem, Free, fit, importance_sample, profile, sample
from epiloom.stats.mcmc import effective_size, split_rhat
from epiloom.stats.metrics import LEVELS, interval_coverage, wis
from epiloom.stats.rt import estimate_rt, serial_interval


def flu(**kw):
    d = get_dataset("flu_school_1978")
    return FitProblem(get_model("sir"), d.counts, 1, "prevalence",
                      [Free("beta", 0.05, 10), Free("infectious_period", 0.5, 20),
                       Free("initial_infected", 0.05, 20)], {"population": 763}, **kw)


def test_likelihood_matches_scipy():
    p = flu()
    th = np.log([1.7, 2.2, 1.0, 5.0])
    mu = p.predict(th)
    assert p.log_likelihood(th) == pytest.approx(nbinom.logpmf(p.counts, 5, 5 / (5 + mu)).sum())


def test_batched_likelihood_matches_single():
    p = flu()
    th = np.log(np.array([[1.7, 2.2, 1.0, 5.0], [1.2, 3.0, 2.0, 50.0]])).T
    assert np.allclose(p.log_likelihood(th), [p.log_likelihood(th[:, i]) for i in range(2)])


def test_fitting_step_is_accurate_enough():
    a, b = flu(), flu(dt=0.02)
    th = np.log([1.88, 1.91, 1.79, 18.0])
    assert np.allclose(a.predict(th), b.predict(th), rtol=2e-3)


def test_ebola_matches_published_estimate():
    """Chowell et al. (2004) report R0 = 1.83 (SD 0.06) for Kikwit with these periods."""
    d = get_dataset("ebola_kikwit_1995")
    p = FitProblem(get_model("seir"), d.counts, 7, "incidence",
                   [Free("beta", 0.02, 5), Free("initial_infected", 0.05, 200),
                    Free("control_reduction", 0, 1)],
                   {"population": d.population, "infectious_period": 5.61, "latent_period": 5.3},
                   control_day=d.control_day)
    assert fit(p, starts=3).r0 == pytest.approx(1.83, abs=0.12)


def test_fit_recovers_known_parameters():
    free = [Free("beta", 0.1, 3), Free("infectious_period", 1, 20), Free("initial_infected", 0.5, 100)]
    p = FitProblem(get_model("sir"), np.ones(60), 1, "incidence", free, {"population": 50_000})
    truth = np.log([0.5, 5.0, 10.0, 200.0])
    p.counts = p.draw_counts(p.predict(truth), truth, np.random.default_rng(1))
    f = fit(p)
    assert f.estimates["beta"] == pytest.approx(0.5, rel=0.05)
    assert f.estimates["infectious_period"] == pytest.approx(5, rel=0.08)
    pr = profile(f, "beta")
    assert pr["low"] < 0.5 < pr["high"]


def test_unidentifiable_quantity_has_no_limit():
    """Early growth cannot separate population size from anything else."""
    y = np.round(5 * np.exp(0.2 * np.arange(12)))
    p = FitProblem(get_model("sir"), y, 1, "incidence",
                   [Free("beta", 0.05, 3), Free("population", 1e3, 1e8),
                    Free("initial_infected", 1, 200)], {"infectious_period": 5})
    assert profile(fit(p), "population")["high"] is None


def test_samplers_agree():
    p = flu()
    post = sample(p, fit(p).theta, seed=1)
    assert post.converged
    draws, ess = importance_sample(p, draws=4000, particles=4000)
    assert ess > 300
    a, b = np.median(post.flat, axis=1), np.median(draws, axis=1)
    assert np.all(np.abs(a - b) < 0.25 * post.flat.std(axis=1))


def test_missing_counts_are_skipped():
    p, q = flu(), flu()
    q.counts = q.counts.copy()
    q.counts[5] = np.nan
    th = np.log([1.7, 2.2, 1.0, 5.0])
    one = nbinom.logpmf(p.counts[5], 5, 5 / (5 + p.predict(th)[5]))
    assert q.log_likelihood(th) == pytest.approx(p.log_likelihood(th) - one)


def test_problem_checks_its_inputs():
    m = get_model("sir")
    ok = [Free("beta", 0.1, 1), Free("initial_infected", 1, 10)]
    for free, fixed, kw in [
        (ok, {}, {}),  # no population
        (ok, {"population": 100, "beta": 1}, {}),
        (ok + [Free("nonsense", 0, 1)], {"population": 100}, {}),
        (ok + [Free("control_reduction", 0, 1)], {"population": 100}, {}),
    ]:
        with pytest.raises(ValueError):
            FitProblem(m, [1, 2, 3, 4, 5], 1, "incidence", free, fixed, **kw)


def test_convergence_diagnostics():
    rng = np.random.default_rng(0)
    x = rng.standard_normal((8, 2000))
    assert split_rhat(x) < 1.01
    assert effective_size(x) == pytest.approx(16_000, rel=0.15)
    assert split_rhat(x + np.arange(8)[:, None]) > 1.5
    e = np.zeros((8, 5000))
    for t in range(1, 5000):
        e[:, t] = 0.9 * e[:, t - 1] + rng.standard_normal(8)
    assert effective_size(e) == pytest.approx(40_000 * 0.1 / 1.9, rel=0.25)


def test_wis_is_proper_and_reduces_to_absolute_error():
    assert wis(7.0, np.full(23, 3.0)) == pytest.approx(4)
    y = np.random.default_rng(1).standard_normal(20_000)

    def s(sd, mean=0.0):
        return wis(y, np.tile(norm.ppf(LEVELS, mean, sd), (len(y), 1))).mean()

    assert s(1) < min(s(0.5), s(2), s(1, 0.5))
    q = np.tile(norm.ppf(LEVELS), (len(y), 1))
    assert interval_coverage(y, q, 0.95).mean() == pytest.approx(0.95, abs=0.01)


def test_rt_recovers_a_constant_r():
    w = serial_interval(5, 2, 60)
    y = np.zeros(60)
    y[0] = 100
    for t in range(1, 60):
        y[t] = 1.3 * np.dot(y[:t][::-1], w[1:t + 1])
    r = estimate_rt(y, 5, 2)
    assert np.allclose(r["mean"][-20:], 1.3, atol=0.02)
    assert w.sum() == pytest.approx(1) and w[0] == 0


def test_autoregressive_likelihood_widens_intervals_when_errors_persist():
    """Counts whose departures from the model persist give overconfident fits under the plain
    negative binomial; the Markov regression likelihood (Zeger and Qaqish 1988) finds the
    persistence and widens the interval."""
    from epiloom.models import get_model
    from epiloom.stats import FitProblem, Free, fit, profile

    m = get_model("sir")
    truth = FitProblem(m, np.ones(40), 1, "incidence",
                       [Free("beta", 0.1, 2)], {"infectious_period": 5, "population": 5e4,
                                                "initial_infected": 5, "dispersion": 50})
    mu = truth.predict(np.log([0.5]))
    rng = np.random.default_rng(4)
    noise = np.zeros(40)
    for t in range(1, 40):
        noise[t] = 0.8 * noise[t - 1] + rng.normal(0, 0.25)
    y = rng.poisson(mu * np.exp(noise)).astype(float)
    free = [Free("beta", 0.1, 2), Free("initial_infected", 0.5, 100)]
    fixed = {"infectious_period": 5, "population": 5e4}
    plain = fit(FitProblem(m, y, 1, "incidence", free, fixed), seed=1)
    ar = fit(FitProblem(m, y, 1, "incidence", free, fixed, likelihood="negbin_ar"), seed=1)
    assert ar.estimates["autocorrelation"] > 0.3
    a, b = profile(plain, "beta"), profile(ar, "beta")
    assert (b["high"] - b["low"]) > 1.3 * (a["high"] - a["low"])


def test_negative_binomial_growth_interval_and_measured_coverage():
    from epiloom.epi.growth import fit_growth, growth_coverage

    rng = np.random.default_rng(3)
    y = rng.poisson(rng.gamma(5, 30 * np.exp(0.07 * np.arange(25)) / 5))
    q, nb = fit_growth(y), fit_growth(y, method="negbin")
    assert nb["method"] == "negbin" and nb["ci"][0] < nb["growth_rate"] < nb["ci"][1]
    assert abs(q["growth_rate"] - nb["growth_rate"]) < 0.02
    for method in ("quasi", "negbin"):
        c = growth_coverage(method, dispersion=3, runs=150, seed=5)
        assert 0.88 <= c["coverage"] <= 0.99
