"""Write the bundled line lists from their public sources, with the source and hash of each.

    python scripts/build_linelists.py [path/to/oswego.txt]

A line list has one row per person. The outputs are committed, so this only needs running to audit
or refresh them. Oswego comes from the public repository named in the epidemiology course text of
Aragon (https://github.com/taragonmd/data); pass the local file if the network is closed.
"""

import hashlib
import json
import sys
import tempfile
import urllib.request
import warnings
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pyreadr
import rdata

warnings.simplefilter("ignore")
OUT = Path(__file__).resolve().parents[1] / "src/epiloom/data/files"
OUTBREAKS = "https://raw.githubusercontent.com/reconverse/outbreaks/master/data/{}.RData"
OSWEGO = "https://raw.githubusercontent.com/taragonmd/data/2c0f56768a502ec753b6322a75cdcde78a92f1c6/oswego.txt"
meta = []


def fetch(url):
    raw = urllib.request.urlopen(url, timeout=120).read()
    return raw, hashlib.sha256(raw).hexdigest()


def write(key, frame, info):
    frame.to_csv(OUT / f"linelist_{key}.csv", index=False)
    meta.append({"key": key, "rows": len(frame), **info})


def rdata_frame(name, key=None):
    raw, sha = fetch(OUTBREAKS.format(name))
    with tempfile.NamedTemporaryFile(suffix=".RData") as f:
        f.write(raw)
        f.flush()
        if key is None:
            return pyreadr.read_r(f.name)[name], sha
        return rdata.read_rda(f.name)[name][key], sha


# ---- Oswego: 1940 church supper -------------------------------------------------------------
if len(sys.argv) > 1:
    raw, sha = Path(sys.argv[1]).read_bytes(), hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest()
else:
    raw, sha = fetch(OSWEGO)
d = pd.read_csv(pd.io.common.BytesIO(raw), sep=r"\s+", quotechar='"', keep_default_na=False)
FOODS = {"baked.ham": "baked_ham", "spinach": "spinach", "mashed.potato": "mashed_potato",
         "cabbage.salad": "cabbage_salad", "jello": "jello", "rolls": "rolls",
         "brown.bread": "brown_bread", "milk": "milk", "coffee": "coffee", "water": "water",
         "cakes": "cakes", "van.ice.cream": "vanilla_ice_cream", "choc.ice.cream": "chocolate_ice_cream",
         "fruit.salad": "fruit_salad"}


def clock(day, text):
    """'4/19' and '12:30 AM' to an ISO date-time in 1940; blank when either is missing."""
    missing = ("", ".", "NA")
    if str(text).strip() in missing or str(day).strip() in missing:
        return ""
    month, dom = (int(x) for x in str(day).split("/"))
    t = pd.to_datetime(str(text), format="%I:%M %p")
    return f"1940-{month:02d}-{dom:02d}T{t.hour:02d}:{t.minute:02d}"


o = pd.DataFrame({
    "id": d["id"], "age": d["age"], "sex": d["sex"].map({"F": "Female", "M": "Male"}),
    "supper_time": [clock("4/18", t) for t in d["meal.time"]],
    "ill": d["ill"].map({"Y": "Yes", "N": "No"}),
    "onset": [clock(a, b) for a, b in zip(d["onset.date"], d["onset.time"], strict=True)],
})
for src, dst in FOODS.items():
    o[dst] = d[src].map({"Y": "Yes", "N": "No"})
write("oswego_1940", o, {
    "name": "Gastroenteritis after a church supper, Oswego County, 1940",
    "disease": "Staphylococcal food poisoning", "design": "cohort",
    "case": "ill", "positive": "Yes", "onset": "onset", "age": "age", "sex": "sex",
    "exposures": list(FOODS.values()), "exposure_time": "supper_time",
    "citation": "CDC Epidemic Intelligence Service case study 401-303 (public domain); "
                "Gross M (1996) Public Health Rep 111:1, for the later history.",
    "notes": "75 of the 80 people at the supper were interviewed; 46 were ill. Supper time was "
             "recorded for about half of those who were ill and many of the well, so incubation "
             "periods use only the rows that have it.",
    "source": {"url": OSWEGO, "sha256": sha, "license": "Public domain (US Government work)"}})

# ---- Measles in Hagelloch, 1861: infector known for most cases -------------------------------
h, sha = rdata_frame("measles_hagelloch_1861")
inf = pd.to_numeric(h["infector"], errors="coerce")
hag = pd.DataFrame({
    "id": h["case_ID"], "infector": inf.astype("Int64"), "age": h["age"],
    "sex": h["gender"].map({"f": "Female", "m": "Male"}).astype(object),
    "household": h["family_ID"], "school_class": h["class"].astype(str).map(
        {"0": "Not at school", "1": "Class 1", "2": "Class 2"}),
    "prodrome": pd.to_datetime(h["date_of_prodrome"]).dt.strftime("%Y-%m-%d"),
    "rash": pd.to_datetime(h["date_of_rash"]).dt.strftime("%Y-%m-%d"),
    "died": h["date_of_death"].notna().map({True: "Yes", False: "No"}),
})
write("hagelloch_1861", hag, {
    "name": "Measles in Hagelloch, Germany, 1861", "disease": "Measles", "design": "cohort",
    "case": None, "onset": "prodrome", "age": "age", "sex": "sex", "infector": "infector",
    "group": "household", "outcome": "died", "positive": "Yes",
    "exposures": [], "stratifiers": ["school_class", "sex"],
    "citation": "Pfeilsticker (1863); Oesterle (1992); Neal & Roberts (2004), Biostatistics 5:249.",
    "notes": "Only children who caught measles are listed, so there is no uninfected comparison "
             "group. The infector column is the likely source named by the original investigators.",
    "source": {"url": OUTBREAKS.format("measles_hagelloch_1861"), "sha256": sha,
               "license": "MIT (reconverse/outbreaks R package)"}})

# ---- MERS in South Korea, 2015, with exposure windows and contact pairs ---------------------
def day(x):
    return "" if pd.isna(x) else (date(1970, 1, 1) + timedelta(days=int(x))).isoformat()


raw, sha = fetch(OUTBREAKS.format("mers_korea_2015"))
with tempfile.NamedTemporaryFile(suffix=".RData") as f:
    f.write(raw)
    f.flush()
    obj = rdata.read_rda(f.name)["mers_korea_2015"]
ll, ct = obj["linelist"], obj["contacts"]
mers = pd.DataFrame({
    "id": ll["id"], "age": pd.to_numeric(ll["age"], errors="coerce"), "sex": ll["sex"].map(
        {"F": "Female", "M": "Male"}).astype(object),
    "where_infected": ll["place_infect"].astype(object), "hospital": ll["loc_hosp"].astype(object),
    "onset": ll["dt_onset"].map(day), "reported": ll["dt_report"].map(day),
    "exposure_start": ll["dt_start_exp"].map(day), "exposure_end": ll["dt_end_exp"].map(day),
    "diagnosed": ll["dt_diag"].map(day), "died": ll["outcome"].map({"Dead": "Yes", "Alive": "No"}),
    "death_date": ll["dt_death"].map(day),
})
ids = set(mers["id"])
pairs = pd.DataFrame({"infector": ct["from"], "infectee": ct["to"], "exposure": ct["exposure"]})
mers["infector"] = mers["id"].map(pairs.drop_duplicates("infectee").set_index("infectee")["infector"])
mers["infector"] = mers["infector"].fillna("")
write("mers_korea_2015", mers, {
    "name": "MERS-CoV in South Korea, 2015", "disease": "MERS", "design": "cohort",
    "case": None, "onset": "onset", "age": "age", "sex": "sex", "infector": "infector",
    "group": "hospital", "outcome": "died", "positive": "Yes", "report": "reported",
    "exposure_start": "exposure_start", "exposure_end": "exposure_end",
    "exposures": [], "stratifiers": ["sex", "where_infected"],
    "citation": "Korea Centers for Disease Control and Prevention; compiled in the outbreaks R "
                "package.",
    "notes": "Only confirmed cases are listed. One infector (case 14) is the source of 37 cases, "
             "which is what makes this outbreak a standard example of superspreading.",
    "source": {"url": OUTBREAKS.format("mers_korea_2015"), "sha256": sha,
               "license": "MIT (reconverse/outbreaks R package)"}})

# ---- Avian influenza A(H7N9), China, 2013 -----------------------------------------------------
x, sha = rdata_frame("fluH7N9_china_2013")
h7 = pd.DataFrame({
    "id": x["case_id"], "age": pd.to_numeric(x["age"], errors="coerce"),
    "sex": x["gender"].map({"f": "Female", "m": "Male"}).astype(object), "province": x["province"].astype(object),
    "onset": pd.to_datetime(x["date_of_onset"]).dt.strftime("%Y-%m-%d"),
    "hospitalised": pd.to_datetime(x["date_of_hospitalisation"]).dt.strftime("%Y-%m-%d").fillna(""),
    "outcome_date": pd.to_datetime(x["date_of_outcome"]).dt.strftime("%Y-%m-%d").fillna(""),
    "outcome": x["outcome"].astype(object).map({"Death": "Died", "Recover": "Recovered"}).fillna("Unknown"),
})
h7["died"] = h7["outcome"].map({"Died": "Yes", "Recovered": "No"}).fillna("")
write("h7n9_china_2013", h7, {
    "name": "Avian influenza A(H7N9) in China, 2013", "disease": "Influenza A(H7N9)",
    "design": "cohort", "case": None, "onset": "onset", "age": "age", "sex": "sex",
    "group": "province", "outcome": "died", "positive": "Yes", "report": "hospitalised",
    "outcome_date": "outcome_date", "exposures": [], "stratifiers": ["sex", "province"],
    "citation": "Kucharski et al. (2014) PLoS Currents Outbreaks, from public reports.",
    "notes": "136 laboratory-confirmed cases to the end of the first wave. 57 had no recorded "
             "outcome when the data were compiled, so a naive case fatality is too low.",
    "source": {"url": OUTBREAKS.format("fluH7N9_china_2013"), "sha256": sha,
               "license": "MIT (reconverse/outbreaks R package)"}})

(OUT / "linelists.json").write_text(json.dumps(meta, indent=1) + "\n")
print(json.dumps([{k: m[k] for k in ("key", "rows")} for m in meta]))
