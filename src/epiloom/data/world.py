"""Countries: population by age now and projected, household size, and flight connections."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

import numpy as np

FILE = Path(__file__).parent / "files/countries.json"
#: Used when a country has no household size in the source.
DEFAULT_HOUSEHOLD = 3.4


@cache
def _world() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8"))


def age_bands() -> list[str]:
    return _world()["bands"]


def years() -> list[int]:
    return _world()["years"]


def countries() -> dict[str, dict]:
    return _world()["countries"]


def _ages_in(entry: dict, year: int) -> np.ndarray:
    """Population by age band in a year, interpolated between the years the file holds."""
    have = sorted(int(y) for y in entry["ages"])
    if not have:
        raise ValueError("This country has no population data.")
    year = int(np.clip(year, have[0], have[-1]))
    after = min((y for y in have if y >= year), default=have[-1])
    before = max((y for y in have if y <= year), default=have[0])
    lo = np.array(entry["ages"][str(before)], dtype=float)
    hi = np.array(entry["ages"][str(after)], dtype=float)
    w = 0.0 if after == before else (year - before) / (after - before)
    return lo + w * (hi - lo)


def country(code: str) -> dict:
    """One country, with helpers for its age structure in any year the projections cover."""
    entry = countries().get(code.upper())
    if entry is None:
        raise ValueError(f"Unknown country code '{code}'. Use a three-letter code such as USA.")
    return {
        **entry,
        "household_size": entry["household_size"] or DEFAULT_HOUSEHOLD,
        "household_size_known": entry["household_size"] is not None,
        "ages_in": lambda y: _ages_in(entry, y),
        "age_shares": lambda y: _ages_in(entry, y) / _ages_in(entry, y).sum(),
        "population_in": lambda y: float(_ages_in(entry, y).sum()),
    }


def travel_matrix(codes: list[str]) -> np.ndarray:
    """Share of a country's travellers going to each other country, from scheduled routes."""
    index = {c: i for i, c in enumerate(codes)}
    m = np.zeros((len(codes), len(codes)))
    for link in _world()["flights"]:
        if link["from"] in index and link["to"] in index:
            m[index[link["from"]], index[link["to"]]] = link["routes"]
    total = m.sum(axis=1, keepdims=True)
    return np.divide(m, total, out=np.zeros_like(m), where=total > 0)


def sources() -> dict:
    return _world()["sources"]


@cache
def _cities() -> dict:
    return json.loads((Path(__file__).parent / "files" / "cities.json").read_text())


def cities_of(code: str) -> list[dict]:
    """A country's largest cities, biggest first: name, region, lat, lon and people (Natural
    Earth's approximate metropolitan population)."""
    return list(_cities()["cities"].get(code, []))


def cities_source() -> dict:
    return _cities()["source"]
