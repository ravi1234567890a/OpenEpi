"""Build the largest cities of each country, used to split countries in the country model.

    python scripts/build_cities.py

Source: Natural Earth 1:10m populated places (simple), public domain, from the natural-earth-vector
repository. ``pop_max`` is Natural Earth's estimate of the city's metropolitan population; the
estimates come from several years and are approximate, so they are used only to share a country's
people out between its largest cities and the rest of the country.
"""

import hashlib
import json
import urllib.request
from collections import defaultdict
from pathlib import Path

FILES = Path(__file__).resolve().parents[1] / "src/epiloom/data/files"
SOURCE = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
          "ne_10m_populated_places_simple.geojson")
#: Cities kept per country.
KEEP = 10


def main():
    raw = urllib.request.urlopen(SOURCE, timeout=180).read()
    digest = hashlib.sha256(raw).hexdigest()
    codes = set(json.loads((FILES / "countries.json").read_text())["countries"])
    found = defaultdict(list)
    for f in json.loads(raw)["features"]:
        p = f["properties"]
        code = p["adm0_a3"] if p["adm0_a3"] in codes else p["sov_a3"]
        if code in codes and (p.get("pop_max") or 0) > 0:
            found[code].append({"name": p["nameascii"] or p["name"], "region": p["adm1name"] or "",
                                "lat": round(p["latitude"], 4), "lon": round(p["longitude"], 4),
                                "people": int(p["pop_max"])})
    out = {code: sorted(v, key=lambda c: -c["people"])[:KEEP] for code, v in sorted(found.items())}
    doc = {"cities": out,
           "source": {"name": "Natural Earth 1:10m populated places (simple)", "license": "public domain",
                      "via": SOURCE, "sha256": digest,
                      "note": "pop_max: metropolitan population estimate, approximate and of mixed years"}}
    (FILES / "cities.json").write_text(json.dumps(doc, separators=(",", ":")) + "\n")
    print(f"{len(out)} of {len(codes)} countries have cities; source {digest}")


if __name__ == "__main__":
    main()
