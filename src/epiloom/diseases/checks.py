"""The check status of every value in the disease catalogue.

- ``checked``: read in the source by hand, with where the number is and what it says (R0 and
  incubation values listed in ``CHECKED``).
- ``database``: taken from epireview or epiparameterDB and rebuilt from those databases with
  identical results. The databases themselves were not re-read study by study.
- ``assumption``: no source gives a value; it was set from related values.
- ``unverified``: cited to a source that has not been checked yet.
"""

from __future__ import annotations

CHECKED_ON = "27 December 2026"
#: Every database value was rebuilt from epireview and epiparameterDB on this day, identically.
REBUILT_ON = "28 December 2026"
LESSLER = "Lessler et al. *Lancet Infect Dis* 2009, doi:10.1016/S1473-3099(09)70069-6"
LEE = "Lee et al. *BMC Infect Dis* 2013;13:446"
PINK = "CDC Pink Book (online edition)"

#: (disease, quantity) -> (source checked, where in it, what it says, result)
CHECKED = {
    ("covid_ancestral", "r0"): ("Liu, Gayle, Wilder-Smith, Rocklöv. *J Travel Med* 2020;27(2):taaa021", "Results", "Median 2.79 of 12 estimates (IQR 1.16; range 1.4 to 6.49)", "Citation fixed (was a severity paper). The 2.0 to 3.6 band is this project's choice"),
    ("covid_ancestral", "incubation_period"): ("Lauer et al. *Ann Intern Med* 2020;172:577-582", "Abstract", "Median 5.1 days", "Citation fixed; value matches"),
    ("covid_omicron", "r0"): ("Liu, Rocklöv. *J Travel Med* 2022;29(3):taac037", "Main text", "Average 9.5, range 5.5 to 24 (the abstract says 8.2)", "Citation and range fixed. The paper is inconsistent"),
    ("covid_omicron", "incubation_period"): ("Wu et al. *JAMA Netw Open* 2022;5(8):e2228008", "Results", "3.42 days (95% CI 2.88 to 3.96)", "Citation and value fixed"),
    ("measles", "r0"): ("Guerra et al. *Lancet Infect Dis* 2017;17:e420-e428", "Abstract", "58 estimates from 18 studies; they vary more than the often cited 12 to 18", "Matches the textbook range the review discusses; 15 is its middle, not a value from the review"),
    ("measles", "incubation_period"): (LESSLER + "; " + PINK + " ch. 13", "Lessler: abstract, Table 3. Pink Book: Clinical Features", "Lessler: median 12.5 days (11.8 to 13.3). Pink Book: 11 to 12 days to prodrome, 14 to rash (7 to 21)", "Fixed from 13"),
    ("influenza_seasonal", "r0"): ("Biggerstaff et al. *BMC Infect Dis* 2014;14:480", "Abstract", "Median 1.28 (IQR 1.19 to 1.37)", "Matches"),
    ("influenza_seasonal", "incubation_period"): (LESSLER, "Abstract, Table 3", "Influenza A 1.4 days (1.3 to 1.5); 1.9 (1.8 to 2.0) without one experimental study", "Citation fixed (was a serial-interval review); value matches the second figure"),
    ("influenza_h1n1_2009", "r0"): ("Biggerstaff et al. 2014", "Abstract", "Median 1.46 (IQR 1.30 to 1.70)", "Matches"),
    ("influenza_1918", "r0"): ("Mills, Robins, Lipsitch. *Nature* 2004;432:904-906", "Main text", "Median 2 across 45 cities (IQR 1.7 to 2.3)", "Matches. Biggerstaff et al. give 1.80 (IQR 1.47 to 2.27)"),
    ("smallpox", "r0"): ("Gani, Leach. *Nature* 2001;414:748-751", "Abstract", "Between 3.5 and 6", "Upper end fixed from 7 to 6"),
    ("sars_2003", "r0"): ("Riley et al. *Science* 2003;300:1961-1966", "p. 1963", "2.7 (95% CI 2.2 to 3.7), excluding superspreading events", "Matches"),
    ("sars_2003", "incubation_period"): (LESSLER, "Abstract, Table 3", "Median 4.0 days (3.6 to 4.4)", "Fixed from 5.0 (Riley et al. give no number)"),
    ("diphtheria", "r0"): ("Truelove et al. *Clin Infect Dis* 2020;71:89-97", "Abstract; Results", "1.7 to 4.3 across 23 outbreaks, median 2.6", "Matches"),
    ("diphtheria", "incubation_period"): ("Truelove et al. 2020", "Abstract; Results (Clinical Course)", "Median 1.4 days (95% CrI 1.0 to 1.9)", "Fixed from 3.0 days"),
    ("cholera", "r0"): ("Mukandavire et al. *PNAS* 2011;108:8767-8772", "Abstract; Table 2", "Provinces 1.11 to 2.72; Zimbabwe overall 1.15", "Range matches; 2.0 is this project's choice within it"),
    ("norovirus", "r0"): ("Gaythorpe et al. *Epidemiol Infect* 2018, doi:10.1017/S0950268817002692", "Discussion", "1.1 to 7.2; population-based estimates around 2", "Range matches; 2.5 is this project's choice within it"),
    ("norovirus", "incubation_period"): (LEE, "Abstract", "Median 1.2 days (1.1 to 1.2)", "Citation fixed (Gaythorpe et al. give none); value matches"),
    ("rotavirus", "incubation_period"): (LEE, "Abstract", "Median 2.0 days (1.4 to 2.4)", "Citation fixed (was a WHO fact sheet); value matches"),
    ("tuberculosis", "r0"): ("Ma et al. *Epidemiol Infect* 2018;146:1478-1494", "Abstract", "0.24 (the Netherlands) to 4.3 (China, 2012)", "Range fixed from 0.6 to 10; 2.0 is this project's choice within it"),
    ("malaria", "r0"): ("Smith et al. *PLoS Biol* 2007;5:e42", "Abstract; Results", "Around 1 to more than 3,000; median 115 (IQR 30 to 815)", "Range matches. Value capped at 50, the interface's maximum; these models have no mosquitoes"),
    ("hepatitis_a", "incubation_period"): (PINK + " ch. 9", "Clinical Features", "About 28 days (15 to 50)", "Matches"),
    ("meningococcus", "incubation_period"): (PINK + " ch. 14", "Clinical Features", "Typically 3 to 4 days (1 to 10)", "Lower end fixed from 2 to 1"),
    ("mumps", "incubation_period"): (PINK + " ch. 15", "Clinical Features", "Usually 16 to 18 days (12 to 25)", "Matches"),
    ("pertussis", "incubation_period"): (PINK + " ch. 16", "Clinical Features", "Commonly 7 to 10 days (4 to 21)", "Lower end fixed from 5 to 4"),
    ("polio", "incubation_period"): (PINK + " ch. 18", "Clinical Features", "3 to 6 days nonparalytic; usually 7 to 21 to paralysis; no average", "Range matches; 10 is this project's choice"),
    ("rubella", "incubation_period"): (PINK + " ch. 20", "Clinical Features", "Average 14 days (12 to 23)", "Fixed from 17"),
    ("varicella", "incubation_period"): (PINK + " ch. 22", "Clinical Features", "14 to 16 days (10 to 21)", "Matches"),
}
#: Values from epiparameterDB that also match a paper read by hand.
ALSO = {k: (LESSLER, "Table 3") for k in ("adenovirus", "rsv", "rhinovirus", "parainfluenza")}

STATUSES = ("checked", "database", "assumption", "unverified")
LABELS = {"checked": "Checked", "database": "Checked against the database",
          "assumption": "Assumption", "unverified": "Unverified"}


def status(key: str, field: str, value: dict) -> dict:
    """The check status of one catalogue value, with what was checked where."""
    if (key, field) in CHECKED:
        src, where, says, result = CHECKED[(key, field)]
        return {"status": "checked", "label": LABELS["checked"], "against": src, "where": where,
                "says": says, "result": result, "on": CHECKED_ON}
    if value["evidence"] in ("systematic review", "published study"):
        db = "epireview" if value["evidence"] == "systematic review" else "epiparameterDB"
        out = {"status": "database", "label": LABELS["database"], "against": db,
               "result": f"Rebuilt from {db} on {REBUILT_ON}; identical", "on": REBUILT_ON}
        if field == "incubation_period" and key in ALSO:
            out["also"] = f"{ALSO[key][0]}, {ALSO[key][1]}"
        return out
    if value["evidence"] == "assumption":
        return {"status": "assumption", "label": LABELS["assumption"],
                "result": value.get("note") or "Set from related values"}
    return {"status": "unverified", "label": LABELS["unverified"],
            "result": "Cited to a source that has not been checked yet; treat with care"}
