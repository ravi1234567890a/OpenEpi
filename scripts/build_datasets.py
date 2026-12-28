"""Download the bundled datasets from their public sources and write them in Epiloom's format.

    pip install -e ".[dev]" && python scripts/build_datasets.py

The outputs are committed, so this only needs running to audit or refresh them.
"""

import hashlib
import io
import json
import tempfile
import urllib.request
from pathlib import Path

import pandas as pd
import pyreadr

OUT = Path(__file__).resolve().parents[1] / "src/epiloom/data/files"
OUTBREAKS = "https://raw.githubusercontent.com/reconverse/outbreaks/master/data/{}.RData"
JHU = "https://raw.githubusercontent.com/CSSEGISandData/COVID-19/master/csse_covid_19_data/"
MIT = "MIT (reconverse/outbreaks R package)"
meta = []


def fetch(url):
    raw = urllib.request.urlopen(url, timeout=120).read()
    return raw, hashlib.sha256(raw).hexdigest()


def rdata(name):
    raw, sha = fetch(OUTBREAKS.format(name))
    with tempfile.NamedTemporaryFile(suffix=".RData") as f:
        f.write(raw)
        f.flush()
        d = pyreadr.read_r(f.name)[name]
    return d, {"url": OUTBREAKS.format(name), "sha256": sha, "license": MIT}


def write(key, dates, counts, source, **info):
    d = pd.DataFrame({"date": pd.DatetimeIndex(pd.to_datetime(list(dates))).strftime("%Y-%m-%d"), "count": list(counts)})
    d["count"] = d["count"].astype(int)
    d.to_csv(OUT / f"{key}.csv", index=False)
    meta.append({"key": key, **info, "source": source})


def daily(onsets, start=None, end=None):
    s = pd.to_datetime(onsets).dropna().value_counts().sort_index()
    return s.reindex(pd.date_range(start or s.index[0], end or s.index[-1]), fill_value=0)


def weekly(s):
    """Seven-day sums counted from the first day, dropping an incomplete last week."""
    n = len(s) // 7 * 7
    return s.iloc[:n].groupby(s.index[:n].map(lambda d: (d - s.index[0]).days // 7)).sum(), \
        s.index[:n:7]


OUT.mkdir(parents=True, exist_ok=True)

d, src = rdata("influenza_england_1978_school")
write("flu_school_1978", d.date, d.in_bed, src,
      name="Influenza in an English boarding school, 1978", disease="Influenza", place="England",
      kind="prevalence", interval=1, population=763,
      citation="Anonymous (1978). Influenza in a boarding school. BMJ 1:578.",
      notes="Boys confined to bed each day, not new cases. The BMJ gives the numbers only as a "
            "figure, so published versions of the series differ by a few boys. Boys stopped "
            "mixing once in bed, so the fitted infectious period is time in the count.")

d, src = rdata("measles_hagelloch_1861")
s = daily(d.date_of_prodrome)
write("measles_hagelloch_1861", s.index, s.values, src,
      name="Measles in Hagelloch, 1861", disease="Measles", place="Germany",
      kind="incidence", interval=1, population=188,
      citation="Pfeilsticker (1863); Oesterle (1992); Neal & Roberts (2004), Biostatistics 5:249.",
      notes="Daily onset of first symptoms. Only children who caught measles are listed, so the "
            "population here is the 188 cases and the attack rate is 100% by construction.")

d, src = rdata("ebola_kikwit_1995")
d["date"] = pd.to_datetime(d.date)
s = d[d.date >= "1995-03-01"].set_index("date").onset
c, starts = weekly(s)
write("ebola_kikwit_1995", starts, c.values, src,
      name="Ebola in Kikwit, 1995", disease="Ebola", place="DR Congo",
      kind="incidence", interval=7, population=200000, control_date="1995-05-09",
      citation="Khan et al. (1999). J Infect Dis 179:S76-S86; control date as used by "
               "Chowell et al. (2004), J Theor Biol 229:119-126.",
      notes="Weekly onsets from 1 March 1995, when daily reporting began. Barrier nursing and "
            "protective equipment were introduced around 9 May. The population is approximate.")

d, src = rdata("ebola_sierraleone_2014")
s = daily(d.date_of_onset)
c, starts = weekly(s)
write("ebola_sierra_leone_2014", starts, c.values, src,
      name="Ebola in Sierra Leone, 2014-15", disease="Ebola", place="Sierra Leone",
      kind="incidence", interval=7, population=7079000,
      citation="Fang et al. (2016). PNAS 113:4488-4493.",
      notes="Weekly onsets, confirmed and suspected cases together.")

d, src = rdata("zika_yap_2007")
write("zika_yap_2007", d.onset_date, d.value, src,
      name="Zika on Yap, 2007", disease="Zika", place="Micronesia",
      kind="incidence", interval=7, population=7391,
      citation="Funk et al. (2016). PLoS Negl Trop Dis 10:e0005173.",
      notes="Weekly confirmed and probable cases. Most Zika infections are mild and go "
            "unreported. Mosquitoes carry the virus, which these models only approximate.")

d, src = rdata("sars_canada_2003")
write("sars_canada_2003", d.date, d.filter(like="cases_").sum(axis=1), src,
      name="SARS in Canada, 2003", disease="SARS", place="Canada",
      kind="incidence", interval=1, population=5000000,
      citation="De Vries et al. (2006), from Health Canada data.",
      notes="Daily cases from all settings. Spread was mostly inside hospitals and came in two "
            "waves, so a single-epidemic model should fit badly. The population is the "
            "approximate size of Greater Toronto.")

def weekly_from_mixed(d):
    """The dengue series mix weekly rows (in the quiet tails) with daily ones (during the outbreak),
    so they are summed into weeks counted from the first date."""
    s = pd.Series(d.value.values, index=pd.to_datetime(d.onset_date))
    s = s.reindex(pd.date_range(s.index[0], s.index[-1]), fill_value=0)
    return weekly(s)


d, src = rdata("dengue_yap_2011")
c, starts = weekly_from_mixed(d)
write("dengue_yap_2011", starts, c.values, src,
      name="Dengue on Yap, 2011-12", disease="Dengue", place="Micronesia",
      kind="incidence", interval=7, population=7391,
      citation="Funk et al. (2016). PLoS Negl Trop Dis 10:e0005173.",
      notes="Weekly suspected cases (WHO 2009 definition), serotype 2. About 9% were reported on "
            "outer islands and are included. The same island as the 2007 Zika outbreak, so the two "
            "can be compared. Mosquitoes carry the virus: use the model with mosquitoes. The source "
            "mixes weekly and daily rows, so the series is summed into weeks.")

d, src = rdata("dengue_fais_2011")
c, starts = weekly_from_mixed(d)
write("dengue_fais_2011", starts, c.values, src,
      name="Dengue on Fais, 2011-12", disease="Dengue", place="Micronesia",
      kind="incidence", interval=7, population=294,
      citation="Funk et al. (2016). PLoS Negl Trop Dis 10:e0005173.",
      notes="Weekly clinical cases on a small island of 294 people, thought to have had no "
            "immunity. The first case is thought to be the index case. The package describes 157 "
            "cases; the series it holds adds up to 155. The source mixes weekly and daily rows, "
            "so the series is summed into weeks.")

for n, place, people, first in (("zika_girardot_2015", "Girardot, Colombia", 102225, "2015-10-19"),
                                ("zika_sanandres_2015", "San Andres, Colombia", 54513, "2015-09-06")):
    d, src = rdata(n)
    s = daily(d.set_index(pd.to_datetime(d.date)).cases.repeat(d.cases.values).index)
    write(n, s.index, s.values, src,
          name=f"Zika in {place.split(',')[0]}, 2015-16", disease="Zika", place=place,
          kind="incidence", interval=1, population=people,
          citation="Rojas et al. (2016). Euro Surveill 21(28):30283.",
          notes="Daily cases reported to the health authorities, some confirmed by RT-PCR. Days "
                "with no reported case are filled with zero. Mosquitoes carry the virus: use the "
                "model with mosquitoes.")

# COVID-19: weekly new cases by country
url = JHU + "csse_covid_19_time_series/time_series_covid19_confirmed_global.csv"
raw, sha = fetch(url)
look_raw, look_sha = fetch(JHU + "UID_ISO_FIPS_LookUp_Table.csv")
d = pd.read_csv(io.BytesIO(raw))
look = pd.read_csv(io.BytesIO(look_raw))
look = look[look.Province_State.isna() & look.Admin2.isna()].set_index("Country_Region")
cum = d.drop(columns=["Province/State", "Lat", "Long"]).groupby("Country/Region").sum().T
cum.index = pd.to_datetime(cum.index, format="%m/%d/%y")
# Weeks end on Saturday, as in US surveillance. Raw differences are kept, negatives included,
# because hiding a revision would hide a real property of the data.
week = cum[cum.index.dayofweek == 5].diff().iloc[1:].astype(int)
places = {}
for c in week.columns:
    if c in look.index and look.loc[c, "Population"] > 0:
        r = look.loc[c]
        places[c] = {"iso3": r.iso3, "lat": round(float(r.Lat), 3), "lon": round(float(r.Long_), 3),
                     "population": int(r.Population)}
week[list(places)].rename_axis("week_ending").to_csv(OUT / "covid_weekly.csv")
(OUT / "covid_places.json").write_text(json.dumps({
    "places": places,
    "source": {"url": url, "sha256": sha, "lookup_sha256": look_sha,
               "license": "CC BY 4.0, Johns Hopkins University"},
    "citation": "Dong, Du & Gardner (2020). Lancet Infect Dis 20:533-534.",
}, indent=1, ensure_ascii=False))
(OUT / "datasets.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
print(f"{len(meta)} outbreaks, {len(places)} countries, {len(week)} weeks,",
      f"{int((week[list(places)] < 0).sum().sum())} negative weeks")
