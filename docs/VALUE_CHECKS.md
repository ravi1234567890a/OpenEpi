# Checked disease values

R0 and incubation values checked against their sources on 27 December 2026, starting with the
diseases the models are most likely to be used for. "Where" says where in the source the value is.
Values not listed here have not been checked; treat curated values as unverified until they are.

| Disease | Quantity | Catalogue | Source checked | Where | Source says | Result |
| --- | --- | --- | --- | --- | --- | --- |
| COVID-19 (2020 virus) | R0 | 2.8 (2.0 to 3.6) | Liu, Gayle, Wilder-Smith, Rocklöv. *J Travel Med* 2020;27(2):taaa021 | Results | Median 2.79 of 12 estimates (IQR 1.16; range 1.4 to 6.49) | **Citation fixed.** Was cited to Verity et al. 2020, a severity paper that does not estimate R0. Value kept; the 2.0 to 3.6 band is this project's choice |
| COVID-19 (2020 virus) | Incubation | 5.1 days | Lauer et al. *Ann Intern Med* 2020;172:577-582 | Abstract | Median 5.1 days | **Citation fixed** (was Verity et al.). Value matches |
| COVID-19 (2020 virus) | Immunity, vaccine efficacy | 1 year, 0.9 | Levin et al. *Eur J Epidemiol* 2020 | Whole paper | An infection fatality paper; gives neither | **Marked as assumptions** |
| COVID-19 (Omicron) | R0 | 9.5 (was 5.0 to 14.0, now 5.5 to 24) | Liu, Rocklöv. *J Travel Med* 2022;29(3):taac037 | Main text | Average 9.5, range 5.5 to 24 (the abstract says 8.2) | **Citation and range fixed.** Was cited to Verity et al. 2020, which predates Omicron. The paper itself is inconsistent |
| COVID-19 (Omicron) | Incubation | 3.4 → 3.42 days | Wu et al. *JAMA Netw Open* 2022;5(8):e2228008 | Results | 3.42 days (95% CI 2.88 to 3.96) | **Citation fixed** (was Verity et al.) |
| COVID-19 (Omicron) | Latent, infectious, asymptomatic, fatality, immunity, vaccine | | Verity 2020; Levin 2020 | | Both predate Omicron | **Marked as assumptions** |
| Measles | R0 | 15 (12 to 18) | Guerra et al. *Lancet Infect Dis* 2017;17:e420-e428 | Abstract | 58 estimates from 18 studies; "estimates vary more than the often cited range of 12–18" | **Note corrected.** The old note gave a range and median that could not be confirmed from the review. 15 is the middle of the textbook range, not a value from the review |
| Measles | Incubation | 13 → 11.5 days | CDC Pink Book, chapter 13 | Clinical Features | Exposure to prodrome 11 to 12 days; to rash 14 days (7 to 21) | **Fixed.** The catalogue's incubation is time to first symptoms, which is the prodrome |
| Influenza (seasonal) | R0 | 1.28 (1.19 to 1.37) | Biggerstaff et al. *BMC Infect Dis* 2014;14:480 | Abstract | Median 1.28 (IQR 1.19 to 1.37) | Matches |
| Influenza (2009 pandemic) | R0 | 1.46 (1.3 to 1.7) | Biggerstaff et al. 2014 | Abstract | Median 1.46 (IQR 1.30 to 1.70) | Matches |
| Influenza (1918) | R0 | 2.0 (1.5 to 3.0) | Mills, Robins, Lipsitch. *Nature* 2004;432:904-906 | Main text | Median 2 across 45 cities (IQR 1.7 to 2.3) | Matches. Biggerstaff et al. give a median of 1.80 (IQR 1.47 to 2.27) for 1918 |
| Smallpox | R0 | 5.0 (3.5 to 7.0 → 6.0) | Gani, Leach. *Nature* 2001;414:748-751 | Abstract | Between 3.5 and 6 | **Upper end fixed** |
| SARS (2003) | R0 | 2.7 (2.2 to 3.7) | Riley et al. *Science* 2003;300:1961-1966 | p. 1963 | 2.7 (95% CI 2.2 to 3.7), excluding superspreading events | Matches |
| SARS (2003) | Incubation | 5.0 days | Riley et al. 2003 | p. 1962, Fig. 1D | Shows the distribution, gives no number | **Marked as an assumption** until checked against a paper that reports one |
| Ebola | R0 | 1.76 (1.29 to 2.05) | epireview systematic review (Imperial College) | Database | Median of extracted estimates | Not rechecked: taken from the database as published |

## Not checked yet

- **Anderson and May (1991)**, the source for mumps, pertussis, polio, rubella and varicella R0: the
  book is not available online, so these were not checked.
- **Influenza incubation periods** (1.9 to 2.0 days) are cited to Vink et al. 2014, a review of
  serial intervals, not incubation periods. Lessler et al. (2009) is the usual source; it could not
  be opened from here.
- The other curated values (latent and infectious periods, fatality, asymptomatic share) for the
  diseases above.
