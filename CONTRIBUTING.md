# Contributing

Bug reports, new datasets, models and corrections are all welcome.

## Setup

```bash
pip install -e ".[dev]"
epiloom serve                        # API on port 8000
cd frontend && npm ci && npm run dev # interface on port 5173, with live reload
```

Before opening a pull request, run `pytest`, `ruff check src tests research scripts` and
`npm run build` in `frontend`.

## Adding a model

Add a `CompartmentModel` to `src/epiloom/models/library.py`: its compartments, parameters and
reactions. The equations, random simulation, R0, fitting and interface all follow from that. The
general tests pick it up by themselves; add one test for something you can work out by hand, such as
its R0 or steady state. Rate functions must work on arrays as well as single numbers.

## Adding a dataset

Add it to `scripts/build_datasets.py`, so anyone can rebuild it from the original source. It needs a
citation, a license that allows sharing, and notes on what the counts mean and what is wrong with
them. Only use data with no information about identifiable people.

## Adding a disease

Follow [docs/ADDING_A_DISEASE.md](docs/ADDING_A_DISEASE.md). Every value needs a source or must be
marked as an assumption, and the catalogue refuses to load an entry that breaks the rules.

## Adding images

Use real, properly licensed files and record the source in `frontend/public/textures/SOURCES.md`. This
project does not use generated textures.

## Ground rules

- Keep simulated results and real-data results clearly labelled.
- A new method needs a check against a known answer: an exact solution, a published result, or
  recovery of parameters from simulated data.
- Change the study protocol before running a new analysis, not after seeing the result.
