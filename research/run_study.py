"""Runs the study described in PROTOCOL.md and writes results.json.

    pip install -e ".[ml]" && python research/run_study.py
"""

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from epiloom.data import covid_places, covid_weekly, get_dataset
from epiloom.experiments.run import environment, to_json
from epiloom.forecast.methods import ensemble, forecast
from epiloom.models import get_model
from epiloom.models.analysis import basic_reproduction_number
from epiloom.stats import FitProblem, Free, fit, profile, sample
from epiloom.stats.metrics import interval_coverage, wis

HERE = Path(__file__).parent
SEED, H = 2026, 4
TRAIN_END, VAL_END = pd.Timestamp("2021-04-03"), pd.Timestamp("2021-07-03")
TEST_END = pd.Timestamp("2022-12-31")
SIMPLE = ["persistence", "trend", "sir", "seir"]
#: Added after the first run (see PROTOCOL.md); never part of the ensemble.
RATIO = "persistence_ratio"


def countries():
    d, places = covid_weekly(), covid_places()["places"]
    test = d[(d.index > VAL_END) & (d.index <= TEST_END)]
    bad = (test <= 0).mean()
    return [c for c in d if places[c]["population"] >= 1e6 and bad[c] <= 0.10]


def series(c):
    s = covid_weekly()[c].astype(float)
    return s.where(s >= 0).to_numpy(), covid_places()["places"][c]["population"]


def simple_forecasts(job):
    k, c, origins = job
    y, pop = series(c)
    return c, {o: {m: forecast(m, y[:o], H, seed=SEED + 1000 * k + o, population=pop)
                   for m in (*SIMPLE, RATIO)} for o in origins}


def train_network():
    from epiloom.forecast.neural import NeuralForecaster, windows
    d, places = covid_weekly(), covid_places()["places"]
    a, b = d.index.get_indexer([TRAIN_END, VAL_END]) + 1
    sets = [[], []]
    for c in d:
        if places[c]["population"] >= 1e6:
            y, pop = series(c)
            sets[0] += windows(y, pop, H, 0, a)
            # Validation targets start after the training period ends.
            sets[1] += windows(y, pop, H, a, b)
    (x, t), (xv, tv) = (map(np.array, zip(*s)) for s in sets)
    print(f"network: {len(x)} training and {len(xv)} validation windows", flush=True)
    return NeuralForecaster(H, seed=SEED).fit(x, t, xv, tv), len(x), len(xv)


def bootstrap(ratio, rng):
    lr = np.log(np.asarray(ratio))
    means = lr[rng.integers(0, len(lr), (2000, len(lr)))].mean(axis=1)
    return [float(np.exp(v)) for v in (lr.mean(), *np.quantile(means, [0.025, 0.975]))]


def forecasting():
    d = covid_weekly()
    names = countries()
    first = int(d.index.get_loc(VAL_END)) + 1
    last = int(d.index.get_loc(TEST_END)) + 1 - H
    origins = list(range(first, last + 1, 4))
    net, n_train, n_val = train_network()
    t0 = time.time()
    with ProcessPoolExecutor() as ex:
        done = dict(ex.map(simple_forecasts, [(k, c, origins) for k, c in enumerate(names)]))
    print(f"{len(names)} countries x {len(origins)} dates in {time.time() - t0:.0f}s", flush=True)
    rows, fallback, example = [], 0, {}
    for c in names:
        y, pop = series(c)
        for o in origins:
            q = done[c][o]
            nn = net.predict(y[:o], pop)
            fallback += nn is None
            q["neural"] = q["persistence"] if nn is None else nn
            q["ensemble"] = ensemble([q[m] for m in (*SIMPLE, "neural")])
            recent = y[max(0, o - 3):o]
            phase = ("rising" if recent[-1] > recent[0] else "falling") \
                if not np.isnan(recent[[0, -1]]).any() else "unclear"
            for m, z in q.items():
                for h in range(H):
                    v = y[o + h]
                    if not np.isnan(v):
                        rows.append((c, o, h + 1, phase, m, float(wis(np.log1p(v), np.log1p(z[h]))),
                                     float(wis(v, z[h])), bool(interval_coverage(v, z[h], 0.5)),
                                     bool(interval_coverage(v, z[h], 0.95))))
            if c == "Germany":
                example[o] = {m: z[:, [1, 11, -2]] for m, z in q.items()}
    r = pd.DataFrame(rows, columns=["country", "origin", "horizon", "phase", "method", "log_wis",
                                    "wis", "c50", "c95"])
    methods = [*SIMPLE, "neural", "ensemble"]
    rng = np.random.default_rng(SEED)

    def table(g, methods=methods, base="persistence"):
        m = g.pivot_table(index="country", columns="method", values="log_wis")
        n = g.pivot_table(index="country", columns="method", values="wis")
        out = []
        for k in methods:
            est, lo, hi = bootstrap((m[k] / m[base]).dropna(), rng)
            s = g[g.method == k]
            out.append({"method": k, "relative_wis": est, "low": lo, "high": hi,
                        "relative_wis_natural": bootstrap((n[k] / n[base]).dropna(), rng)[0],
                        "better_in": float((m[k] < m[base]).mean()),
                        "cover50": float(s.c50.mean()), "cover95": float(s.c95.mean()),
                        "forecasts": len(s)})
        return out

    ratio = r.pivot_table(index="country", columns="method", values="log_wis")
    ratio = ratio.div(ratio.persistence, axis=0)
    y, _ = series("Germany")
    fair = r.pivot_table(index=["country", "phase"], columns="method", values="log_wis")
    fair = fair.div(fair[RATIO], axis=0)
    phases = {p: {k: float(np.exp(np.log(fair.xs(p, level="phase")[k]).mean())) for k in methods}
              for p in ("rising", "falling")}
    return {
        "countries": len(names), "origins": len(origins), "forecasts_per_method": int(len(r) / 7),
        "first_origin": str(d.index[first - 1].date()), "last_target": str(TEST_END.date()),
        "overall": table(r),
        # Added after the first run: the same scores against a fairer baseline.
        "fairer_baseline": table(r, [RATIO, "persistence", *methods[1:]], RATIO),
        "by_horizon": {h: table(g) for h, g in r.groupby("horizon")},
        "by_phase": {p: table(g) for p, g in r.groupby("phase") if p != "unclear"},
        "fairer_by_phase": phases,
        "by_country": {k: ratio[k].to_dict() for k in methods if k != "persistence"},
        "neural": {"training_windows": n_train, "validation_windows": n_val,
                   "fallbacks": int(fallback), "members": net.history},
        "example": {"country": "Germany", "weeks": [str(x.date()) for x in d.index],
                    "observed": y, "forecasts": example},
    }


def structure():
    wide = {"beta": Free("beta", 0.02, 5), "initial_infected": Free("initial_infected", 0.05, 200)}
    cases = {
        # The recovery period is estimated only for daily data, which can resolve it. The Ebola
        # periods are those used by Chowell et al. (2004) for the same outbreak.
        "flu_school_1978": ({"infectious_period": Free("infectious_period", 0.5, 20)}, {},
                            Free("latent_period", 0.2, 10)),
        "measles_hagelloch_1861": ({"infectious_period": Free("infectious_period", 0.5, 20)}, {},
                                   Free("latent_period", 0.2, 21)),
        "ebola_kikwit_1995": ({"control_reduction": Free("control_reduction", 0, 1)},
                              {"infectious_period": 5.61}, 5.3),
        "zika_yap_2007": ({"reporting": Free("reporting", 0.005, 1)}, {"infectious_period": 5.0}, 10.0),
    }
    out = []
    for key, (extra, fixed, latent) in cases.items():
        ds = get_dataset(key)
        row = {"dataset": key, "name": ds.name, "observations": len(ds.counts), "models": []}
        for mk in ("sir", "seir"):
            free = [*wide.values(), *extra.values()]
            fx = {"population": ds.population, **fixed}
            if mk == "seir":
                if isinstance(latent, Free):
                    free.append(latent)
                else:
                    fx["latent_period"] = latent
            model = get_model(mk)
            pr = FitProblem(model, ds.counts, ds.interval, ds.kind, free, fx,
                            control_day=ds.control_day)
            f = fit(pr, starts=8, seed=SEED)
            # Run until the chains agree, up to 24,000 steps each.
            iterations = 3000
            post = sample(pr, f.theta, iterations=iterations, seed=SEED)
            while not post.converged and iterations < 24_000:
                iterations *= 2
                post = sample(pr, f.theta, iterations=iterations, seed=SEED)
            pick = np.random.default_rng(SEED).integers(0, post.flat.shape[1], 2000)
            v = pr.natural(post.flat[:, pick])
            base = {k: x for k, x in fx.items() if k in model.defaults}
            r0 = [basic_reproduction_number(model, {**base, **{
                n: v[i, j] for i, n in enumerate(pr.names) if n in model.defaults}})
                for j in range(v.shape[1])]
            row["models"].append({
                "model": mk, "estimates": f.estimates, "r0_best": f.r0,
                "r0": np.quantile(r0, [0.025, 0.5, 0.975]), "aicc": f.aicc,
                "at_bounds": f.at_bounds, "converged": post.converged,
                "max_rhat": max(s["rhat"] for s in post.summary().values()),
                "fitted": pr.predict(f.theta)})
        row["dates"], row["observed"] = ds.dates, ds.counts
        row["delta_aicc_seir"] = row["models"][1]["aicc"] - row["models"][0]["aicc"]
        print(key, [(m["model"], np.round(m["r0"], 2), m["converged"], m["at_bounds"])
                    for m in row["models"]], round(row["delta_aicc_seir"], 1), flush=True)
        out.append(row)
    return out


TRUTH = {"beta": 0.6, "infectious_period": 5.0, "initial_infected": 5.0, "dispersion": 10.0}


def recover_one(k):
    rng = np.random.default_rng([SEED, k])
    free = [Free("beta", 0.1, 3), Free("infectious_period", 1, 20), Free("initial_infected", 0.2, 100)]
    pr = FitProblem(get_model("seir"), np.ones(80), 1, "incidence", free,
                    {"population": 10_000, "latent_period": 3.0}, dt=1.0)
    th = np.array([np.log(TRUTH[n]) for n in pr.names])
    pr.counts = pr.draw_counts(pr.predict(th), th, rng)
    f = fit(pr, starts=3, screen=512, seed=k)
    out = {}
    for n in ("beta", "infectious_period", "initial_infected"):
        p = profile(f, n)
        lo, hi = p["low"] or 0, p["high"] or np.inf
        out[n] = (f.estimates[n], bool(lo <= TRUTH[n] <= hi))
    return out


def recovery(n=200):
    with ProcessPoolExecutor() as ex:
        runs = list(ex.map(recover_one, range(n)))
    return {"runs": n, "truth": TRUTH, "parameters": {
        k: {"coverage": float(np.mean([r[k][1] for r in runs])),
            "median_estimate": float(np.median([r[k][0] for r in runs])),
            "estimates": [r[k][0] for r in runs]} for k in runs[0]}}


PARTS = {"recovery": recovery, "structure": structure, "forecasting": forecasting}

if __name__ == "__main__":
    # Name parts on the command line to rerun only those.
    f = HERE / "results.json"
    result = json.loads(f.read_text()) if f.exists() else {}
    for part in sys.argv[1:] or PARTS:
        result[part] = PARTS[part]()
        result["environment"], result["seed"] = environment(), SEED
        f.write_text(json.dumps(to_json(result), separators=(",", ":")))
        print("done:", part, flush=True)
