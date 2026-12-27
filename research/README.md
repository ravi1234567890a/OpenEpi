# First study: results

Rules: [PROTOCOL.md](PROTOCOL.md). Code: `run_study.py`. Numbers: `results.json`. Not peer reviewed.

## 1. Forecasting COVID-19 cases

118 countries, 19 forecast dates from July 2021 to December 2022, 1 to 4 weeks ahead, 8,964 scored
forecasts per method. Values are weighted interval scores on log(1 + cases) divided by the baseline's;
below 1 is better. Brackets are 95% intervals across countries.

| Method | Against persistence (planned) | Against scaled persistence (added later) | Outcomes in 95% range |
| --- | --- | --- | --- |
| Trend | 0.87 (0.83–0.91) | 1.25 (1.22–1.29) | 78% |
| SIR | 0.94 (0.90–0.98) | 1.35 (1.29–1.40) | 62% |
| SEIR | 0.97 (0.93–1.01) | 1.39 (1.33–1.45) | 65% |
| Neural network | 0.56 (0.54–0.59) | 0.80 (0.79–0.82) | 88% |
| Combined | 0.72 (0.69–0.75) | 1.03 (1.00–1.06) | 82% |

- As planned, SIR counts as better than persistence and SEIR as no clear difference.
- That depends on the baseline. After large waves, persistence's ranges reach zero and score badly on a log
  scale. Against a baseline without that flaw, SIR and SEIR are clearly worse.
- On raw case counts the ranking changes again: SIR and SEIR are 6% and 8% worse than persistence but beat
  scaled persistence, whose upper ranges are very wide in big waves.
- Only the neural network beat both baselines on both scales.
- Every method was overconfident.

## 2. R0 depends on the model

| Outbreak | SIR | SEIR | AICc difference for SEIR |
| --- | --- | --- | --- |
| Influenza, English school, 1978 | 3.6 (2.9–4.6) | 6.5 (4.2–9.4) | −1.1 (tie) |
| Measles, Hagelloch, 1861 | 4.8 (2.2–6.0) | 5.7 (2.5–8.8) | −1.4 (tie) |
| Ebola, Kikwit, 1995 | 1.39 (1.28–1.49) | 1.83 (1.61–2.04) | −5.3 (SEIR) |
| Zika, Yap, 2007 | 1.45 (1.37–1.52) | 3.07 (2.56–3.38) | −1.9 (tie) |

For influenza and Zika the intervals barely overlap or do not overlap at all, yet the data do not favour
either model. An interval from one model understates what is really unknown.

Measles hit the upper limit for infectious period (20 days) and Zika the lower limit for initial infections, so treat
those two rows with extra care.

The measles values are much lower than the 12 to 18 usually quoted for measles (the catalogue uses 15). They
are not estimates of measles R0. The Hagelloch data list only the children who caught measles, so the fitted
population is the 188 cases themselves, and the models must explain an outbreak that infected everyone. No SIR
or SEIR run does that exactly, which is why the fit ran into its limits. Use this row to compare SIR with SEIR
on the same data, not to learn how contagious measles is.

The Ebola SEIR value, 1.83, matches Chowell et al. (2004), who used the same model, but other published
estimates for this outbreak run from 1.36 to 3.65 (Drake et al. 2015, *Emerg Infect Dis* 21(8), Table 2).

## 3. Can the fitting be trusted?

In 200 simulated outbreaks, 95% intervals held the true value 94% of the time for transmission rate and
infectious period and 91% for initial infections. Typical estimates were within 1% of the truth.

## Limits

- Simple models refitted to eight weeks of cases, not the richer models research groups use.
- Countries shared variants and timing, so the intervals are too narrow.
- Reported cases reflect testing as well as infection.
- Final revised counts were used, which forecasters at the time did not have.
- The neural network learned from 2020 to mid-2021 and was tested only on COVID-19 case forecasts, scored
  against final revised counts. Nothing here shows it would work for another disease, or in real time.
