"""Build the country file (ages now and projected, households, flights) from public sources.

    pip install -e ".[dev]" && python scripts/build_world.py

Sources, all redistributable:
- UN World Population Prospects 2024, via the wpp2024 R package (CC BY 3.0 IGO).
- Average household size: UN Population Division 2019, via covasim (MIT).
- Airline routes: OpenFlights (ODbL 1.0; see src/openepi/data/files/LICENSE-flights.txt).
- Country positions: Johns Hopkins CSSE lookup table (CC BY 4.0).
"""

import ast
import csv
import io
import json
import re
import unicodedata
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src/openepi/data/files"
WPP = "https://raw.githubusercontent.com/PPgP/wpp2024/main/data-raw/{}.txt"
COVASIM = ("https://raw.githubusercontent.com/InstituteforDiseaseModeling/covasim/main/"
           "covasim/data/household_size_data.py")
OPENFLIGHTS = "https://raw.githubusercontent.com/jpatokal/openflights/master/data/{}.dat"
#: Years to keep. Yearly to 2035, then every five years.
YEARS = [*range(2024, 2036), *range(2040, 2081, 5)]
BANDS = [(a, a + 4) for a in range(0, 100, 5)] + [(100, 120)]


def get(url):
    return urllib.request.urlopen(url, timeout=180).read()


def wpp(name):
    """One WPP table: {(country code, age): {year: thousands of people}}."""
    rows = list(csv.DictReader(io.StringIO(get(WPP.format(name)).decode()), delimiter="\t"))
    out, names = defaultdict(dict), {}
    for r in rows:
        code = int(r["country_code"])
        names[code] = r["country"]
        age = int(r["age"])
        for y in YEARS:
            if str(y) in r and r[str(y)] not in ("", "NA"):
                out[(code, age)][y] = float(r[str(y)])
    return out, names


def main():
    print("Downloading population by age...")
    past_f, names = wpp("popF")
    past_m, _ = wpp("popM")
    proj_f, _ = wpp("popFprojMed")
    proj_m, _ = wpp("popMprojMed")
    ages = defaultdict(lambda: defaultdict(lambda: [0.0] * len(BANDS)))
    for table in (past_f, past_m, proj_f, proj_m):
        for (code, age), years in table.items():
            band = next(i for i, (lo, hi) in enumerate(BANDS) if lo <= age <= hi)
            for y, v in years.items():
                ages[code][y][band] += v * 1000

    print("Downloading household sizes...")
    text = get(COVASIM).decode()
    households = ast.literal_eval(re.search(r"data = (\{.*\})", text, re.S).group(1))

    print("Downloading airports and routes...")
    lines = get(OPENFLIGHTS.format("airports")).decode("utf-8", "replace").splitlines()
    where = {}
    for r in csv.reader(lines):
        if len(r) > 7 and r[4] not in ("", "\\N"):
            where[r[4]] = r[3]
    flights = Counter()
    for r in csv.reader(get(OPENFLIGHTS.format("routes")).decode("utf-8", "replace").splitlines()):
        if len(r) > 5 and r[2] in where and r[4] in where and where[r[2]] != where[r[4]]:
            flights[(where[r[2]], where[r[4]])] += 1

    print("Downloading income and life expectancy...")
    owid = {r["iso_code"]: r for r in csv.DictReader(io.StringIO(get(
        "https://raw.githubusercontent.com/owid/covid-19-data/master/public/data/latest/"
        "owid-covid-latest.csv").decode()))}

    print("Downloading country positions...")
    look = list(csv.DictReader(io.StringIO(get(
        "https://raw.githubusercontent.com/CSSEGISandData/COVID-19/master/csse_covid_19_data/"
        "UID_ISO_FIPS_LookUp_Table.csv").decode())))
    place = {r["Country_Region"]: r for r in look if not r["Province_State"] and not r["Admin2"]}

    # Names differ between sources; join on the name, then on these known differences.
    same = {
        "United States of America": "US", "Russian Federation": "Russia", "Republic of Korea": "Korea, South",
        "Dem. People's Republic of Korea": "Korea, North", "Viet Nam": "Vietnam", "Iran (Islamic Republic of)": "Iran",
        "Bolivia (Plurinational State of)": "Bolivia", "Venezuela (Bolivarian Republic of)": "Venezuela",
        "United Republic of Tanzania": "Tanzania", "Syrian Arab Republic": "Syria",
        "Lao People's Democratic Republic": "Laos", "Republic of Moldova": "Moldova",
        "Czechia": "Czechia", "Türkiye": "Turkey", "Côte d'Ivoire": "Cote d'Ivoire",
        "Democratic Republic of the Congo": "Congo (Kinshasa)", "Congo": "Congo (Brazzaville)",
        "Myanmar": "Burma", "Brunei Darussalam": "Brunei", "Cabo Verde": "Cabo Verde",
        "China, Taiwan Province of China": "Taiwan*", "China, Hong Kong SAR": "China",
        "China, Macao SAR": "China", "State of Palestine": "West Bank and Gaza",
        "United Kingdom": "United Kingdom", "Micronesia (Fed. States of)": "Micronesia",
        "Saint Vincent and the Grenadines": "Saint Vincent and the Grenadines",
        "Bahamas": "Bahamas", "Gambia": "Gambia", "Kosovo (under UNSC res. 1244)": "Kosovo",
    }
    flight_names = {
        "US": "United States", "Korea, South": "South Korea", "Korea, North": "North Korea",
        "Congo (Kinshasa)": "Congo (Kinshasa)", "Congo (Brazzaville)": "Congo (Brazzaville)",
        "Burma": "Burma", "Taiwan*": "Taiwan", "Czechia": "Czech Republic", "Cote d'Ivoire": "Cote d'Ivoire",
        "West Bank and Gaza": "West Bank", "Cabo Verde": "Cape Verde", "Eswatini": "Swaziland",
        "North Macedonia": "Macedonia", "Timor-Leste": "East Timor", "Turkey": "Turkey",
    }
    hh_names = {"US": "United States of America", "Korea, South": "Republic of Korea",
                "Russia": "Russian Federation", "Vietnam": "Viet Nam", "Iran": "Iran (Islamic Republic of)",
                "Congo (Kinshasa)": "Democratic Republic of the Congo", "Congo (Brazzaville)": "Congo",
                "Burma": "Myanmar", "Tanzania": "United Republic of Tanzania", "Syria": "Syrian Arab Republic",
                "Laos": "Lao People's Democratic Republic", "Moldova": "Republic of Moldova",
                "Bolivia": "Bolivia (Plurinational State of)", "Venezuela": "Venezuela (Bolivarian Republic of)",
                "Turkey": "Turkey", "Czechia": "Czechia", "Cote d'Ivoire": "Côte d'Ivoire"}

    def plain(x):
        return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", x.lower())
                      .encode("ascii", "ignore").decode())

    by_plain = {plain(k): v for k, v in households.items()}
    countries, skipped = {}, []
    for code, by_year in sorted(ages.items()):
        if code >= 900 or code not in names:
            continue  # 900 and above are regions, not countries
        name = same.get(names[code], names[code])
        row = place.get(name)
        if row is None or not by_year.get(YEARS[0]):
            skipped.append(names[code])
            continue
        iso = row["iso3"]
        if iso in countries:
            continue
        hh = next((h for h in (households.get(hh_names.get(name, name)), households.get(names[code]),
                                by_plain.get(plain(name)), by_plain.get(plain(names[code]))) if h), None)
        countries[iso] = {
            "name": name, "un_name": names[code], "iso3": iso,
            "lat": round(float(row["Lat"]), 3), "lon": round(float(row["Long_"]), 3),
            "household_size": hh,
            "flight_name": flight_names.get(name, name),
            "gdp_per_capita": float(owid[iso]["gdp_per_capita"])
            if owid.get(iso, {}).get("gdp_per_capita") else None,
            "life_expectancy": float(owid[iso]["life_expectancy"])
            if owid.get(iso, {}).get("life_expectancy") else None,
            "hospital_beds_per_thousand": float(owid[iso]["hospital_beds_per_thousand"])
            if owid.get(iso, {}).get("hospital_beds_per_thousand") else None,
            "ages": {str(y): [round(v) for v in by_year[y]] for y in YEARS if y in by_year},
        }

    by_flight_name = {c["flight_name"]: iso for iso, c in countries.items()}
    links = [{"from": by_flight_name[a], "to": by_flight_name[b], "routes": n}
             for (a, b), n in flights.items() if a in by_flight_name and b in by_flight_name]
    links.sort(key=lambda x: -x["routes"])
    (OUT / "countries.json").write_text(json.dumps({
        "bands": [f"{a}-{b}" if b < 100 else "100+" for a, b in BANDS],
        "years": YEARS,
        "countries": countries,
        "flights": links,
        "sources": {
            "population": {"name": "UN World Population Prospects 2024 (medium variant)",
                           "url": "https://population.un.org/wpp/", "license": "CC BY 3.0 IGO",
                           "via": "https://github.com/PPgP/wpp2024"},
            "households": {"name": "UN Population Division, Household Size and Composition 2019",
                           "url": "https://population.un.org/household/", "license": "MIT (via covasim)",
                           "via": COVASIM},
            "flights": {"name": "OpenFlights route database", "url": "https://openflights.org/data.php",
                        "license": "ODbL 1.0", "via": OPENFLIGHTS.format("routes")},
            "positions": {"name": "Johns Hopkins CSSE lookup table", "license": "CC BY 4.0"},
            "economy": {"name": "Our World in Data COVID-19 dataset (GDP per capita, life "
                        "expectancy, hospital beds; originally World Bank and UN)",
                        "url": "https://github.com/owid/covid-19-data", "license": "CC BY 4.0"},
        },
    }, separators=(",", ":")))
    missing = [c for c in countries.values() if not c["household_size"]]
    print(f"{len(countries)} countries, {len(links)} country pairs with flights, "
          f"{len(missing)} without a household size, {len(skipped)} unmatched")
    print("Unmatched:", ", ".join(sorted(skipped)[:12]))
if __name__ == "__main__":
    main()
