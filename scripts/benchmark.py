"""Measure how fast the simulators run on this machine. Writes a table to standard output."""

import json
import platform
import resource
import time

import numpy as np

from openepi.models.agents import run_agents
from openepi.models.population import make_population
from openepi.models.world import BANDS, run_world

PEOPLE = (100_000, 1_000_000, 5_000_000)
FLU = dict(r0=2.5, latent_period=2.0, infectious_period=4.0, asymptomatic_fraction=0.3,
           relative_infectiousness=0.5, immunity_years=None, fatality_by_age=np.zeros(BANDS))


def memory_gb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6


def main(sizes=PEOPLE, days=180):
    rows = []
    for n in sizes:
        t = time.time()
        pop = make_population(n, "USA", 2025, seed=1)
        build = time.time() - t
        t = time.time()
        r = run_agents(pop, r0=2.5, latent_period=3, infectious_period=5, incubation_period=5,
                       dispersion_k=0.5, rate_scale=1.74, days=days, initial_infections=100,
                       seed=5, track_offspring=False)
        run = time.time() - t
        rows.append({"model": "people", "size": n, "days": days, "build_s": round(build, 2),
                     "run_s": round(run, 1), "ms_per_day": round(1000 * run / days, 1),
                     "peak_gb": round(memory_gb(), 2), "attack_rate": round(r.attack_rate, 3)})
        print(rows[-1], flush=True)
    for d in (365, 1825):
        t = time.time()
        r = run_world(FLU, days=d, seed_country="CHN")
        run = time.time() - t
        rows.append({"model": "world", "size": len(r.codes), "days": d, "run_s": round(run, 1),
                     "ms_per_day": round(1000 * run / d, 1), "peak_gb": round(memory_gb(), 2)})
        print(rows[-1], flush=True)
    print(json.dumps({"python": platform.python_version(), "rows": rows}))
    return rows


if __name__ == "__main__":
    main()
