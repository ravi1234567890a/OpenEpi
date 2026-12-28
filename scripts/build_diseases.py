"""Build the disease catalogue.

    pip install -e ".[dev]" && python scripts/build_diseases.py

Values come from three places, and every number keeps the source it came from:

1. epiparameterDB (CC0): delay distributions from published studies.
2. epireview (MIT code, CC0 data): parameters extracted from systematic reviews by Imperial College
   London. Where several studies report the same quantity, the median across studies is taken and
   the number of studies is recorded.
3. CURATED below: values read from the literature by hand, each with its citation, for diseases the
   first two do not cover. These were transcribed by hand and should be checked against the cited
   source before being used in research.

Nothing here is an official recommendation. Every value is a starting point that the user can change.
"""

import io
import json
import statistics
import urllib.request
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src/epiloom/diseases/catalog.json"
EPIPARAM = ("https://raw.githubusercontent.com/epiverse-trace/epiparameterDB/main/inst/extdata/"
            "parameters.json")
EPIREVIEW = "https://raw.githubusercontent.com/mrc-ide/epireview/main/inst/extdata/{}"

#: How infection spreads. Only "respiratory" and "contact" spread person to person in these models.
ROUTES = {
    "respiratory": "Breathing, coughing and sneezing, including droplets and aerosols.",
    "contact": "Close physical contact or body fluids.",
    "faecal_oral": "Contaminated food, water or hands.",
    "vector": "Carried by mosquitoes or other insects. Only the 'SEIR with mosquitoes' model has "
              "insects in it; treat results from the other models as a rough analogy only.",
    "sexual": "Sexual contact. Spread depends on partnership patterns these models do not have.",
    "animal": "Caught from animals. Person-to-person spread is limited or absent.",
}

A = "Anderson RM, May RM. Infectious Diseases of Humans. Oxford University Press, 1991."
PINK = ("CDC. Epidemiology and Prevention of Vaccine-Preventable Diseases (Pink Book), 14th ed., 2021.")
BIG = ("Biggerstaff M, Cauchemez S, Reed C, Gambhir M, Finelli L. Estimates of the reproduction "
       "number for seasonal, pandemic, and zoonotic influenza: a systematic review. "
       "BMC Infect Dis 2014;14:480.")
GUERRA = ("Guerra FM, Bolotin S, Lim G, et al. The basic reproduction number (R0) of measles: "
          "a systematic review. Lancet Infect Dis 2017;17:e420-e428.")
VINK = ("Vink MA, Bootsma MCJ, Wallinga J. Serial intervals of respiratory infectious diseases: "
        "a systematic review and analysis. Am J Epidemiol 2014;180:865-875.")
LEVIN = ("Levin AT, Hanage WP, Owusu-Boaitey N, et al. Assessing the age specificity of infection "
         "fatality rates for COVID-19. Eur J Epidemiol 2020;35:1123-1138.")
VERITY = ("Verity R, Okell LC, Dorigatti I, et al. Estimates of the severity of coronavirus "
          "disease 2019: a model-based analysis. Lancet Infect Dis 2020;20:669-677.")
GANI = ("Gani R, Leach S. Transmission potential of smallpox in contemporary populations. "
        "Nature 2001;414:748-751.")
MILLS = ("Mills CE, Robins JM, Lipsitch M. Transmissibility of 1918 pandemic influenza. "
         "Nature 2004;432:904-906.")
RILEY = ("Riley S, Fraser C, Donnelly CA, et al. Transmission dynamics of the etiological agent of "
         "SARS in Hong Kong. Science 2003;300:1961-1966.")
TRUELOVE = ("Truelove SA, Keegan LT, Moss WJ, et al. Clinical and epidemiological aspects of "
            "diphtheria: a systematic review. Clin Infect Dis 2020;71:89-97.")
MA = ("Ma Y, Horsburgh CR, White LF, Jenkins HE. Quantifying TB transmission: a systematic review "
      "of reproduction number and serial interval estimates. Epidemiol Infect 2018;146:1478-1494.")
SMITH = ("Smith DL, McKenzie FE, Snow RW, Hay SI. Revisiting the basic reproductive number for "
         "malaria and its implications for malaria control. PLoS Biol 2007;5:e42.")
LLOYD = ("Lloyd-Smith JO, Schreiber SJ, Kopp PE, Getz WM. Superspreading and the effect of "
         "individual variation on disease emergence. Nature 2005;438:355-359.")
FENNER = ("Fenner F, Henderson DA, Arita I, Jezek Z, Ladnyi ID. Smallpox and its Eradication. "
          "World Health Organization, 1988.")
LIU2020 = ("Liu Y, Gayle AA, Wilder-Smith A, Rocklov J. The reproductive number of COVID-19 is "
           "higher compared to SARS coronavirus. J Travel Med 2020;27(2):taaa021. Median of 12 "
           "estimates 2.79 (IQR 1.16; range 1.4 to 6.49).")
LIU2022 = ("Liu Y, Rocklov J. The effective reproductive number of the Omicron variant of "
           "SARS-CoV-2 is several times relative to Delta. J Travel Med 2022;29(3):taac037. Text "
           "gives an average basic reproduction number of 9.5, range 5.5 to 24; the abstract "
           "gives 8.2, so the paper is not consistent.")
LAUER = ("Lauer SA, Grantz KH, Bi Q, et al. The incubation period of coronavirus disease 2019 "
         "(COVID-19) from publicly reported confirmed cases: estimation and application. "
         "Ann Intern Med 2020;172:577-582. Median 5.1 days.")
WU2022 = ("Wu Y, Kang L, Guo Z, et al. Incubation period of COVID-19 caused by unique SARS-CoV-2 "
          "strains: a systematic review and meta-analysis. JAMA Netw Open 2022;5(8):e2228008. "
          "Omicron 3.42 days (95% CI 2.88 to 3.96).")
LESSLER = ("Lessler et al. Incubation periods of acute respiratory viral infections: a systematic "
           "review. The Lancet Infectious Diseases 2009. doi:10.1016/S1473-3099(09)70069-6")
LEE2013 = ("Lee RM, Lessler J, Lee RA, et al. Incubation periods of viral gastroenteritis: a "
           "systematic review. BMC Infect Dis 2013;13:446. doi:10.1186/1471-2334-13-446")
NOT_FOUND = ("No value for this was found in the sources above. Set from the related values; "
             "change it before relying on it.")
ENDO = ("Endo A, Abbott S, Kucharski AJ, Funk S. Estimating the overdispersion in COVID-19 "
        "transmission using outbreak sizes outside China. Wellcome Open Res 2020;5:67.")


def v(value, source, low=None, high=None, note=None, kind="curated"):
    return {"value": value, "low": low, "high": high, "source": source, "evidence": kind,
            **({"note": note} if note else {})}


#: Hand-entered diseases. Periods are in days. "cfr" is deaths per symptomatic case.
CURATED = {
    "measles": dict(
        name="Measles", pathogen="Measles morbillivirus", route="respiratory",
        notes="One of the most contagious human diseases. Immunity after infection is lifelong.",
        r0=v(15, GUERRA, 12, 18, "The review (58 estimates from 18 studies) found that estimates vary "
             "more than the often cited 12 to 18; 15 is the middle of that textbook range, not a "
             "value from the review."),
        latent_period=v(10, PINK, 7, 12, "Rash appears about 14 days after exposure; people are "
                        "infectious from about 4 days before the rash."),
        infectious_period=v(8, PINK, 6, 10),
        incubation_period=v(12.5, LESSLER, 7, 21, "Lessler et al. 2009, abstract and Table 3: median 12.5 days (11.8 to 13.3) to first symptoms. The Pink Book (chapter 13) gives 11 to 12 days to prodrome, 14 to rash."),
        cfr=v(0.0015, PINK, 0.0001, 0.05, "About 1-3 per 1,000 cases in high-income countries, but "
              "far higher where malnutrition and poor access to care are common."),
        asymptomatic_fraction=v(0.02, PINK, 0.0, 0.05),
        dispersion_k=v(0.5, LLOYD, 0.2, 1.0, "Not well established for measles; this is a generic "
                       "value for a highly transmissible airborne infection."),
        immunity_years=v(None, PINK, note="Lifelong after infection."),
        vaccine_efficacy=v(0.97, PINK, 0.93, 0.99, "Two doses."),
    ),
    "influenza_seasonal": dict(
        name="Influenza (seasonal)", pathogen="Influenza A/B", route="respiratory",
        notes="Changes every year, so previous immunity only partly protects.",
        r0=v(1.28, BIG, 1.19, 1.37, "Median of published estimates for seasonal influenza."),
        latent_period=v(1.0, VINK, 0.5, 2.0),
        infectious_period=v(3.8, BIG, 2.0, 6.0),
        incubation_period=v(1.9, LESSLER, 1.0, 4.0, "Lessler et al. 2009, abstract and Table 3: influenza A median 1.4 days (1.3 to 1.5), or 1.9 (1.8 to 2.0) without the one experimental study."),
        cfr=v(0.001, PINK, 0.0001, 0.01, "Strongly dependent on age."),
        asymptomatic_fraction=v(0.33, BIG, 0.1, 0.5),
        dispersion_k=v(1.0, LLOYD, 0.5, 2.0),
        immunity_years=v(2.0, PINK, 0.5, 5.0, "Against the same strain; new strains evade it."),
        vaccine_efficacy=v(0.45, PINK, 0.2, 0.6, "Varies by season and match to circulating strains."),
        severity_by_age=("exponential", 2.5e-5, 0.055, "Deaths rise sharply with age; this curve is "
                         "fitted to the usual pattern of influenza mortality, not to one study."),
    ),
    "influenza_1918": dict(
        name="Influenza (1918 pandemic)", pathogen="Influenza A/H1N1 (1918)", route="respiratory",
        notes="The 1918 pandemic killed an unusually high share of young adults.",
        r0=v(2.0, MILLS, 1.5, 3.0, "Estimated from mortality data in US cities."),
        latent_period=v(1.0, MILLS, 0.5, 2.0),
        infectious_period=v(3.0, MILLS, 2.0, 5.0),
        incubation_period=v(2.0, NOT_FOUND, 1.0, 4.0, kind="assumption", note="Set from influenza A in general (Lessler et al. 2009, Table 3: 1.4 to 1.9 days); no estimate for this strain was checked. Earlier cited to Vink et al. 2014, a review of serial intervals."),
        cfr=v(0.025, MILLS, 0.01, 0.1),
        asymptomatic_fraction=v(0.3, BIG, 0.1, 0.5),
        dispersion_k=v(1.0, LLOYD, 0.5, 2.0),
        immunity_years=v(None, MILLS, note="Assumed lasting against the same strain."),
        vaccine_efficacy=v(0.0, MILLS, note="No vaccine existed."),
    ),
    "influenza_h1n1_2009": dict(
        name="Influenza (2009 pandemic)", pathogen="Influenza A/H1N1pdm09", route="respiratory",
        notes="Spread worldwide in 2009 but was mild for most people.",
        r0=v(1.46, BIG, 1.3, 1.7, "Median of published estimates for the 2009 pandemic."),
        latent_period=v(1.0, VINK, 0.5, 2.0), infectious_period=v(4.0, BIG, 2.0, 6.0),
        incubation_period=v(2.0, NOT_FOUND, 1.0, 4.0, kind="assumption", note="Set from influenza A in general (Lessler et al. 2009, Table 3: 1.4 to 1.9 days); no estimate for this strain was checked. Earlier cited to Vink et al. 2014, a review of serial intervals."), cfr=v(0.0002, BIG, 0.0001, 0.001),
        asymptomatic_fraction=v(0.35, BIG, 0.2, 0.5), dispersion_k=v(1.0, LLOYD, 0.5, 2.0),
        immunity_years=v(5.0, PINK, 2.0, 10.0), vaccine_efficacy=v(0.6, PINK, 0.4, 0.8),
    ),
    "smallpox": dict(
        name="Smallpox", pathogen="Variola major", route="respiratory",
        notes="Eradicated in 1980. Of interest because of its history and deliberate-release planning.",
        r0=v(5.0, GANI, 3.5, 6.0, "Abstract: R0 between 3.5 and 6."), latent_period=v(12.0, FENNER, 10.0, 14.0),
        infectious_period=v(9.0, FENNER, 7.0, 12.0), incubation_period=v(12.0, FENNER, 7.0, 17.0),
        cfr=v(0.3, FENNER, 0.2, 0.4, "Variola major in unvaccinated people."),
        asymptomatic_fraction=v(0.0, FENNER, note="Infection almost always caused visible disease."),
        dispersion_k=v(0.37, LLOYD, 0.2, 1.0, "Estimated from outbreak data."),
        immunity_years=v(None, FENNER, note="Lifelong after infection."),
        vaccine_efficacy=v(0.95, FENNER, 0.9, 0.99),
    ),
    "sars_2003": dict(
        name="SARS (2003)", pathogen="SARS-CoV-1", route="respiratory",
        notes="Contained in 2003. Spread was driven by a few superspreading events.",
        r0=v(2.7, RILEY, 2.2, 3.7), latent_period=v(4.0, RILEY, 2.0, 7.0),
        infectious_period=v(7.0, RILEY, 5.0, 10.0), incubation_period=v(4.0, LESSLER, 2.0, 10.0, "Lessler et al. 2009, abstract and Table 3: median 4.0 days (3.6 to 4.4)."),
        cfr=v(0.1, RILEY, 0.07, 0.15), asymptomatic_fraction=v(0.05, RILEY, 0.0, 0.2),
        dispersion_k=v(0.16, LLOYD, 0.1, 0.3, "Strong superspreading."),
        immunity_years=v(3.0, RILEY, 1.0, 10.0), vaccine_efficacy=v(0.0, RILEY, note="No licensed vaccine."),
    ),
    "covid_ancestral": dict(
        name="COVID-19 (2020 virus)", pathogen="SARS-CoV-2 (ancestral)", route="respiratory",
        notes="The virus as it spread in early 2020, before vaccines and before later variants.",
        r0=v(2.8, LIU2020, 2.0, 3.6, "2.8 is the median of the review; the "
             "2.0 to 3.6 band is this project's choice."), latent_period=v(3.0, VERITY, 2.0, 5.0),
        infectious_period=v(7.0, VERITY, 5.0, 10.0), incubation_period=v(5.1, LAUER, 4.0, 7.0),
        cfr=v(0.01, LEVIN, 0.005, 0.02, "Deaths per infection, averaged over all ages."),
        asymptomatic_fraction=v(0.3, VERITY, 0.15, 0.45),
        dispersion_k=v(0.1, ENDO, 0.05, 0.2, "About 10% of cases caused 80% of transmission."),
        immunity_years=v(1.0, NOT_FOUND, 0.5, 3.0, kind="assumption"),
        vaccine_efficacy=v(0.9, NOT_FOUND, 0.7, 0.95, kind="assumption"),
        severity_by_age=("exponential", 5.37e-6, 0.1207, "Levin et al. fitted "
                         "log10(IFR percent) = -3.27 + 0.0524 x age, which is this curve exactly: "
                         "0.046% at 45, 4.6% at 75, 15% at 85."),
    ),
    "covid_omicron": dict(
        name="COVID-19 (Omicron)", pathogen="SARS-CoV-2 (B.1.1.529)", route="respiratory",
        notes="Far more transmissible than the 2020 virus and better at evading immunity, but less "
              "severe for each infection.",
        r0=v(9.5, LIU2022, 5.5, 24.0, "Estimates vary widely and depend on existing immunity."),
        latent_period=v(2.0, NOT_FOUND, 1.0, 3.0, kind="assumption"),
        infectious_period=v(5.0, NOT_FOUND, 3.0, 8.0, kind="assumption"),
        incubation_period=v(3.42, WU2022, 2.0, 5.0),
        cfr=v(0.001, NOT_FOUND, 0.0003, 0.003, kind="assumption"),
        asymptomatic_fraction=v(0.4, NOT_FOUND, 0.25, 0.6, kind="assumption"), dispersion_k=v(0.3, ENDO, 0.1, 0.6),
        immunity_years=v(0.5, NOT_FOUND, 0.25, 1.5, kind="assumption"),
        vaccine_efficacy=v(0.5, NOT_FOUND, 0.2, 0.7, kind="assumption", note=
                                                                    "Against infection; higher against severe disease."),
        severity_by_age=("exponential", 5.37e-7, 0.1207, "The same shape as the 2020 virus, shifted down "
                         "roughly tenfold, as reported for Omicron."),
    ),
    "pertussis": dict(
        name="Whooping cough", pathogen="Bordetella pertussis", route="respiratory",
        notes="Most dangerous for babies. Vaccine protection fades over years.",
        r0=v(14.0, A, 12.0, 17.0), latent_period=v(7.0, PINK, 5.0, 10.0),
        infectious_period=v(21.0, PINK, 14.0, 28.0), incubation_period=v(9.0, PINK, 4.0, 21.0, "Pink Book chapter 16, Clinical Features: commonly 7 to 10 days, range 4 to 21."),
        cfr=v(0.002, PINK, 0.0005, 0.01, "Much higher in infants under 6 months."),
        asymptomatic_fraction=v(0.2, PINK, 0.1, 0.4), dispersion_k=v(0.5, LLOYD, 0.2, 1.0),
        immunity_years=v(10.0, PINK, 4.0, 20.0), vaccine_efficacy=v(0.85, PINK, 0.7, 0.9),
    ),
    "mumps": dict(
        name="Mumps", pathogen="Mumps orthorubulavirus", route="respiratory",
        notes="Outbreaks still happen in vaccinated young adults as protection fades.",
        r0=v(11.0, A, 10.0, 12.0), latent_period=v(16.0, PINK, 12.0, 20.0),
        infectious_period=v(8.0, PINK, 6.0, 10.0), incubation_period=v(17.0, PINK, 12.0, 25.0),
        cfr=v(0.0001, PINK, 0.0, 0.001), asymptomatic_fraction=v(0.2, PINK, 0.15, 0.3),
        dispersion_k=v(0.5, LLOYD, 0.2, 1.0), immunity_years=v(None, PINK, note="Usually lifelong."),
        vaccine_efficacy=v(0.88, PINK, 0.66, 0.95),
    ),
    "rubella": dict(
        name="Rubella", pathogen="Rubella virus", route="respiratory",
        notes="Mild in children, but causes severe birth defects if caught in early pregnancy.",
        r0=v(6.5, A, 6.0, 7.0), latent_period=v(10.0, PINK, 7.0, 14.0),
        infectious_period=v(11.0, PINK, 7.0, 14.0), incubation_period=v(14.0, PINK, 12.0, 23.0, "Pink Book chapter 20, Clinical Features: average 14 days, range 12 to 23."),
        cfr=v(0.0001, PINK, 0.0, 0.001), asymptomatic_fraction=v(0.3, PINK, 0.2, 0.5),
        dispersion_k=v(0.5, LLOYD, 0.2, 1.0), immunity_years=v(None, PINK, note="Lifelong."),
        vaccine_efficacy=v(0.97, PINK, 0.9, 0.99),
    ),
    "varicella": dict(
        name="Chickenpox", pathogen="Varicella-zoster virus", route="respiratory",
        notes="Stays in the body for life and can return later as shingles, which is not modelled here.",
        r0=v(11.0, A, 10.0, 12.0), latent_period=v(12.0, PINK, 10.0, 15.0),
        infectious_period=v(7.0, PINK, 5.0, 9.0), incubation_period=v(14.0, PINK, 10.0, 21.0),
        cfr=v(0.0001, PINK, 0.0, 0.001), asymptomatic_fraction=v(0.05, PINK, 0.0, 0.15),
        dispersion_k=v(0.5, LLOYD, 0.2, 1.0), immunity_years=v(None, PINK, note="Lifelong."),
        vaccine_efficacy=v(0.92, PINK, 0.8, 0.98),
    ),
    "polio": dict(
        name="Polio", pathogen="Poliovirus", route="faecal_oral",
        notes="Most infections cause no symptoms, and about 1 in 200 cause paralysis.",
        r0=v(6.0, A, 5.0, 7.0), latent_period=v(4.0, PINK, 3.0, 6.0),
        infectious_period=v(20.0, PINK, 14.0, 35.0), incubation_period=v(10.0, PINK, 7.0, 21.0, "Pink Book chapter 18, Clinical Features: 3 to 6 days for nonparalytic polio; usually 7 to 21 days to paralysis. No average is given; 10 is this project's choice."),
        cfr=v(0.001, PINK, 0.0005, 0.01, "Deaths among all infections; among paralytic cases 5-10%."),
        asymptomatic_fraction=v(0.95, PINK, 0.9, 0.99),
        dispersion_k=v(0.5, LLOYD, 0.2, 1.0), immunity_years=v(None, PINK, note="Lifelong, for the "
                                                               "same type of poliovirus."),
        vaccine_efficacy=v(0.95, PINK, 0.9, 0.99),
    ),
    "diphtheria": dict(
        name="Diphtheria", pathogen="Corynebacterium diphtheriae", route="respiratory",
        notes="Rare where vaccination is high, but returns during conflicts and vaccination gaps.",
        r0=v(2.6, TRUELOVE, 1.7, 4.3, "Truelove et al., Results: R0 ranged from 1.7 to 4.3 across 23 outbreaks (median 2.6)."), latent_period=v(2.0, TRUELOVE, 1.0, 4.0),
        infectious_period=v(14.0, TRUELOVE, 7.0, 21.0), incubation_period=v(1.4, TRUELOVE, 1.0, 1.9, "Truelove et al., Results (Clinical Course): median 1.4 days (95% CrI 1.0 to 1.9) from infection to prodromal symptoms."),
        cfr=v(0.1, TRUELOVE, 0.05, 0.3, "Without antitoxin; lower with treatment."),
        asymptomatic_fraction=v(0.5, TRUELOVE, 0.3, 0.7), dispersion_k=v(0.5, LLOYD, 0.2, 1.0),
        immunity_years=v(10.0, PINK, 5.0, 20.0), vaccine_efficacy=v(0.87, TRUELOVE, 0.8, 0.95),
    ),
    "tuberculosis": dict(
        name="Tuberculosis", pathogen="Mycobacterium tuberculosis", route="respiratory",
        notes="Usually slow: most infected people never become ill, and those who do may take years. "
              "A model with a few-day infectious period fits it badly.",
        r0=v(2.0, MA, 0.24, 4.3, "Ma et al., abstract: estimates ranged from 0.24 (the Netherlands) to 4.3 (China, 2012). 2.0 is this project's choice within that range."), latent_period=v(180.0, MA, 30.0, 3650.0),
        infectious_period=v(365.0, MA, 90.0, 1095.0), incubation_period=v(180.0, NOT_FOUND, 21.0, 3650.0, kind="assumption", note="Earlier cited to Ma et al. 2018, which reports reproduction numbers and serial intervals (0.57 to 1.65 years), not an incubation period."),
        cfr=v(0.15, MA, 0.05, 0.5, "With treatment; around 50% without."),
        asymptomatic_fraction=v(0.9, MA, 0.8, 0.95, "Most infections never become active disease."),
        dispersion_k=v(0.25, LLOYD, 0.1, 0.5), immunity_years=v(None, MA, note="Partial at best; "
                                                                "reinfection happens."),
        vaccine_efficacy=v(0.5, PINK, 0.0, 0.8, "BCG, mainly against severe disease in children."),
    ),
    "malaria": dict(
        name="Malaria", pathogen="Plasmodium falciparum", route="vector",
        notes="Carried by mosquitoes. These models have no mosquitoes, so results are only an analogy.",
        r0=v(50.0, SMITH, 1.0, 3000.0, "Smith et al., abstract: from around one to more than 3,000; Results: median 115 (IQR 30 to 815) across 121 populations. Capped here at 50, the largest R0 the interface allows; these models have no mosquitoes, so treat malaria results as an analogy only."),
        latent_period=v(14.0, SMITH, 10.0, 21.0), infectious_period=v(180.0, SMITH, 30.0, 365.0),
        incubation_period=v(12.0, SMITH, 7.0, 30.0, "Not found in the abstract of Smith et al. 2007, a paper about R0; unverified."), cfr=v(0.002, SMITH, 0.001, 0.2),
        asymptomatic_fraction=v(0.5, SMITH, 0.2, 0.8), dispersion_k=v(0.5, LLOYD, 0.1, 1.0),
        immunity_years=v(1.0, SMITH, 0.5, 5.0, "Partial immunity that fades without exposure."),
        vaccine_efficacy=v(0.35, SMITH, 0.2, 0.6),
    ),
}


GAYTHORPE = ("Gaythorpe KAM, Trotter CL, Lopman B, Steele M, Conlan AJK. Norovirus transmission "
             "dynamics: a modelling review. Epidemiol Infect 2018;146:147-158.")
MUKANDAVIRE = ("Mukandavire Z, Liao S, Wang J, Gaff H, Smith DL, Morris JG. Estimating the "
               "reproductive numbers for the 2008-2009 cholera outbreaks in Zimbabwe. "
               "PNAS 2011;108:8767-8772.")
HOLLINGSWORTH = ("Hollingsworth TD, Anderson RM, Fraser C. HIV-1 transmission, by stage of "
                 "infection. J Infect Dis 2008;198:687-693.")
WHO = "World Health Organization disease fact sheets (who.int), general clinical description."

CURATED_EXTRA = {
    "norovirus": dict(
        name="Norovirus", pathogen="Norovirus", route="faecal_oral",
        notes="Causes winter vomiting outbreaks in schools, ships and hospitals. Very few virus "
              "particles are needed to infect someone.",
        r0=v(2.5, GAYTHORPE, 1.1, 7.2, "Gaythorpe et al., Discussion: estimates varied from 1.1 to 7.2; population-based estimates are around 2. 2.5 is this project's choice within that range."),
        latent_period=v(1.0, GAYTHORPE, 0.5, 2.0), infectious_period=v(2.0, GAYTHORPE, 1.0, 4.0),
        incubation_period=v(1.2, LEE2013, 0.5, 2.0, "Lee et al. 2013: median 1.2 days (95% CI 1.1 to 1.2). Earlier cited to Gaythorpe et al., which gives no incubation period."), cfr=v(0.0001, WHO, 0.0, 0.001),
        asymptomatic_fraction=v(0.3, GAYTHORPE, 0.1, 0.5), dispersion_k=v(0.3, LLOYD, 0.1, 1.0),
        immunity_years=v(0.5, GAYTHORPE, 0.2, 2.0), vaccine_efficacy=v(0.0, WHO, note="No licensed vaccine."),
    ),
    "cholera": dict(
        name="Cholera", pathogen="Vibrio cholerae", route="faecal_oral",
        notes="Spreads through contaminated water. Deadly without rehydration, survivable with it.",
        r0=v(2.0, MUKANDAVIRE, 1.1, 2.7, "Mukandavire et al., abstract and Table 2: provinces from 1.11 to 2.72; Zimbabwe overall 1.15 (1.08 to 1.23). 2.0 is this project's choice within that range."), latent_period=v(1.4, WHO, 0.5, 3.0),
        infectious_period=v(5.0, MUKANDAVIRE, 3.0, 14.0), incubation_period=v(1.4, WHO, 0.5, 5.0),
        cfr=v(0.02, WHO, 0.001, 0.5, "Under 1% with prompt rehydration, far higher without."),
        asymptomatic_fraction=v(0.75, WHO, 0.5, 0.9), dispersion_k=v(0.5, LLOYD, 0.2, 1.0),
        immunity_years=v(3.0, WHO, 1.0, 10.0), vaccine_efficacy=v(0.65, WHO, 0.4, 0.8),
    ),
    "rotavirus": dict(
        name="Rotavirus", pathogen="Rotavirus A", route="faecal_oral",
        notes="The main cause of severe diarrhoea in young children before vaccination.",
        r0=v(5.0, WHO, 2.0, 10.0), latent_period=v(1.0, WHO, 0.5, 2.0),
        infectious_period=v(6.0, WHO, 4.0, 10.0), incubation_period=v(2.0, LEE2013, 1.0, 3.0, "Lee et al. 2013: median 2.0 days (95% CI 1.4 to 2.4). Earlier cited to a WHO fact sheet."),
        cfr=v(0.001, WHO, 0.0, 0.02, "Very low with access to rehydration."),
        asymptomatic_fraction=v(0.4, WHO, 0.2, 0.6), dispersion_k=v(0.5, LLOYD, 0.2, 1.0),
        immunity_years=v(2.0, WHO, 1.0, 5.0, "Partial; later infections are milder."),
        vaccine_efficacy=v(0.85, PINK, 0.5, 0.95),
    ),
    "hepatitis_a": dict(
        name="Hepatitis A", pathogen="Hepatitis A virus", route="faecal_oral",
        notes="Usually mild in children and more serious in adults. Immunity is lifelong.",
        r0=v(2.5, WHO, 1.5, 5.0), latent_period=v(21.0, PINK, 14.0, 28.0),
        infectious_period=v(21.0, PINK, 14.0, 30.0), incubation_period=v(28.0, PINK, 15.0, 50.0),
        cfr=v(0.003, PINK, 0.0001, 0.02, "Rises with age."),
        asymptomatic_fraction=v(0.5, PINK, 0.3, 0.9, "Most infections in young children are silent."),
        dispersion_k=v(0.5, LLOYD, 0.2, 1.0), immunity_years=v(None, PINK, note="Lifelong."),
        vaccine_efficacy=v(0.95, PINK, 0.9, 0.99),
    ),
    "typhoid": dict(
        name="Typhoid fever", pathogen="Salmonella Typhi", route="faecal_oral",
        notes="Spread by contaminated food and water. A few people carry it for years after recovery.",
        r0=v(2.8, WHO, 1.5, 5.0), latent_period=v(10.0, WHO, 6.0, 21.0),
        infectious_period=v(21.0, WHO, 14.0, 42.0), incubation_period=v(12.0, WHO, 6.0, 30.0),
        cfr=v(0.02, WHO, 0.001, 0.2, "Under 1% with antibiotics."),
        asymptomatic_fraction=v(0.3, WHO, 0.1, 0.6), dispersion_k=v(0.5, LLOYD, 0.2, 1.0),
        immunity_years=v(10.0, WHO, 2.0, 30.0), vaccine_efficacy=v(0.8, PINK, 0.5, 0.9),
    ),
    "hiv": dict(
        name="HIV", pathogen="Human immunodeficiency virus", route="sexual",
        notes="Spread depends on sexual partnerships and needle sharing, which these models do not "
              "have. Treat any result as an analogy only.",
        r0=v(3.0, HOLLINGSWORTH, 2.0, 5.0, "Depends entirely on the population and behaviour."),
        latent_period=v(14.0, HOLLINGSWORTH, 7.0, 30.0),
        infectious_period=v(3650.0, HOLLINGSWORTH, 1825.0, 5475.0,
                            "Lifelong without treatment; infectiousness is highest in the first "
                            "months and again in late disease."),
        incubation_period=v(3650.0, HOLLINGSWORTH, 1825.0, 5475.0, "To AIDS, untreated."),
        cfr=v(0.9, WHO, 0.5, 0.99, "Untreated. With treatment, life expectancy is near normal."),
        asymptomatic_fraction=v(0.0, WHO, note="Infection is lifelong, but symptoms take years."),
        dispersion_k=v(0.2, LLOYD, 0.05, 0.5), immunity_years=v(None, WHO, note="No immunity; "
                                                                "infection is not cleared."),
        vaccine_efficacy=v(0.0, WHO, note="No licensed vaccine."),
    ),
    "meningococcus": dict(
        name="Meningococcal disease", pathogen="Neisseria meningitidis", route="respiratory",
        notes="Many people carry it harmlessly in the throat; disease is rare but fast and severe.",
        r0=v(1.4, WHO, 1.0, 2.5, "For carriage, not for disease."),
        latent_period=v(2.0, WHO, 1.0, 4.0), infectious_period=v(30.0, WHO, 7.0, 180.0,
                                                                 "Carriage can last months."),
        incubation_period=v(4.0, PINK, 1.0, 10.0, "Pink Book chapter 14, Clinical Features: typically 3 to 4 days, range 1 to 10."),
        cfr=v(0.1, WHO, 0.05, 0.5, "Among people who develop invasive disease, with treatment."),
        asymptomatic_fraction=v(0.99, WHO, 0.95, 0.999, "Carriage is far more common than disease."),
        dispersion_k=v(0.3, LLOYD, 0.1, 1.0), immunity_years=v(5.0, PINK, 1.0, 20.0),
        vaccine_efficacy=v(0.85, PINK, 0.6, 0.95),
    ),
    "strep_a": dict(
        name="Group A streptococcus", pathogen="Streptococcus pyogenes", route="respiratory",
        notes="Causes sore throat and scarlet fever, and rarely severe invasive disease.",
        r0=v(2.0, WHO, 1.2, 3.5), latent_period=v(1.5, PINK, 1.0, 3.0),
        infectious_period=v(10.0, PINK, 5.0, 21.0, "Shorter with antibiotics."),
        incubation_period=v(3.0, NOT_FOUND, 1.0, 5.0, kind="assumption", note="Earlier cited to the CDC Pink Book, which has no chapter on group A streptococcus."), cfr=v(0.0005, WHO, 0.0, 0.2,
                                                        "Very low for sore throat; high for invasive disease."),
        asymptomatic_fraction=v(0.5, WHO, 0.2, 0.8), dispersion_k=v(0.5, LLOYD, 0.2, 1.0),
        immunity_years=v(2.0, WHO, 0.5, 10.0, "Type-specific, so reinfection is common."),
        vaccine_efficacy=v(0.0, WHO, note="No licensed vaccine."),
    ),
}

CURATED.update(CURATED_EXTRA)

#: Diseases to take from the systematic reviews, with the file to read.
REVIEWS = {
    "ebola": ("Ebola", "Ebola virus", "contact", "ebola_parameters.csv", "ebola_articles.csv"),
    "marburg": ("Marburg", "Marburg virus", "contact", "marburg_parameter.csv", "marburg_article.csv"),
    "lassa": ("Lassa fever", "Lassa virus", "animal", "lassa_parameters.csv", "lassa_articles.csv"),
    "mers": ("MERS", "MERS-CoV", "respiratory", "mers_parameters.csv", "mers_articles.csv"),
    "nipah": ("Nipah", "Nipah virus", "contact", "nipah_parameters.csv", "nipah_articles.csv"),
    "sars": ("SARS (review)", "SARS-CoV-1", "respiratory", "sars_parameters.csv", "sars_articles.csv"),
    "zika": ("Zika", "Zika virus", "vector", "zika_parameters.csv", "zika_articles.csv"),
}
WANTED = {
    "Reproduction number (Basic R0)": "r0",
    "Severity - case fatality rate (CFR)": "cfr",
    "Severity - case fatality ratio (CFR)": "cfr",
    "Human delay - incubation period": "incubation_period",
    "Human delay - infectious period": "infectious_period",
    "Human delay - latent period": "latent_period",
    "Human delay - serial interval": "serial_interval",
    "Overdispersion": "dispersion_k",
}


def get(url):
    return urllib.request.urlopen(url, timeout=180).read()


def from_reviews():
    import pandas as pd
    out = {}
    for key, (name, pathogen, route, pfile, afile) in REVIEWS.items():
        d = pd.read_csv(io.BytesIO(get(EPIREVIEW.format(pfile))), low_memory=False)
        arts = pd.read_csv(io.BytesIO(get(EPIREVIEW.format(afile))), low_memory=False)
        n_arts = len(arts)
        fields = {}
        for raw, field in WANTED.items():
            g = d[d["parameter_type"].astype(str) == raw]
            vals = [x for x in g["parameter_value"].dropna() if 0 < x < 1e5]
            if field == "cfr":
                vals = [x / 100 for x in vals]  # the review records CFR as a percentage
            if len(vals) < 2 or field in fields:
                continue
            lo = [x for x in g["parameter_uncertainty_lower_value"].dropna()]
            hi = [x for x in g["parameter_uncertainty_upper_value"].dropna()]
            if field == "cfr":
                lo, hi = [x / 100 for x in lo], [x / 100 for x in hi]
            mid = round(statistics.median(vals), 4)
            low = round(min(vals), 4) if not lo else round(statistics.median(lo), 4)
            high = round(max(vals), 4) if not hi else round(statistics.median(hi), 4)
            # The bounds come from the studies that report an interval, which can be a different
            # set from those giving the point estimates; when their medians do not bracket the
            # median estimate, use the spread of the estimates themselves.
            if not low <= mid <= high:
                low, high = round(min(vals), 4), round(max(vals), 4)
            fields[field] = v(
                mid,
                f"epireview systematic review of {name} ({n_arts} articles reviewed); "
                "median of extracted estimates. Imperial College London, MIT/CC0.",
                low, high,
                f"Median across {len(vals)} published estimates.",
                kind="systematic review")
        if "r0" in fields:
            out[key] = dict(name=name, pathogen=pathogen, route=route,
                            notes=f"Values are medians across the published estimates collected in "
                                  f"the epireview systematic review of {name}.", **fields)
    return out


def from_epiparameter(catalog):
    """Fill in missing delays from epiparameterDB, which carries full citations."""
    data = json.loads(get(EPIPARAM))
    match = {"Measles": "measles", "Influenza": "influenza_seasonal", "Smallpox": "smallpox",
             "SARS": "sars_2003", "COVID-19": "covid_ancestral", "Ebola Virus Disease": "ebola",
             "Marburg Virus Disease": "marburg", "MERS": "mers", "Zika Virus Disease": "zika",
             "Mpox": "mpox", "Dengue": "dengue", "RSV": "rsv", "Chikungunya": "chikungunya",
             "Yellow Fever": "yellow_fever", "Rhinovirus": "rhinovirus", "Adenovirus": "adenovirus",
             "Parainfluenza": "parainfluenza", "Japanese Encephalitis": "japanese_encephalitis",
             "West Nile Fever": "west_nile", "Rift Valley Fever": "rift_valley",
             "Hantavirus Pulmonary Syndrome": "hantavirus", "Pneumonic Plague": "plague",
             "Human Coronavirus": "common_cold_coronavirus"}
    named = {"incubation period": "incubation_period", "serial interval": "serial_interval",
             "generation time": "generation_time", "offspring distribution": "dispersion_k"}
    found = defaultdict(lambda: defaultdict(list))
    for entry in data:
        key = match.get(entry["disease"])
        field = named.get(entry["epi_name"])
        if not key or not field:
            continue
        s = entry.get("summary_statistics") or {}
        value = s.get("median") or s.get("mean")
        if field == "dispersion_k":
            p = (entry.get("probability_distribution") or {}).get("parameters") or {}
            value = p.get("dispersion") or p.get("k")
        if not value:
            continue
        c = entry["citation"]
        who = c["author"][0]["family"] if c.get("author") else "Unknown"
        found[key][field].append((value, f"{who} et al. {c['title']}. {c.get('journal', '')} "
                                         f"{c.get('year', '')}. doi:{c.get('doi', 'n/a')}"))
    for key, fields in found.items():
        d = catalog.setdefault(key, {})
        for field, items in fields.items():
            if field in d:
                continue
            values = [x[0] for x in items]
            d[field] = v(round(statistics.median(values), 3),
                         items[0][1] if len(items) == 1
                         else f"epiparameterDB, median of {len(items)} studies including: {items[0][1]}",
                         round(min(values), 3), round(max(values), 3), kind="published study")
    return catalog


#: Routes for entries that come from the parameter databases without one. Without this they would
#: default to respiratory, which is wrong for every disease listed here.
ROUTE_FIXES = {
    "chikungunya": "vector", "dengue": "vector", "japanese_encephalitis": "vector",
    "rift_valley": "vector", "west_nile": "vector", "yellow_fever": "vector",
    "marburg": "contact", "mpox": "contact", "hantavirus": "animal",
}


def finish(catalog):
    """Fill the gaps every simulator needs, and record that these are assumptions."""
    guess = "No value for this was found in the sources above. Set from the related values; change it before relying on it."
    out = []
    for key, d in sorted(catalog.items()):
        d = dict(d)
        name = d.pop("name", key.replace("_", " ").title())
        pathogen = d.pop("pathogen", "")
        route = ROUTE_FIXES.get(key, d.pop("route", "respiratory"))
        d.pop("route", None)
        notes = d.pop("notes", "")
        severity = d.pop("severity_by_age", None)
        if "latent_period" not in d and "incubation_period" in d:
            inc = d["incubation_period"]
            d["latent_period"] = v(round(max(0.5, inc["value"] - 1), 2), guess, kind="assumption")
        if "infectious_period" not in d:
            if "serial_interval" in d and "latent_period" in d:
                gap = d["serial_interval"]["value"] - d["latent_period"]["value"]
                d["infectious_period"] = v(round(max(1.0, 2 * gap), 2), guess, kind="assumption")
            else:
                d["infectious_period"] = v(7.0, guess, kind="assumption")
        for field, default in (("r0", 2.0), ("latent_period", 3.0), ("incubation_period", 4.0), ("cfr", 0.01),
                               ("asymptomatic_fraction", 0.2), ("dispersion_k", 0.5),
                               ("vaccine_efficacy", 0.0)):
            d.setdefault(field, v(default, guess, kind="assumption"))
        d.setdefault("immunity_years", v(None, guess, kind="assumption"))
        d.pop("generation_time", None)
        out.append({"key": key, "name": name, "pathogen": pathogen, "route": route,
                    "route_description": ROUTES[route], "notes": notes,
                    "person_to_person": route in ("respiratory", "contact", "faecal_oral", "sexual"),
                    "severity_by_age": severity, "parameters": d})
    return out


def main():
    print("Reading systematic reviews...")
    catalog = dict(CURATED)
    for key, d in from_reviews().items():
        catalog[key] = {**d, **catalog.get(key, {})}
    print("Reading epiparameterDB...")
    catalog = from_epiparameter(catalog)
    diseases = finish(catalog)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "diseases": diseases,
        "sources": {
            "epiparameterDB": {"url": "https://github.com/epiverse-trace/epiparameterDB", "license": "CC0"},
            "epireview": {"url": "https://github.com/mrc-ide/epireview", "license": "MIT code, CC0 data"},
        },
        "warning": "Starting points compiled from published sources, not official values. Check each "
                   "against its citation before using it in research. Every value can be changed.",
    }, indent=1, ensure_ascii=False))
    kinds: dict[str, int] = {}
    for d in diseases:
        for p in d["parameters"].values():
            kinds[p["evidence"]] = kinds.get(p["evidence"], 0) + 1
    print(f"{len(diseases)} diseases; values by evidence: {kinds}")
    print(", ".join(d["key"] for d in diseases))
if __name__ == "__main__":
    main()
