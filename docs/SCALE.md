# How big and how fast

Measured on the machine this was built on: 2 CPU cores, 7 GB of memory, no GPU, Python 3.13.
Reproduce with `python scripts/benchmark.py`.

## Person-by-person model

Every person has an age, a household, a classroom or workplace, and a neighbourhood, and is
followed individually for every day of the run.

| People | Days | Build | Run | Per day | Peak memory |
| --- | --- | --- | --- | --- | --- |
| 100,000 | 180 | 0.02 s | 0.5 s | 3 ms | 0.13 GB |
| 1,000,000 | 180 | 0.1 s | 7.8 s | 43 ms | 0.26 GB |
| 5,000,000 | 180 | 0.9 s | 52 s | 291 ms | 0.84 GB |
| 20,000,000 | 180 | 4.0 s | 6 min 34 s | 2.2 s | 2.8 GB |

Time and memory both grow in step with the number of people, so the limit is the machine rather
than the method. The web interface caps a single run at 5 million people and 3 billion
person-days, because a browser request should not run for an hour; the Python library has no cap.

## Country-by-country model

196 countries, 21 age bands each, linked by 4,128 country pairs with scheduled flights.

| Countries | Days | Run | Per day |
| --- | --- | --- | --- |
| 196 | 365 | 3.3 s | 9 ms |
| 196 | 1,825 | 1.2 s | 0.6 ms |

The five-year run is faster than the one-year run because the first run of a session works out each
country's mixing pattern and keeps it; after that only the epidemic itself is computed.

## How this compares with the models governments use

Being honest about where this sits:

- **EpiCast 2.0** (Sandia National Laboratories) simulates about 324 million agents, the whole US
  population, built from American Community Survey microdata, and runs across many nodes of a
  high-performance computing cluster.
- **EpiSimdemics** has run populations of about 250 million, and its successor **EpiHiper** runs at
  state scale, around 30 million.
- **Loimos** simulates a US-scale contact network at about 1.5 seconds per simulated day on 16
  cluster nodes.

OpenEpi runs 20 million people on two ordinary cores. It is not the largest epidemic model, and
it would be wrong to claim otherwise. What it does offer that those systems mostly do not: it is
open source and installable in one command, every disease parameter carries its source, and the
same software also fits models to real outbreak data and scores its own forecasts.

To go further on one machine the next steps would be a compiled inner loop and several cores,
which together should reach national scale; neither is done yet.

## Sources for the comparison

- Scott J. et al. *Epicast 2.0: a large-scale, demographically detailed, agent-based model for
  simulating respiratory pathogen spread in the United States.* arXiv:2504.03604 (2025).
- Kitson J. et al. *Pandemics in silico: scaling an agent-based simulation on realistic social
  contact networks.* arXiv:2401.08124 (2024).
