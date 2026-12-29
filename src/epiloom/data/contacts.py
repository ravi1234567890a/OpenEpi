"""Age contact matrices from the POLYMOD diary survey (Mossong et al. 2008).

The file holds, for eight European countries and for all of them together, the mean number of
contacts participants in each ten-year age band reported with each band (built by
``scripts/build_contacts.py``). The data are licensed CC BY-NC 4.0, so this one file may not be used
commercially; the rest of Epiloom is MIT.

To model a country, the reported matrix is made reciprocal with that country's own population by
age, as socialmixr does: contacts that a group of 20-year-olds reports with 50-year-olds must equal
those the 50-year-olds report with 20-year-olds, once both are counted over the whole population.
Using European contact patterns for another country is an assumption; it changes who meets whom
only through the population's age structure.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from .world import country

FILE = Path(__file__).parent / "files" / "contacts_polymod.json"


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(FILE.read_text())


def surveys() -> list[str]:
    return list(_data()["countries"])


def source() -> dict:
    return _data()["source"]


def bands() -> list[str]:
    return list(_data()["bands"])


def population_by_band(code: str, year: int) -> np.ndarray:
    """A country's population in the ten-year bands of the contact matrix (WPP has five-year)."""
    five = np.asarray(country(code)["ages_in"](year), dtype=float)
    lower = _data()["lower"]
    out = np.zeros(len(lower))
    for i in range(len(five)):
        out[min(int(np.searchsorted(lower, 5 * i, side="right")) - 1, len(lower) - 1)] += five[i]
    return out


def reciprocal(mean: np.ndarray, population: np.ndarray) -> np.ndarray:
    """c[a, b] = (m[a, b] N[a] + m[b, a] N[b]) / (2 N[a])."""
    m = np.asarray(mean, dtype=float)
    n = np.asarray(population, dtype=float)
    total = m * n[:, None]
    return (total + total.T) / (2 * n[:, None])


def age_contacts(code: str, year: int = 2025, survey: str = "All") -> tuple[np.ndarray, np.ndarray]:
    """Population shares by band and the reciprocal contact matrix for a country."""
    data = _data()["countries"]
    if survey not in data:
        raise ValueError(f"No POLYMOD survey '{survey}'. Choose from: {', '.join(data)}.")
    n = population_by_band(code, year)
    return n / n.sum(), reciprocal(np.array(data[survey]["mean_contacts"]), n)
