# Study protocol

Written before the test forecasts were scored. `run_study.py` implements exactly this.

## Question 1: do mechanistic models forecast better than simple ones?

- **Data.** Weekly reported COVID-19 cases from Johns Hopkins, for countries with at least one million
  people. A country is left out if more than 10% of its weeks from 4 July 2021 to 31 December 2022
  are missing (negative revisions) or zero, because there is then little to score.
- **Forecasts.** Every 4 weeks, starting with data up to 3 July 2021 and ending so that the last target
  is in December 2022. Horizons are 1 to 4 weeks.
- **Methods.** Persistence (the Forecast Hub baseline), trend (log-linear on 4 weeks), SIR and SEIR
  fitted to the last 8 weeks, a neural network, and the median of all five.
- **Neural network.** Trained only on weeks ending on or before 3 April 2021, with early stopping on
  4 April to 3 July 2021. No choices were made using later data. Where its inputs are incomplete it
  falls back to persistence.
- **Score.** Weighted interval score on log(1 + cases), so that large countries do not decide the
  result. Each country's mean is divided by persistence's on the same forecasts. Countries are
  combined by geometric mean, with a 95% interval from resampling countries 2,000 times.
- **Reading the result.** A method is called better or worse than persistence only when that
  interval excludes 1. The interval treats countries as independent. They were not (variants spread
  worldwide at the same time), so it is too narrow.
- **Also reported.** Scores on the natural scale, 50% and 95% coverage, results by horizon, and
  results split by whether cases were rising or falling when the forecast was made.

## Question 2: how much does R0 depend on the model chosen?

SIR and SEIR are fitted to four outbreaks with the same likelihood and search ranges. For each we
report the posterior of R0 and the AICc difference. Differences within 2 are treated as ties.

## Question 3: can the fitting method be trusted?

200 outbreaks are simulated from an SEIR model with known parameters and negative binomial noise, then
fitted. Correct 95% profile intervals should contain the truth about 95% of the time.

## Added after seeing the first results

The first run showed the neural network with about 44% less error than persistence, which was
suspicious. The cause is the baseline. Its spread comes from past *absolute* changes, so after a huge
wave its ranges reach down to zero, and a log-scale score punishes that heavily. A second baseline,
**scaled persistence**, takes its spread from the last 26 weeks of *percentage* changes instead.

It was added after the results were known, so it is reported separately as a check, not as part of the
original plan. The original comparison is reported unchanged. No other method was altered.
