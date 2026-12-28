"""Build the age contact matrices from the POLYMOD diary survey.

    pip install -e ".[dev]" && python scripts/build_contacts.py

Source: Mossong et al. (2017), POLYMOD social contact data, version 1.1, doi 10.5281/zenodo.1157934,
licensed Creative Commons Attribution-NonCommercial 4.0 International, as bundled with the
socialmixr R package (MIT code). The study is Mossong et al. (2008) PLoS Med 5(3): e74.

The output keeps, for each of the eight countries and for all of them together, the mean number of
contacts that participants in each ten-year age band reported with people in each band, and the
number of participants. The model makes the matrices reciprocal later, with the population of the
country being modelled, as socialmixr does with its ``symmetric`` option.

Choices, the same as socialmixr's defaults where it has one:
- A contact with no exact age gets the middle of its estimated range; one with neither is dropped.
- Participants without an age are dropped.
- Days of the week are not reweighted.
"""

import hashlib
import json
import urllib.request
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[1] / "src/epiloom/data/files/contacts_polymod.json"
SOURCE = "https://raw.githubusercontent.com/epiforecasts/socialmixr/main/data/polymod.rda"
#: Ten-year bands, the last open. Lower age of each band.
LOWER = [0, 10, 20, 30, 40, 50, 60, 70]
COUNTRIES = ["Belgium", "Finland", "Germany", "Italy", "Luxembourg", "Netherlands", "Poland",
             "United Kingdom"]


def band(age: np.ndarray) -> np.ndarray:
    return np.searchsorted(LOWER, age, side="right") - 1


def main():
    import rdata  # listed in the dev extra

    raw = urllib.request.urlopen(SOURCE, timeout=180).read()
    digest = hashlib.sha256(raw).hexdigest()
    path = Path("/tmp/polymod.rda")
    path.write_bytes(raw)
    data = rdata.conversion.convert(rdata.parser.parse_file(path))["polymod"]
    part, cont = data["participants"], data["contacts"]
    part = part[part["part_age_exact"].notna()].copy()
    part["band"] = band(part["part_age_exact"].astype(float).to_numpy())
    age = cont["cnt_age_exact"].astype(float)
    mid = (cont["cnt_age_est_min"].astype(float) + cont["cnt_age_est_max"].astype(float)) / 2
    cont = cont.assign(age=age.fillna(mid))
    dropped = int(cont["age"].isna().sum())
    cont = cont[cont["age"].notna()].copy()
    cont["band"] = band(cont["age"].to_numpy())
    cont = cont.merge(part[["part_id", "band", "country"]], on="part_id", suffixes=("", "_part"))
    out = {"bands": [f"{lo}-{hi - 1}" for lo, hi in zip(LOWER, LOWER[1:])] + [f"{LOWER[-1]}+"],
           "lower": LOWER, "countries": {}}
    for name in ["All", *COUNTRIES]:
        p = part if name == "All" else part[part["country"] == name]
        c = cont if name == "All" else cont[cont["country"] == name]
        n = np.bincount(p["band"], minlength=len(LOWER)).astype(float)
        counts = np.zeros((len(LOWER), len(LOWER)))
        np.add.at(counts, (c["band_part"].to_numpy(), c["band"].to_numpy()), 1)
        mean = counts / np.maximum(n[:, None], 1)
        out["countries"][name] = {"participants": n.astype(int).tolist(),
                                  "mean_contacts": np.round(mean, 4).tolist()}
    out["source"] = {
        "name": "POLYMOD social contact data, version 1.1 (Mossong et al.)",
        "doi": "10.5281/zenodo.1157934", "paper": "Mossong et al. (2008) PLoS Med 5(3): e74",
        "license": "CC BY-NC 4.0", "via": SOURCE, "sha256": digest,
        "contacts_without_age_dropped": dropped,
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(f"Wrote {OUT.name}: {len(part)} participants, {len(cont)} contacts, source {digest}")


if __name__ == "__main__":
    main()
