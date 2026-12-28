# How to add a disease

Every disease in the catalogue is built by `scripts/build_diseases.py`, so anyone can rebuild the
catalogue and see where each number came from. Do not edit `src/epiloom/diseases/catalog.json` by
hand; change the script and rebuild.

## 1. Add an entry

Add the disease to `CURATED` in `scripts/build_diseases.py`. Each value is written with
`v(value, source, low, high, note)`:

```python
"pertussis_example": dict(
    name="Whooping cough", pathogen="Bordetella pertussis", route="respiratory",
    notes="One or two sentences a reader needs before using these numbers.",
    r0=v(5.5, "Author et al. Journal Year;Volume:Pages", 5.0, 17.0,
         "Where in the source the number is, and what the source says."),
    latent_period=v(...), infectious_period=v(...), incubation_period=v(...),
    cfr=v(...), asymptomatic_fraction=v(...), dispersion_k=v(...),
    vaccine_efficacy=v(...), immunity_years=v(...),
),
```

- **Every value needs a source.** Give the citation you read the number in, with enough to find it
  (authors, journal, year, volume and pages or a DOI). Use the note to say where in the source the
  number is (a table, a page, the abstract) and what it says, word for word where possible.
- **Ranges** are the low and high values the scenarios draw from. Take them from the same source when
  it gives them (an interval, an interquartile range, the spread of estimates) and say which in the
  note. The value must lie inside its own range.
- **If no source gives a value**, set it from related values with `kind="assumption"` and say in the
  note how you set it. Never present a number you did not find as if it had a source.
- **Route** is one of `respiratory`, `contact`, `faecal_oral`, `vector`, `sexual` or `animal`. Only
  the first four run in the person-to-person models; a `vector` disease should be modelled with
  "SEIR with mosquitoes".
- Every disease needs at least `r0`, `latent_period`, `infectious_period` and `incubation_period`.
  The script fills any other missing quantity with a labelled assumption.

## 2. Rebuild and check

```bash
pip install -e ".[dev]"
python scripts/build_diseases.py      # rewrites catalog.json
python scripts/list_assumptions.py    # rewrites docs/ASSUMPTIONS.md
python scripts/value_checks.py        # rewrites docs/VALUE_CHECKS.md
pytest tests/test_diseases.py
```

The catalogue refuses to load, and the tests fail, when an entry has a value without a source, an
unknown evidence level or route, a value outside the range the interface allows or outside its own
low and high, or a missing required quantity (`epiloom.diseases.catalog.problems` lists every
problem it finds).

## 3. Record the check

If you read the source yourself, add the value to `CHECKED` in `src/epiloom/diseases/checks.py`
with the citation, where the number is, what the source says and what you concluded. Values you did
not check stay "unverified" on the Diseases page, which is the honest state for a cited number
nobody has re-read.
