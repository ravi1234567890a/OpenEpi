"""The disease catalogue: starting values with their sources, all of them editable.

Each number carries the source it came from and how good that source is:

- ``systematic review``: median across the studies collected in a published review.
- ``published study``: from one study, or the median of a few, with the citation.
- ``curated``: read from the literature by hand for this project, with its citation.
- ``assumption``: no value was found, so it was set from related values. Change it before relying
  on it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

FILE = Path(__file__).parent / "catalog.json"
#: Quantities a simulation needs, with the range the interface allows.
FIELDS = {
    "r0": (0.1, 50.0, "Basic reproduction number"),
    "latent_period": (0.1, 3650.0, "Days from infection to becoming infectious"),
    "infectious_period": (0.1, 5475.0, "Days spent infectious"),
    "incubation_period": (0.1, 5475.0, "Days from infection to symptoms"),
    "cfr": (0.0, 1.0, "Deaths per symptomatic case"),
    "asymptomatic_fraction": (0.0, 0.999, "Share of infections with no symptoms"),
    "dispersion_k": (0.01, 100.0, "Spread of infectiousness between people; smaller means more "
                                 "superspreading"),
    "vaccine_efficacy": (0.0, 1.0, "Share of vaccinated people fully protected"),
    "immunity_years": (0.0, 200.0, "Years immunity lasts; empty means lifelong"),
}


@dataclass(frozen=True)
class Disease:
    key: str
    name: str
    pathogen: str
    route: str
    route_description: str
    notes: str
    person_to_person: bool
    #: field -> {value, low, high, source, evidence}
    parameters: dict
    severity_by_age: list | None = None

    def value(self, field: str) -> float | None:
        return self.parameters[field]["value"]

    @property
    def values(self) -> dict[str, float | None]:
        return {k: v["value"] for k, v in self.parameters.items()}

    def age_fatality(self, ages, cfr: float | None = "catalogue") -> list[float]:
        """Deaths per infection at each age.

        With a fitted curve, deaths rise exponentially with age in the way the source describes.
        Without one, the overall fatality is applied at every age. Pass ``cfr`` when the user has
        changed the overall fatality: a curve is then scaled by the ratio of the new value to the
        catalogue value, which keeps its shape across ages.
        """
        import numpy as np
        a = np.asarray(ages, dtype=float)
        base = self.value("cfr")
        new = base if cfr == "catalogue" else cfr
        if self.severity_by_age and self.severity_by_age[0] == "exponential":
            _, scale, rate = self.severity_by_age[:3]
            curve = scale * np.exp(rate * a)
            if new != base:
                curve = curve * ((new or 0.0) / base) if base else np.full(a.shape, new or 0.0)
            return np.clip(curve, 0, 1)
        return np.full(a.shape, float(new or 0.0))

    def to_dict(self) -> dict:
        return {"key": self.key, "name": self.name, "pathogen": self.pathogen, "route": self.route,
                "route_description": self.route_description, "notes": self.notes,
                "person_to_person": self.person_to_person, "parameters": self.parameters,
                "severity_by_age": self.severity_by_age}


@cache
def _catalog() -> dict:
    raw = json.loads(FILE.read_text(encoding="utf-8"))
    return {"warning": raw["warning"], "sources": raw["sources"],
            "diseases": {d["key"]: Disease(**d) for d in raw["diseases"]}}


def list_diseases() -> list[Disease]:
    return list(_catalog()["diseases"].values())


def warning() -> str:
    return _catalog()["warning"]


def get_disease(key: str) -> Disease:
    try:
        return _catalog()["diseases"][key]
    except KeyError:
        raise ValueError(f"Unknown disease '{key}'. There are {len(_catalog()['diseases'])} in the "
                         "catalogue; see /api/diseases.") from None
