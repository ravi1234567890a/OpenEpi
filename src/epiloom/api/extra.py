"""Endpoints for the disease catalogue and the country data."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..data.world import age_bands, countries, sources, years
from ..diseases import get_disease, list_diseases
from ..diseases.catalog import FIELDS, warning
from ..experiments.run import to_json

router = APIRouter()


@router.get("/api/diseases")
def diseases():
    return to_json({
        "diseases": [d.to_dict() for d in list_diseases()],
        "fields": {k: {"low": lo, "high": hi, "label": label} for k, (lo, hi, label) in FIELDS.items()},
        "warning": warning(),
    })


@router.get("/api/diseases/{key}")
def disease(key: str):
    try:
        return to_json(get_disease(key).to_dict())
    except ValueError as e:
        raise HTTPException(404, str(e)) from None


@router.get("/api/countries")
def country_list():
    return to_json({
        "bands": age_bands(), "years": years(), "sources": sources(),
        "countries": [{"code": c, "name": v["name"], "lat": v["lat"], "lon": v["lon"],
                       "household_size": v["household_size"],
                       "gdp_per_capita": v.get("gdp_per_capita"),
                       "population": sum(v["ages"][min(v["ages"], key=lambda y: abs(int(y) - 2025))]),
                       "ages": v["ages"]}
                      for c, v in sorted(countries().items(), key=lambda kv: kv[1]["name"])],
    })
