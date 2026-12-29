# Methods

## Models

A model is a list of reactions (`src/epiloom/models/library.py`). Each reaction has a rate and a change
in the compartments. With stoichiometry matrix *S* and rates *a(x)*, the deterministic model is
dx/dt = *S a(x)*, and the random versions fire the same reactions one at a time or in small steps.
Because both come from one definition, they always describe the same process.

New cases are counted by an extra equation that accumulates the case-defining reaction. In SIR this is
infection; in SEIR it is the start of infectiousness.

**Solvers.** Euler, classical Runge-Kutta 4, and an adaptive Dormand-Prince 5(4) written here, plus
SciPy's LSODA as an independent reference. Integration restarts whenever a control measure switches on
or off, so accuracy is not lost at the jump.

**Random simulation.** Gillespie's direct method is exact. The chain-binomial method takes steps of 0.1
day and draws how many people leave each compartment, which can never give negative counts.

**Stage lengths.** Plain SEIR makes every stage length exponential, so some people stay infectious
for a day and others for weeks. "SEIR with realistic stage lengths" splits the latent and infectious
stages into three equal steps each, which makes each length gamma (Erlang) shaped with the same mean
and a coefficient of variation of 0.58 instead of 1. `staged_seir(m, n)` builds any other number
of steps. R0 (beta times the infectious period) and the final size do not change, but the epidemic
grows faster, so the R read off a growth rate does. The exact link, checked by a test, is
R = (1 + rL/m)^m rD / (1 - (1 + rD/n)^-n); with one step each it is the SEIR formula
(1 + rL)(1 + rD). Fitting SEIR instead of the staged model to the same curve therefore gives a
different R0, which is the point of having both.

**Age.** "SEIR by age" has children (0 to 19), adults (20 to 64) and older adults (65 and over),
each with its own share of the population, contact rate and (for children) susceptibility. Mixing
is preferred mixing (Jacquez et al. 1988): a share of each person's contacts stays in their own
group and the rest are spread over everyone in proportion to how many contacts each group makes,
which keeps contacts reciprocal. A test checks R0 against the next-generation eigenvalue worked out
by hand, and that with equal groups it is plain SEIR. The default shares are roughly the United
States in 2025; the contact and mixing values are assumptions. The country model uses 21 bands and
mixing built from synthetic households, schools and workplaces; this one is for quick what-ifs and
for teaching.

**Additions to any model** (`src/epiloom/models/structure.py`). Each addition takes a model and
returns a new one, so they stack, work on every model in the catalogue, and keep the solver, random
runs, fitting and R0 working unchanged. On the Simulate page they are under "Add to the model".

- *Gamma-shaped stages.* Any compartment whose exits are marked can be split into *k* equal steps
  (mean unchanged, coefficient of variation 1/sqrt(*k*)). A test checks that splitting plain SEIR
  this way gives exactly the hand-written staged SEIR, and that R0 and the final size are kept.
- *Age groups from measured contacts.* Eight ten-year bands (0 to 9 through 70 and over) with the
  country's population by age (UN WPP 2024) and the contacts reported in the POLYMOD diary survey
  (Mossong et al. 2008; data version 1.1, CC BY-NC 4.0, via socialmixr), for all eight countries
  together or one of them. The reported matrix is made reciprocal for the modelled population,
  c[a,b] = (m[a,b] N[a] + m[b,a] N[b]) / 2N[a], as socialmixr does. Transmission is divided by the
  matrix's largest eigenvalue, so with equal susceptibility R0 is kept and only who infects whom
  changes; susceptibility can be set per band. `scripts/build_contacts.py` rebuilds the file and
  records the source's SHA-256. Using European contact patterns for another country is an
  assumption.
- *Regions linked by travel.* Each region's people spend set shares of their time in each region and
  are infected where they are, among whoever is there (a commuting model in the style of
  Sattenspiel and Dietz 1995). The matrix can be given or built by a gravity model (population, and
  distance squared when positions are given; Viboud et al. 2006). Each region can follow control
  measures to its own degree.
- *Hospitals and beds.* A share of symptomatic people are admitted at the end of their infectious
  period, a share of those to intensive care. Patients without a free bed die at a higher rate. Beds
  are shared across age groups but not across regions. Every hospital value is an assumption.
- *Vaccination with waning.* A campaign moves susceptible people to V at a daily rate between two
  days. The vaccine is leaky (it cuts each person's chance of infection by its efficacy) and
  protection fades after an exponential time.
- *Waning immunity, seasons and behaviour.* Recovered people can lose immunity; transmission can
  follow a yearly cosine (Dushoff et al. 2004); and contacts can fall as 1/(1 + (prevalence /
  threshold)^steepness) when many people are ill, a version of the awareness feedback of Weitz et
  al. (2020) driven by current illness. R0 is reported at the yearly average and with people
  behaving as usual.

**Mosquitoes.** "SEIR with mosquitoes" is a Ross-Macdonald model: people (S, E, I, R) and female
mosquitoes (S, E, I) that are born and die at a steady rate. Its R0 from the next-generation matrix
counts one step (person to mosquito or mosquito to person) as a generation, so it is the square root
of the classic Ross-Macdonald number (Smith et al. 2012); a test checks the formula. Its mosquito
values are illustrative assumptions. It cannot yet be split by age or region.

**R0** is the spectral radius of the next-generation matrix FV⁻¹ (van den Driessche & Watmough 2002),
computed numerically from the reactions.

## Synthetic populations

A population is built to match published distributions, not copied from anyone's records. Ages come
from the UN World Population Prospects 2024 medium projection for the chosen country and year, so a
run set in 2050 uses the age structure projected for 2050. Household sizes are drawn as one person
plus a Poisson number of others, with the mean taken from the UN household survey compilation, which
reproduces the usual shape: a peak at two people and a thin tail. Children are placed with adults
where the household sizes allow. Pupils aged 5 to 18 are sorted into schools and then into classes
of one age; adults of working age are assigned to workplaces at the employment rate given; and
neighbourhoods hold whole households.

## Person-by-person model

Each day, an infectious person puts pressure on the others in each of their groups. In a household
the pressure on each member grows with the square root of the household size; in a class, a
workplace or a neighbourhood it is divided by the group size, so one case causes about the same
number of infections whatever the size of the group it is in. Individual infectiousness is drawn
from a gamma distribution with the dispersion k of the disease, which is what produces
superspreading: with k = 0.1 a tenth of cases cause most infections.

The transmission rate that gives the R0 asked for cannot be written down in closed form, because two
infectious people in one small group compete for the same susceptible people. It is measured
instead: a few short runs in which the second generation is frozen, so the count is exactly the
number of people one case infects, and a secant search on the scale. The measured value is reported
with every run.

Interventions close settings, scale transmission in them, isolate people once their symptoms are
noticed, and vaccinate at a given rate, oldest first or at random.

**Towns and cities.** A population can be split into cities, each with its share of the people.
Homes and neighbourhoods belong to one city; a set share of pupils and working-age people study or
work in another city (chosen in proportion to its population), and their classroom or workplace is
there, which is the only way infection travels between cities. The outbreak can be started in one
city, and each measure can apply to the people of some cities only. With one city the population is
built exactly as before, which a test checks.

**Behaviour.** Optionally, transmission outside the home is multiplied by 1 / (1 + (share of the
city ill / threshold)^steepness), the same rule as the compartmental models.

## Country-by-country model

Each country is split into 21 five-year age bands. Its mixing pattern is worked out from a sample
synthetic population of that country, using the same household, class, workplace and neighbourhood
rules as the person-by-person model, so both models describe one society. Travel is a balanced daily
exchange between countries, in proportion to the number of scheduled routes between them, so hub
countries do not accumulate people. Measures can switch on by themselves when reported cases pass a
threshold.

**Cities inside countries.** Up to 20 countries can be split into their largest cities (one to ten)
and the rest of the country, using Natural Earth's populated places (public domain; its city
populations are approximate metropolitan estimates of mixed years, so they are used only to share a
country's people out). Each place mixes like its country but on its own, and switches its own
measures on and off. International travellers arrive and leave through the cities, in proportion to
their populations; domestic travel joins all the places of a country by a gravity model with a set
share of people travelling each day. Without a split the model gives exactly the same numbers as
before, which a test checks.

**R0 means the same thing in both models**: the average number of people one randomly chosen case
infects when nobody is immune. For structured populations there is a second, larger definition, the
largest eigenvalue of the next-generation matrix, and every country run reports it as well.

**The two models disagree, and the difference is real.** On one country with the same disease and
the same R0, the person-by-person model infects more people than the country model: at R0 = 2.5,
about 0.90 of the population against about 0.71. The country model lets children mix with children
nationwide, so an epidemic can burn through the ages that mix most and then run short of them. The
person model's classes and households run out of people locally, which pushes transmission back
across ages. Neither is wrong; the gap is what the extra detail buys. A test checks that the two stay
within a stated band of each other, so a change that breaks the agreement is caught.

## Networks

Random (Erdős–Rényi), small-world (Watts–Strogatz) and scale-free (Barabási–Albert) networks, with S(E)IR
spread in quarter-day steps. The network R0 is T(⟨k²⟩ − ⟨k⟩)/⟨k⟩, where T is the chance of
transmission along a contact. It assumes no clustering, so it overstates R0 on small-world networks.

## Fitting

Counts follow a negative binomial with variance μ + μ²/k, and k is estimated. Maximum likelihood starts
from the best 6 of 2,048 points spread over the search box, then uses L-BFGS-B. Intervals are profile
likelihoods with a χ² cut-off. When a side never reaches the cut-off, the interface says there is no
limit instead of reporting the edge of the search range.

**Errors that persist.** The plain likelihood treats each count as independent given the model, but a
model's misses usually last several weeks, which makes its intervals too narrow. Every fit now reports
the lag-1 correlation of its Pearson residuals and warns above 0.3. The `negbin_ar` likelihood is a
Markov regression model for counts (Zeger and Qaqish 1988): the expected count is multiplied by
(y*[t-1] / μ[t-1])^ρ, with y* = max(y, 0.5), so a share ρ of each period's departure (on the log
scale) carries into the next, and ρ is estimated with the rest. On the 2014 Sierra Leone Ebola series
an SEIR fit had a residual correlation of 0.76; with `negbin_ar` (ρ = 0.69, 95% interval 0.54 to
0.84) the profile interval for β roughly doubled in width while the estimate barely moved. A test
checks this on simulated data with known persistence.

Bayesian fits use differential evolution MCMC (ter Braak 2006), with outlier chains reset during warm-up
only (Vrugt et al. 2009). Priors are uniform between the bounds: on the log scale for positive
quantities and on the natural scale for shares. **The bounds are therefore part of the prior.** The
chains share information, so R-hat is slightly optimistic compared with independent chains.

## Reproduction number over time

Cori et al. (2013), with a discretised gamma serial interval, a gamma prior on R (mean 5, SD 5) and a
trailing window. Reporting delays are not corrected.

## Forecast scoring

The weighted interval score (Bracher et al. 2021) over the 23 quantiles used by the COVID-19 Forecast
Hub. Persistence is the hub's baseline. Forecasters are given only the counts up to the forecast date.
One caveat: the archive holds final, revised counts, which real forecasters would not have had.

## Reproducibility

A saved experiment holds its complete settings, seed, software versions and a fingerprint of the result
at six significant digits. "Check it reproduces" runs it again and compares fingerprints. Saved results
are always computed by the server from the settings, never accepted from the browser.

The same settings give the same result in a new process, on a restart, and in parallel requests. A test
runs the world model under three different Python hash seeds to keep it that way. The sampler's work is
capped (chains x iterations at most 96,000) because a Bayesian fit of a model with a latent stage to a
long series already takes several minutes at the default size.

## Epidemiologist toolkit

- **Line lists.** Illness is any yes/no column; each exposure gets a 2x2 table, risk ratio (Katz), odds
  ratio (Woolf and exact conditional) and Fisher p. The page says how many exposures were compared,
  because the smallest p-value among many is expected to be small. Stratified analysis uses
  Mantel-Haenszel with the Robins-Breslow-Greenland variance and the Breslow-Day-Tarone test.
  Checked on the Berkeley admissions data (MH OR 0.905) and Oswego (vanilla ice cream, RR 5.6).
- **Growth and R.** The growth rate comes from a quasi-Poisson log-linear fit (hand-written IRLS, t-based
  Wald interval) or, as the exact alternative, a negative binomial fit by maximum likelihood with a
  profile-likelihood interval. `growth_coverage` measures how often each interval holds the true rate
  on simulated negative binomial counts: on 21 days of counts starting at 20 a day and growing 8% a
  day, over 400 runs, the quasi-Poisson interval held it 93 to 96% of the time and the negative
  binomial one 92 to 96% (dispersion k from 20 down to 1). So the approximation is not the weak point
  at this length of series; both are slightly liberal when the data are close to Poisson. R follows Wallinga and Lipsitch
  for gamma and SEIR generation times; on a continuous SEIR with R 2.5 it returned 2.48.
- **Delays.** Lognormal, gamma and Weibull fitted by maximum likelihood to interval-censored values
  (a reported day means the delay lies in an interval of the stated width), bootstrap intervals, AIC.
- **Surveillance.** EARS C1 to C3 and CUSUM are standard. "Farrington (1996)" is the published
  algorithm (Farrington et al. 1996) with the defaults of the R package surveillance: quasi-Poisson
  regression on the same weeks of the past five years plus or minus three, Anscombe-residual
  reweighting, the trend kept only when significant, based on three or more years and not
  extrapolating, a 2/3-power threshold and no alarm with fewer than five cases in four weeks. It was
  written from the paper's description and the package's documented steps, and has not been compared
  number for number with the R package. The older "Farrington-style" method, a simplified
  regression, is kept for comparison. In the evaluator (seven years of seasonal weekly counts around
  20, one-sided 1%, 150 trials) the published method raised false alarms on 1.3%, 4.0% and 4.9% of
  quiet weeks at no, moderate and heavy overdispersion, against 1.7%, 7.1% and 8.3% for the simplified
  one, with the same or better sensitivity. Both still exceed the nominal 1% when counts are
  overdispersed, which is why the evaluator exists: judge a method on your series, not on its name.
- **Standardisation.** Direct (Fay-Feuer interval; coverage 95.2% in simulation) and indirect (SMR with
  exact Poisson interval). Only the Segi 1960 standard and weights you supply are offered; WHO weights
  were left out because they could not be verified here.
- **Scenarios.** All scenarios share the same Latin-hypercube draws of the uncertain inputs (triangular
  between the published low and high), so differences are paired. Sensitivity is PRCC plus a
  one-at-a-time tornado. A one-draw run reproduces the country model exactly. Seasonality uses the
  calendar day (peak mid-January); earlier versions put the peak 15 days after the chosen start,
  which shifted default-start results slightly.

## Known limits

- The person-by-person model has no hospitals. Its cities are linked by commuting only, not by
  other trips.
- The country model splits a country only into its largest cities and the rest; the cities mix like
  the country as a whole, and their populations are approximate.
- Catalogue values marked "assumption" were not found in the sources; they are placeholders.
- Mosquitoes are only in "SEIR with mosquitoes", with illustrative values, and it has no age groups
  or regions yet.
- Age groups use POLYMOD contacts, measured in eight European countries in 2005 and 2006.
- Fits warn when errors persist from week to week, and `negbin_ar` allows for it, but only through
  the previous period.
- The Scenarios page models one place, so every part of it responds the same way; regions,
  cities and split countries in the other models can each respond differently. Hospital figures are
  user assumptions.
- The published Farrington algorithm has not been compared number for number with the R package.
- There are no user accounts. The server answers only its own machine unless a shared token is set
  for a trusted group (docs/DEPLOYMENT.md); everyone with the token shares one workspace.

## References

- Barabási & Albert (1999) *Science* 286:509.
- Dushoff et al. (2004) *PNAS* 101:16915.
- Mossong et al. (2008) *PLoS Med* 5:e74.
- Sattenspiel & Dietz (1995) *Math Biosci* 128:71.
- Smith et al. (2012) *PLoS Pathog* 8:e1002588.
- Viboud et al. (2006) *Science* 312:447.
- Weitz et al. (2020) *PNAS* 117:32764.
- Farrington et al. (1996) *J R Stat Soc A* 159:547.
- Zeger & Qaqish (1988) *Biometrics* 44:1019. Watts & Strogatz (1998) *Nature* 393:440.
- Bracher et al. (2021) *PLoS Comput Biol* 17:e1008618.
- Chowell et al. (2004) *J Theor Biol* 229:119.
- Cori et al. (2013) *Am J Epidemiol* 178:1505.
- Cramer et al. (2022) *PNAS* 119:e2113561119.
- Gillespie (1977) *J Phys Chem* 81:2340.
- Jacquez et al. (1988) *Math Biosci* 92:119.
- Ma & Earn (2006) *Bull Math Biol* 68:679.
- Wallinga & Lipsitch (2007) *Proc R Soc B* 274:599.
- ter Braak (2006) *Stat Comput* 16:239. Vrugt et al. (2009) *Int J Nonlinear Sci Numer Simul* 10:273.
- van den Driessche & Watmough (2002) *Math Biosci* 180:29.
