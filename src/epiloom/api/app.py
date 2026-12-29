"""HTTP API. Handlers are plain functions, so FastAPI runs them in worker threads and a long fit
does not block other requests."""

from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .. import __version__
from ..data import clean, covid_places, covid_weekly, list_datasets, parse_csv, validate
from ..experiments import KINDS, Store, run
from ..experiments.report import markdown
from ..experiments.run import to_json
from ..models import MODELS
from ..stats.fitting import EXTRAS
from .epi import router as epi_router
from .extra import router as extra_router
from .guard import Guard, Settings

MAX_UPLOAD = 2_000_000
ROOT = Path(__file__).resolve().parents[3]


class SaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    notes: str = Field("", max_length=5000)
    kind: str
    spec: dict


class ImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    csv: str = Field(max_length=MAX_UPLOAD)
    name: str = Field(min_length=1, max_length=200)
    disease: str = Field("", max_length=100)
    place: str = Field("", max_length=100)
    kind: str = Field("incidence", pattern="^(incidence|prevalence)$")
    population: int = Field(gt=0, le=10**10)
    citation: str = Field("", max_length=1000)
    date_column: str | None = None
    count_column: str | None = None
    sort: bool = False
    fill_gaps: bool = False
    negatives_to_missing: bool = False
    weekly: bool = False
    #: Check the file without saving it.
    dry_run: bool = False


def create_app(database_url: str | None = None, frontend: Path | None = None,
               settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="Epiloom", version=__version__)
    settings = settings or Settings()
    app.add_middleware(Guard, settings=settings)
    app.state.settings = settings
    store = Store(database_url)
    app.state.store = store

    @app.exception_handler(ValueError)
    def bad_value(_: Request, e: ValueError):
        if isinstance(e, ValidationError):
            msg = "; ".join(f"{'.'.join(map(str, x['loc'])) or 'settings'}: {x['msg']}"
                            for x in e.errors())
        else:
            msg = str(e)
        return JSONResponse({"detail": msg.replace("Value error, ", "")}, status_code=422)

    @app.exception_handler(RequestValidationError)
    def bad_request(_: Request, e: RequestValidationError):
        msg = "; ".join(f"{'.'.join(str(p) for p in x['loc'] if p != 'body') or 'request'}: "
                        f"{x['msg']}" for x in e.errors())
        return JSONResponse({"detail": msg}, status_code=422)

    @app.exception_handler(RuntimeError)
    def failed(_: Request, e: RuntimeError):
        return JSONResponse({"detail": str(e)}, status_code=422)

    app.include_router(extra_router)
    app.include_router(epi_router)

    @app.get("/api/health")
    def health():
        return {"ok": True, "version": __version__, "access": settings.mode}

    @app.get("/api/models")
    def models():
        return {
            "models": [{
                "key": m.key, "name": m.name, "description": m.description,
                "compartments": m.shown, "assumptions": m.assumptions,
                "groups": [{"label": label, "key": k} for label, k in m.strata],
                "parameters": [asdict(p) for p in m.parameters],
                "reactions": [{"name": r.name, "change": r.change, "infection": r.infection}
                              for r in m.reactions],
            } for m in MODELS.values()],
            "extras": EXTRAS,
        }

    @app.get("/api/structure")
    def structure_options():
        """What can be added to a model, and the parameters each feature brings."""
        from ..data import contacts
        from ..models import structure as st

        return {
            "features": {
                "hospitals": [asdict(p) for p in st._HOSPITAL],
                "vaccination": [asdict(p) for p in st._VACCINE],
                "waning": [asdict(st._WANE)],
                "seasonality": [asdict(p) for p in st._SEASON],
                "behaviour": [asdict(p) for p in st._BEHAVIOUR],
            },
            "age_bands": contacts.bands(), "surveys": contacts.surveys(),
            "contact_source": contacts.source(),
        }

    @app.post("/api/structure")
    def structure_preview(q: dict):
        """The model a SimulateSpec's model and structure would build: its parameters,
        compartments, assumptions and R0 at the defaults."""
        from ..experiments.run import model_for
        from ..experiments.specs import StructureSpec
        from ..models.analysis import summary

        spec = StructureSpec.model_validate(q.get("structure") or {})
        m = model_for(str(q.get("model", "seir")), spec)
        return to_json({
            "key": m.key, "compartments": m.shown, "size": len(m.compartments),
            "groups": [{"label": label, "key": k} for label, k in m.strata],
            "parameters": [asdict(p) for p in m.parameters], "assumptions": m.assumptions,
            "analysis": summary(m, m.defaults),
        })

    @app.get("/api/datasets")
    def datasets():
        return {"bundled": [d.to_dict(series=False) for d in list_datasets()],
                "imported": [d.to_dict(series=False) for d in store.imported()],
                "covid": sorted(covid_places()["places"])}

    @app.get("/api/datasets/{key}")
    def dataset(key: str):
        try:
            d = store.dataset(key)
        except ValueError as e:
            raise HTTPException(404, str(e)) from None
        return to_json({**d.to_dict(),
                        "issues": [asdict(i) for i in
                                   validate(d.dates, d.counts, d.population, d.kind)]})

    @app.post("/api/datasets")
    def import_dataset(q: ImportRequest):
        dates, counts = parse_csv(q.csv, q.date_column, q.count_column)
        dates, counts, log = clean(dates, counts, q.sort, q.fill_gaps, q.negatives_to_missing,
                                   q.weekly)
        issues = validate(dates, counts, q.population, q.kind)
        ok = not any(i.level == "error" for i in issues)
        out = {"issues": [asdict(i) for i in issues], "changes": log, "ok": ok,
               "dates": dates, "counts": counts, "key": None}
        if ok and not q.dry_run:
            import pandas as pd
            step = int((pd.Timestamp(dates[1]) - pd.Timestamp(dates[0])).days)
            out["key"] = store.add_dataset({
                "name": q.name, "disease": q.disease, "place": q.place, "kind": q.kind,
                "interval": step, "population": q.population, "citation": q.citation,
                "notes": " ".join(["Imported by a user.", *log]), "source": {},
                "dates": dates, "counts": counts})
        return to_json(out)

    @app.delete("/api/datasets/{key}", status_code=204)
    def delete_dataset(key: str):
        if not store.delete_dataset(key):
            raise HTTPException(404, "Only imported datasets can be deleted, and this is not one.")

    @app.get("/api/world")
    def world():
        d, places = covid_weekly(), covid_places()
        names = list(places["places"])
        return to_json({
            "weeks": list(d.index.strftime("%Y-%m-%d")),
            "places": [{"name": n, **places["places"][n]} for n in names],
            "cases": [[v if v >= 0 else None for v in d[n].tolist()] for n in names],
            "citation": places["citation"], "source": places["source"]})

    @app.post("/api/run/{kind}")
    def run_now(kind: str, spec: dict):
        if kind not in KINDS:
            raise HTTPException(404, f"Unknown experiment type '{kind}'.")
        spec, result = run(kind, spec, store.dataset)
        return {"spec": spec, "result": result}

    @app.get("/api/experiments")
    def experiments():
        return store.list()

    @app.post("/api/experiments", status_code=201)
    def save(q: SaveRequest):
        return store.save(q.name, q.kind, q.spec, q.notes)

    def _get(id: str):
        e = store.get(id)
        if e is None:
            raise HTTPException(404, "There is no experiment with this id.")
        return e

    @app.get("/api/experiments/{id}")
    def experiment(id: str):
        return _get(id)

    @app.delete("/api/experiments/{id}", status_code=204)
    def delete(id: str):
        if not store.delete(id):
            raise HTTPException(404, "There is no experiment with this id.")

    @app.post("/api/experiments/{id}/reproduce")
    def reproduce(id: str):
        _get(id)
        return store.reproduce(id)

    @app.get("/api/experiments/{id}/report")
    def report(id: str):
        return Response(markdown(_get(id)), media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="epiloom-{id[:8]}.md"'})

    @app.get("/api/study")
    def study():
        f = Path(os.environ.get("EPILOOM_RESEARCH", ROOT / "research")) / "results.json"
        if not f.is_file():
            raise HTTPException(404, "The study results are not installed with this copy.")
        return FileResponse(f, media_type="application/json")

    dist = frontend or Path(os.environ.get("EPILOOM_FRONTEND", ROOT / "frontend/dist"))
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app
