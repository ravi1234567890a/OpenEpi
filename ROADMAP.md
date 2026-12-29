# Roadmap

The improvement list for Epiloom, worked through in batches. An item is ticked only when its code,
tests and docs are on `main` and the tests pass. Items marked *(yours)* need a person outside the
code, such as an outside reviewer, and cannot be finished from here.

## 1. Model realism (from the Known limits section)

- [x] Add travel between regions. The person-by-person model has no movement inside a country. Add commuting or travel matrices so spread can jump between cities.
  *Done: the person-by-person model can have several cities linked by commuting to school and work, and every compartmental model can be split into regions linked by a travel matrix (given, or a gravity model).*
- [x] Add provinces or cities to the country model. It treats each country as one mixing pool, which hides local outbreaks.
  *Done: up to 20 countries can be split into their largest cities and the rest (Natural Earth, public domain), each mixing and triggering measures on its own. Cities use the country's mixing pattern, and their populations are approximate.*
- [x] Add hospitals and capacity. Hospital beds and ICU limits are the main reason many outbreaks are managed, and the models can't show them.
  *Done for every compartmental model: wards and intensive care with limited beds, and higher fatality without a bed (values are assumptions you set).*
- [x] Add behaviour that changes over time. Let people reduce contact when cases rise, so the model can show a feedback loop instead of fixed numbers.
  *Done for every compartmental model: contacts fall as illness becomes common (Weitz et al. 2020 style).*
- [ ] Add vector-borne diseases. Malaria, dengue and Zika need mosquito populations. Right now those diseases are in the catalogue but can't be modeled properly.
  *Progress: "SEIR with mosquitoes" (Ross-Macdonald) is in, with illustrative values, and nine catalogue diseases that were wrongly marked as respiratory are now marked as spread by mosquitoes, contact or animals. Still to do: sourced mosquito values for malaria, dengue and Zika, and age groups or regions for the mosquito model.*
- [x] Add real age structure to every model. Only "SEIR by age" has age groups, and only three of them, with assumed mixing. Use real contact matrices (for example, from POLYMOD) and more age bands.
  *Done: any compartmental model can be split into eight ten-year bands with the country's population (UN WPP) and POLYMOD contacts (CC BY-NC 4.0). Not for the mosquito model yet.*
- [x] Use gamma-shaped stage lengths in every compartmental model. Most still use exponential stage lengths. The README says this is the next check to make.
  *Done: any latent or infectious stage of any model can be split into steps; checked against the hand-written staged SEIR.*
- [x] Model errors that persist from week to week. Case counts are treated as independent, which overstates how precise the fits are.
  *Done: every fit reports the residual autocorrelation and warns when it is high, and the new `negbin_ar` likelihood (Zeger and Qaqish 1988) estimates how much of each week's miss carries into the next.*
- [x] Allow heterogeneous response. Scenarios assume every place responds the same way. Let users set different response levels by region.
  *Done in three models: compartmental regions each follow measures to their own degree, person-by-person measures can apply to some cities only, and split countries' cities trigger their own measures. The Scenarios page still models one place.*
- [x] Replace the approximations. Farrington-style detection and quasi-Poisson growth intervals are noted as approximations. Replace them with the exact methods, or show how far off they are.
  *Done: the published Farrington (1996) algorithm is added beside the old one, with measured false alarm rates for both; a negative binomial growth fit with a profile-likelihood interval is added, and `growth_coverage` measures both intervals (they hold 92 to 96%). The new Farrington code has not been compared number for number with the R package.*
- [x] Add vaccination with waning. The catalogue has vaccine efficacy and immunity duration, but the models should be able to run a vaccination campaign with immunity that fades over time.
  *Done for every model with an S compartment: a campaign with a leaky vaccine whose protection fades.*
- [x] Add seasonal forcing. Influenza, measles and RSV have clear seasonal patterns that the models ignore.
  *Done for every compartmental model (yearly cosine). The country model already had it.*

## 2. Parameter sources and evidence

- [ ] Fill the assumption values with real sources. The catalogue's 156 assumptions (38%) are placeholders. Each one needs a source or a documented reason to stay.
- [x] Add a check status to every value. A recent commit already started this (c3c6bd2). Finish it so the Diseases page shows each value's status.
  *Done: all 412 values have a status (28 checked by hand, 50 checked against the database after rebuilding every database value on 28 Dec 2026 with identical results, 158 assumptions, 176 cited but unverified), shown on the Diseases page and counted in docs/VALUE_CHECKS.md.*
- [ ] Add uncertainty ranges to all catalogue values. Only some values have ranges. Ranges should flow into simulations so results show their uncertainty.
- [x] Add a "how to add a disease" guide. Make it easy for an epidemiologist to add a disease with sources, and have the code reject entries with missing sources.
  *Done: docs/ADDING_A_DISEASE.md, and the catalogue now refuses to load an entry with a missing source, unknown evidence or route, a value outside its range, or a missing required quantity. Checking this found three epireview values (Ebola latent period, Lassa and MERS fatality) whose ranges did not contain their own median; the build now uses the spread of the estimates there.*
- [ ] Include a systematic-review step for R0. Use the systematic-review medians where they exist, and state which review each one comes from.
- [x] Add more outbreak datasets. Each dataset should come with its source, license and checksum. The project already has 11 files, so start there.
  *Done: four added (dengue on Yap and Fais 2011, Zika in Girardot and San Andres 2015), each rebuilt by `scripts/build_datasets.py` with its source URL, license and SHA-256, and listed in docs/DATA_CHECKSUMS.md. The first eleven rebuilt unchanged. More can follow the same way.*

## 3. Fitting and validation

- [ ] Fit models to hospital data. The README lists hospital data as a next step. Add it to the fitting pipeline.
- [ ] Handle revised data. The forecasting study scored models against the final revised counts, which forecasters didn't have at the time. Add a real-time forecasting mode that uses only the data available on each date.
- [ ] Add a proper forecast benchmark. Compare against several simple baselines on the same data, with a fixed protocol, and publish the scores.
- [ ] Check calibration. The neural network's 95% ranges held only 88% of outcomes. Add a calibration check and a fix (for example, conformal prediction) so the intervals match their stated coverage.
- [ ] Test the neural network beyond COVID-19. Its one result is from COVID-19 case forecasts. Test it on influenza or another disease before saying anything broader.
- [ ] Add model comparison that accounts for complexity. Use AIC or cross-validation so simple models aren't beaten by overfit ones.
- [ ] Add parameter identifiability warnings. Show when a fit can't tell two parameters apart, such as R0 and the infectious period, instead of reporting both as if they were known.
- [ ] Add a fitting report. For each fit, show the data used, the parameters, the uncertainty and the checks that passed or failed.

## 4. Simulation engine and performance

- [ ] Speed up the person-by-person model. 20 million people take about 6.5 minutes on a laptop. Profile it and look for a faster core, such as compiled code or parallel runs.
- [ ] Add GPU support as an option. This would help the largest runs, without making it required.
- [ ] Add checkpointing for long runs. A 180-day, 20-million-person run uses 2.8 GB, so a crash shouldn't lose the work.
- [ ] Add a memory estimate before a run starts. Warn users when a run is likely to exceed their machine's memory.
- [ ] Add more seeds and run-to-run variance. Report how much stochastic runs differ, not just one result.
- [ ] Add a benchmark suite. Track speed over time so regressions show up in CI.

## 5. Data and integration

- [ ] Connect to public data sources. Add importers for WHO, national surveillance feeds and the disease datasets listed in the catalogue, each recording its source and date.
- [ ] Validate uploaded data. Let users upload line lists and case counts, with clear checks for missing dates, duplicates and implausible values.
- [ ] Support common formats. Accept CSV, Excel and the standard line-list layouts epidemiologists use.
- [ ] Add data versioning. Record which version of each dataset a result used, so results can be reproduced later.
- [ ] Add export to standard formats. Let users export results as CSV, JSON and the figures in publication-ready form.

## 6. Interface (frontend)

- [ ] Add a guided first run. The frontend has 17 pages, which is a lot for a new user. Add a short tour that runs one example end to end.
- [ ] Explain each page's assumptions on the page. Put the key limits and sources next to each result, not only in the docs.
- [ ] Add accessibility checks. Test with a screen reader, keyboard navigation and colour-blind-safe charts.
- [ ] Make charts downloadable and labelled. Each chart should have a title, units, the data source and a download button.
- [ ] Add a plain-language summary for each result, written for non-specialists, with a link to the technical detail.
- [ ] Test the frontend in CI. The workflow has a web job, so confirm it runs the frontend's own tests and not only the build.
- [ ] Check mobile layout on each of the 17 pages.

## 7. API and code quality

- [ ] Document the API. Publish the endpoints with example requests and responses, generated from the code.
- [ ] Version the API. So changes don't break scripts people have written against it.
- [x] Add type checking to CI. The CI runs ruff, but adding a type checker would catch more errors.
  *Done: mypy runs in CI and the frontend's TypeScript is type-checked. 32 of 49 Python modules pass; the other 17 are listed in pyproject.toml to fix one by one, and new modules must pass.*
- [ ] Split large modules. Review the models and API modules for size and separate them where it helps.
- [ ] Reduce duplication between the national and person-by-person models. Share the common pieces.
- [ ] Add more tests for the edge cases. Zero cases, very large populations, and extreme parameter values.
- [ ] Add tests for the frontend pages and the Docker setup.

## 8. Deployment and security

- [x] Add user accounts or a clear single-user mode. The Known limits section says there are no accounts, so the app must not be exposed to the internet. Either add accounts or make that restriction enforced in the code.
  *Done: by default the server answers only its own machine (enforced in the code, not just documented); a shared access token opens it to a trusted group.*
- [x] Add rate limits and input size limits to the API, in case it is ever run for a group.
  *Done: request bodies are capped (5 MB by default) and each address may run 30 experiments a minute, both configurable.*
- [x] Review the Docker image. Run as a non-root user, pin versions and scan for known vulnerabilities.
  *Done: runs as a non-root user (it already did), installs exact versions from requirements.lock, has a health check, and CI audits the Python and frontend dependencies (none known vulnerable on 28 Dec 2026). Base images are pinned by version, not digest.*
- [x] Add a deployment guide for a trusted group, including backups and updates.
  *Done: docs/DEPLOYMENT.md (access modes, a small shared server behind HTTPS, backups, updates).*

## 9. Trust, documentation and reproducibility

- [ ] Publish a manuscript or a technical note. The README lists this as a next step. Before that, have an outside epidemiologist review the methods. *(yours: the review and submission)*
- [ ] Add a "what this is not" box to every results page. It should say the tool is for learning and exploration, not for decisions about real outbreaks.
- [ ] Add reproducibility checks. One command should rerun the published "First findings" and confirm the numbers match.
- [ ] Keep the research folder in sync. Each study should link to its code, data and the version of the tool it used.
- [ ] Add a changelog. Record what changed in each release, especially any change to model results.
- [ ] Add a model card for each model: what it's for, what data it used and where it fails.
