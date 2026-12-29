# Epiloom

An open-source platform for computational epidemiology. Simulate outbreaks, fit models to real data, and
test how well they predict.

![A globe showing reported COVID-19 cases by country](docs/images/world.jpg)

## Try it

**In your browser:** on GitHub choose Code, then Codespaces, then "Create codespace on main". It installs and
opens by itself after a few minutes.

**With Docker** (uses PostgreSQL):

```bash
docker compose up --build   # then open http://localhost:8000
```

**Without Docker** (Python 3.11+ and Node 22, uses SQLite):

```bash
pip install -e .
(cd frontend && npm ci && npm run build)
epiloom serve               # then open http://localhost:8000
```

There are no user accounts. By default the server answers only the machine it runs on; to share it
with a trusted group, set an access token as described in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## What it does

| Page | Purpose |
| --- | --- |
| World | Three years of reported COVID-19 cases on a globe |
| Pandemic | A new outbreak spreading across 196 countries along real flight routes, from any start date up to 2080, with chosen countries split into their largest cities |
| Population | Up to millions of people followed one by one, in real households, classrooms, workplaces and neighbourhoods, optionally in several cities linked by commuting, with measures that can differ by city |
| Scenarios | Compare responses (closures, contact cuts, vaccination order and uptake) over hundreds of draws of the disease's uncertain numbers, with hospital demand against capacity, deaths averted with intervals, and which input matters most |
| Outbreak | Line list in, epidemic curve, attack rates, every exposure tested against illness, incubation period, and stratified (Mantel-Haenszel) comparison. Four real line lists are bundled, including the 1940 Oswego outbreak |
| Tables | 2x2 and stratified tables: risk and odds ratios, exact and mid-p tests, vaccine effectiveness, Mantel-Haenszel with a homogeneity test |
| Surveillance | Aberration detection (EARS C1 to C3, CUSUM, a Farrington-style regression) with a simulator that measures each method's false alarm rate and detection delay on your own series |
| Growth | Growth rate and R from a growth rate (gamma and SEIR forms), delay distributions fitted to interval-censored data, and nowcasts for reporting delay |
| Calculators | Sample size, herd immunity and final size, screening tests and Rogan-Gladen correction, age-standardised rates (direct and indirect) |
| Diseases | 45 diseases with their starting values, each marked by where it came from, and all of them editable |
| Models | Eleven compartmental models (SIR, SEIR, SEIR with realistic stage lengths, SEIR by age, SEIRD, SEIAR, SIRS, SIS, births and deaths, two activity groups, mosquitoes), with control measures and random runs. Any of them can add gamma-shaped stages, eight age bands mixing as the POLYMOD survey measured, regions linked by travel, hospitals with limited beds, vaccination with fading protection, fading immunity, seasons, and people cutting contacts when cases rise |
| Networks | Spread on random, small-world and hub-dominated contact networks, with targeted vaccination |
| Data | Ten historical outbreaks (including dengue and Zika on islands and in Colombia) and 196 countries, plus checked CSV import |
| Fit | Maximum likelihood with profile intervals, and Bayesian fits with convergence checks |
| Transmission | Reproduction number over time |
| Forecast | Forecasts from past dates, scored against what happened |
| Experiments | Save, compare, re-run to check, and download a report |
| Findings | The first study, below |

![Fitting a model to the 1978 school influenza outbreak](docs/images/fit.jpg)

Results are always labelled as simulated or based on real data.

### What Epiloom is and is not

It is a free, inspectable toolkit that puts the routine methods of field epidemiology and scenario
modelling in one place, with every number either tied to a source or labelled as an assumption. It is not
validated for operational decisions, and it does not claim to beat tools such as Epi Info, EpiEstim,
or the surveillance packages that were built over many years. The methods are tested against known
results (the Berkeley admissions Mantel-Haenszel example, simulated growth with a known R, coverage of
the confidence intervals), and [docs/METHODS.md](docs/METHODS.md) lists where each one falls short.
Hospital fraction, delay and stay in Scenarios are assumptions you set; the catalogue has no values for them.

### Where the disease values come from

The catalogue holds 412 values for 45 diseases. 204 were read from the literature by hand for this
project (curated), 30 are medians from a systematic review (epireview), 20 come from published studies
(epiparameterDB), and 158 (38%) are assumptions: no source gave a value, so it was set from related
ones. [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) lists every assumption, and the Diseases page marks
each value by its evidence.

**No R0 in the catalogue comes from a single published study.** Of the 45 R0 values, 24 are curated,
6 are systematic-review medians and 15 are assumptions. R0 drives most simulations here, so check it
first. [docs/VALUE_CHECKS.md](docs/VALUE_CHECKS.md) gives every R0 and incubation value a status
(checked against its paper, with where and what it says; checked against its database; an assumption;
or unverified) and records what was corrected.

## Scale

![The pandemic page: a globe, disease numbers and a start date](docs/images/pandemic.jpg)

| Model | Size | Time |
| --- | --- | --- |
| Person by person | 1 million people, 180 days | 8 seconds |
| Person by person | 20 million people, 180 days | 6 minutes 34 seconds, 2.8 GB |
| Country by country | 196 countries, 5 years | about 1 second |

Measured on two CPU cores with no GPU; see [docs/SCALE.md](docs/SCALE.md), which also compares this
with the national models run by government laboratories. Those are larger: EpiCast 2.0 simulates
324 million agents on a computing cluster. This one runs 20 million on a laptop-class machine, is
open source, marks where every disease value came from, and also fits models to real data and scores
its own forecasts.

## First findings

Full rules in [research/PROTOCOL.md](research/PROTOCOL.md), details in [research/README.md](research/README.md).
Not peer reviewed.

1. **SIR and SEIR did not reliably out-forecast simple guesses** for COVID-19 in 118 countries. They looked
   slightly better than, or equal to, the standard baseline, but 34% and 39% worse than a fairer one that was
   added as a check afterwards.
2. **A small neural network beat both baselines** (44% and 20% less error), though its 95% ranges held only
   88% of outcomes. This was tested only on COVID-19 case forecasts, and every method was scored against the
   final, revised counts, which forecasters at the time did not have. It says nothing yet about other
   diseases or about forecasting in real time.
3. **The model you choose changes the R0 you get.** For the 1978 school influenza outbreak, SIR gives 3.6 and
   SEIR gives 6.5, and the data cannot tell which model is right.
4. **The two new simulators disagree by a knowable amount.** On one country with one disease, the
   person-by-person model infects about a quarter more people than the country model, because
   classes and households run out of people locally while a country-level model lets each age group
   mix nationwide. Both are checked against each other by a test.

## How it is checked

- The solver matches SciPy's, and each method converges at its theoretical rate.
- R0, final size, steady states and extinction probability match exact results.
- The 1995 Kikwit Ebola fit gives R0 = 1.83 (1.61 to 2.04). That matches Chowell et al. (2004), who used the
  same model type and periods, but it is one estimate among several for this outbreak: others range from
  1.36 (Lekone and Finkenstädt) to 3.65 (Ferrari et al.), as collected by Drake et al. (2015),
  *Emerg Infect Dis* 21(8), Table 2. Matching one paper shows the fitting code works, not that 1.83 is right.
- In 200 simulated outbreaks, 95% intervals held the true value 91 to 94% of the time.

```bash
pip install -e ".[dev]" && pytest
```

## Use it from Python

```python
from epiloom.data import get_dataset
from epiloom.models import get_model
from epiloom.stats import FitProblem, Free, fit

flu = get_dataset("flu_school_1978")
problem = FitProblem(get_model("sir"), flu.counts, flu.interval, flu.kind,
                     [Free("beta", 0.05, 10), Free("infectious_period", 0.5, 20),
                      Free("initial_infected", 0.05, 20)],
                     {"population": flu.population})
print(fit(problem).r0)  # 3.6
```

`epiloom run experiment.json` runs a saved experiment file from the command line.

## Code layout

- `src/epiloom/models`: models, solvers, random simulation, networks, synthetic populations,
  the person-by-person simulator and the world model
- `src/epiloom/diseases`: the disease catalogue and its sources
- `src/epiloom/stats`: fitting, MCMC, scores, R over time
- `src/epiloom/data`: datasets, checks and cleaning
- `src/epiloom/forecast`: forecasting methods and evaluation
- `src/epiloom/experiments`, `api`: experiments, storage, reports, HTTP API (docs at `/docs`)
- `frontend`: React and TypeScript interface
- `research`: study protocol, code and results

See [docs/METHODS.md](docs/METHODS.md) for the methods and their limits, [ROADMAP.md](ROADMAP.md) for the improvement list and what is done, and [CONTRIBUTING.md](CONTRIBUTING.md) to help.

## Next steps

The improvement list and what is done are in [ROADMAP.md](ROADMAP.md).

## Credits

Disease parameters: epiparameterDB (CC0) and epireview, Imperial College London (MIT code, CC0 data),
plus values read from the literature by hand and cited in the catalogue. Population by age now and
projected: UN World Population Prospects 2024 (CC BY 3.0 IGO). Household sizes: UN Population
Division 2019, via covasim (MIT). Airline routes: OpenFlights (ODbL 1.0; see
[LICENSE-flights.txt](src/epiloom/data/files/LICENSE-flights.txt)). Income and life expectancy: Our
World in Data (CC BY 4.0). Age contacts: POLYMOD (Mossong et al. 2008; data CC BY-NC 4.0, so
that one file may not be used commercially), via socialmixr (MIT). Cities: Natural Earth
(public domain). COVID-19 cases: Johns Hopkins University CSSE (CC BY 4.0). Historical outbreaks: the `outbreaks` R package (MIT) and
the papers cited with each dataset. Earth imagery: NASA, via `three-globe`
([details](frontend/public/textures/SOURCES.md)). Checksums of the bundled outbreak files and their
sources: [docs/DATA_CHECKSUMS.md](docs/DATA_CHECKSUMS.md).

## License

The code is under the MIT License; see [LICENSE](LICENSE). The bundled data keep their own licenses,
listed under Credits above (the flight routes, for example, are ODbL 1.0).

This is a research and teaching tool. Do not use it alone for medical or public health decisions.
