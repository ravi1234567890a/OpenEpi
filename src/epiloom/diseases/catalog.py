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
EVIDENCE = ("curated", "systematic review", "published study", "assumption")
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

    def checks(self) -> dict:
        """The check status of each value (see ``epiloom.diseases.checks``)."""
        from .checks import status

        return {f: status(self.key, f, p) for f, p in self.parameters.items()}

    def to_dict(self) -> dict:
        return {"key": self.key, "name": self.name, "pathogen": self.pathogen, "route": self.route,
                "route_description": self.route_description, "notes": self.notes,
                "person_to_person": self.person_to_person, "parameters": self.parameters,
                "checks": self.checks(), "severity_by_age": self.severity_by_age}


ROUTES = ("respiratory", "contact", "faecal_oral", "vector", "sexual", "animal")
NEEDED = ("r0", "latent_period", "infectious_period", "incubation_period")


def problems(entry: dict) -> list[str]:
    """Everything wrong with one catalogue entry; empty when it can be used.

    Every value needs a source and an evidence level. A value marked as coming from a source must
    name it; an assumption must say so. Values must sit inside the range the interface allows and
    inside their own low and high. See docs/ADDING_A_DISEASE.md.
    """
    out = []
    key = entry.get("key") or "(no key)"
    for f in ("key", "name", "route", "route_description", "parameters"):
        if not entry.get(f):
            out.append(f"{key}: '{f}' is missing.")
    if entry.get("route") and entry["route"] not in ROUTES:
        out.append(f"{key}: route '{entry['route']}' is not one of {', '.join(ROUTES)}.")
    params = entry.get("parameters") or {}
    for f in NEEDED:
        if f not in params:
            out.append(f"{key}: '{f}' is missing; every disease needs {', '.join(NEEDED)}.")
    for f, p in params.items():
        where = f"{key}.{f}"
        if not isinstance(p, dict):
            out.append(f"{where}: must be an object with value, low, high, source and evidence.")
            continue
        ev, src = p.get("evidence"), (p.get("source") or "").strip()
        if ev not in EVIDENCE:
            out.append(f"{where}: evidence must be one of {', '.join(EVIDENCE)}.")
        if not src:
            out.append(f"{where}: has no source. Cite where the number comes from, or mark it "
                       "as an assumption and say how it was set.")
        elif ev != "assumption" and src.startswith("No value for this was found"):
            out.append(f"{where}: says no value was found but is not marked as an assumption.")
        v, lo, hi = p.get("value"), p.get("low"), p.get("high")
        if f in FIELDS and v is not None:
            a, b, _ = FIELDS[f]
            if not a <= v <= b:
                out.append(f"{where}: {v} is outside {a} to {b}.")
        if lo is not None and hi is not None and lo > hi:
            out.append(f"{where}: low {lo} is above high {hi}.")
        if v is not None and lo is not None and hi is not None and not lo <= v <= hi:
            out.append(f"{where}: {v} is outside its own range {lo} to {hi}.")
    return out


@cache
def _catalog() -> dict:
    raw = json.loads(FILE.read_text(encoding="utf-8"))
    bad = [x for d in raw["diseases"] for x in problems(d)]
    if bad:
        raise ValueError("The disease catalogue has entries that cannot be used:\n" + "\n".join(bad))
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


def evidence_counts() -> dict:
    """How many catalogue values rest on each kind of evidence, overall and for each quantity."""
    total = {k: 0 for k in EVIDENCE}
    by_field: dict[str, dict[str, int]] = {}
    for d in list_diseases():
        for field, p in d.parameters.items():
            total[p["evidence"]] += 1
            by_field.setdefault(field, {k: 0 for k in EVIDENCE})[p["evidence"]] += 1
    return {"total": total, "by_field": by_field}


def assumption_report() -> str:
    """The list in docs/ASSUMPTIONS.md: every value that no source supports."""
    counts = evidence_counts()
    n = sum(counts["total"].values())
    a = counts["total"]["assumption"]
    lines = [
        "# Values that are assumptions",
        "",
        "Generated by `python scripts/list_assumptions.py` from the disease catalogue; a test fails",
        "when this file and the catalogue disagree. These values were not found in any source and",
        "were set from related values. Change them before relying on a result that depends on them.",
        "",
        f"{a} of {n} values ({100 * a / n:.0f}%) are assumptions. By evidence: "
        + ", ".join(f"{k} {v}" for k, v in counts["total"].items()) + ".",
        "",
        "| Disease | Quantity | Value |",
        "| --- | --- | --- |",
    ]
    for d in list_diseases():
        for field, p in d.parameters.items():
            if p["evidence"] == "assumption":
                value = "lifelong (empty)" if p["value"] is None else f"{p['value']:g}"
                lines.append(f"| {d.name} | {field.replace('_', ' ')} | {value} |")
    return "\n".join(lines) + "\n"
