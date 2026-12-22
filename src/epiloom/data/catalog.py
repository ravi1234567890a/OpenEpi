"""The bundled datasets. See scripts/build_datasets.py for how each was made from its source."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

FILES = Path(__file__).parent / "files"


@dataclass(frozen=True)
class Dataset:
    key: str
    name: str
    disease: str
    place: str
    #: "incidence" (new cases per interval) or "prevalence" (people currently ill)
    kind: str
    interval: int
    population: int
    citation: str
    notes: str
    source: dict
    dates: tuple[str, ...]
    counts: tuple[float, ...]
    control_date: str | None = None
    extra: dict = field(default_factory=dict)

    @property
    def control_day(self) -> float | None:
        if self.control_date is None:
            return None
        return float((pd.Timestamp(self.control_date) - pd.Timestamp(self.dates[0])).days)

    def to_dict(self, series=True) -> dict:
        d = asdict(self)
        d.pop("extra")
        d["control_day"] = self.control_day
        d["total"] = float(np.nansum(self.counts)) if self.kind == "incidence" else None
        d["observations"] = len(self.counts)
        if series:
            d["counts"] = [None if np.isnan(c) else c for c in self.counts]
        else:
            d.pop("dates")
            d.pop("counts")
        return d


@cache
def _bundled() -> dict[str, Dataset]:
    out = {}
    for m in json.loads((FILES / "datasets.json").read_text(encoding="utf-8")):
        s = pd.read_csv(FILES / f"{m['key']}.csv")
        out[m["key"]] = Dataset(**m, dates=tuple(s["date"]),
                                counts=tuple(s["count"].astype(float)))
    return out


@cache
def covid_places() -> dict:
    return json.loads((FILES / "covid_places.json").read_text(encoding="utf-8"))


@cache
def covid_weekly() -> pd.DataFrame:
    """Weekly new COVID-19 cases, one column per country. Negative weeks are source revisions."""
    return pd.read_csv(FILES / "covid_weekly.csv", index_col=0, parse_dates=True)


def list_datasets() -> list[Dataset]:
    return list(_bundled().values())


def get_dataset(key: str) -> Dataset:
    """A bundled outbreak, or ``covid:<country>`` for a country's weekly COVID-19 series."""
    if key in _bundled():
        return _bundled()[key]
    if key.startswith("covid:"):
        name, places = key[6:], covid_places()
        if name in places["places"]:
            s = covid_weekly()[name].astype(float)
            return Dataset(
                key, f"COVID-19 in {name}, 2020-23", "COVID-19", name, "incidence", 7,
                places["places"][name]["population"], places["citation"],
                "Weekly reported cases. Testing changed greatly over time, and negative weeks are "
                "corrections by the source, shown here as missing.",
                places["source"],
                # Counts are stamped with the start of their week.
                tuple((s.index - pd.Timedelta(days=6)).strftime("%Y-%m-%d")),
                tuple(s.where(s >= 0)),
            )
    raise ValueError(f"Unknown dataset '{key}'.")
