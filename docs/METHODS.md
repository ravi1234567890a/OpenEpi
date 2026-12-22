# Methods

## Models

A model is a list of reactions (`src/openepi/models/library.py`). Each reaction has a rate and a change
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

**R0** is the spectral radius of the next-generation matrix FV⁻¹ (van den Driessche & Watmough 2002),
computed numerically from the reactions.

## Networks

Random (Erdős–Rényi), small-world (Watts–Strogatz) and scale-free (Barabási–Albert) networks, with S(E)IR
spread in quarter-day steps. The network R0 is T(⟨k²⟩ − ⟨k⟩)/⟨k⟩, where T is the chance of
transmission along a contact. It assumes no clustering, so it overstates R0 on small-world networks.

## Fitting

Counts follow a negative binomial with variance μ + μ²/k, and k is estimated. Maximum likelihood starts
from the best 6 of 2,048 points spread over the search box, then uses L-BFGS-B. Intervals are profile
likelihoods with a χ² cut-off. When a side never reaches the cut-off, the interface says there is no
limit instead of reporting the edge of the search range.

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

## Known limits

- No age structure, hospital or vaccination-campaign models yet.
- Exponential stage durations. Real infectious periods vary less, which affects R0 estimates.
- Case counts are treated as independent given the model; real errors persist from week to week.
- There are no user accounts. Run it for yourself or a trusted group, not on the open internet.

## References

- Barabási & Albert (1999) *Science* 286:509. Watts & Strogatz (1998) *Nature* 393:440.
- Bracher et al. (2021) *PLoS Comput Biol* 17:e1008618.
- Chowell et al. (2004) *J Theor Biol* 229:119.
- Cori et al. (2013) *Am J Epidemiol* 178:1505.
- Cramer et al. (2022) *PNAS* 119:e2113561119.
- Gillespie (1977) *J Phys Chem* 81:2340.
- ter Braak (2006) *Stat Comput* 16:239. Vrugt et al. (2009) *Int J Nonlinear Sci Numer Simul* 10:273.
- van den Driessche & Watmough (2002) *Math Biosci* 180:29.
