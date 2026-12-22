"""Saves experiments and imported datasets in PostgreSQL, or SQLite for a single user."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, defer, mapped_column

from ..data import Dataset, get_dataset
from .run import environment, fingerprint, run


class Base(DeclarativeBase):
    pass


class Experiment(Base):
    __tablename__ = "experiments"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(20), index=True)
    spec: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    fingerprint: Mapped[str] = mapped_column(String(64))
    environment: Mapped[dict] = mapped_column(JSON)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    def to_dict(self, full=True) -> dict:
        d = {k: getattr(self, k) for k in ("id", "name", "notes", "kind", "spec", "fingerprint",
                                           "environment")}
        d["created"] = self.created.isoformat()
        if full:
            d["result"] = self.result
        return d


class ImportedDataset(Base):
    __tablename__ = "datasets"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    body: Mapped[dict] = mapped_column(JSON)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Store:
    def __init__(self, url: str | None = None):
        url = url or os.environ.get("EPILOOM_DATABASE_URL", "sqlite:///epiloom.db")
        self.engine = create_engine(url)
        Base.metadata.create_all(self.engine)

    # Datasets

    def dataset(self, key: str) -> Dataset:
        if not key.startswith("import:"):
            return get_dataset(key)
        with Session(self.engine) as s:
            row = s.get(ImportedDataset, key)
            if row is None:
                raise ValueError(f"Unknown dataset '{key}'.")
            b = dict(row.body)
        b["dates"] = tuple(b["dates"])
        b["counts"] = tuple(float("nan") if c is None else c for c in b["counts"])
        return Dataset(key=key, **b)

    def imported(self) -> list[Dataset]:
        with Session(self.engine) as s:
            keys = s.scalars(select(ImportedDataset.key).order_by(ImportedDataset.created)).all()
        return [self.dataset(k) for k in keys]

    def add_dataset(self, body: dict) -> str:
        key = f"import:{uuid.uuid4().hex[:12]}"
        body = {**body, "counts": [None if c != c else c for c in body["counts"]],
                "dates": list(body["dates"])}
        with Session(self.engine) as s:
            s.add(ImportedDataset(key=key, body=body, created=datetime.now(timezone.utc)))
            s.commit()
        return key

    def delete_dataset(self, key: str) -> bool:
        with Session(self.engine) as s:
            row = s.get(ImportedDataset, key)
            if row is None:
                return False
            s.delete(row)
            s.commit()
            return True

    # Experiments

    def save(self, name: str, kind: str, spec: dict, notes: str = "") -> dict:
        """Run and store. The result always comes from running the specification here, never from
        the caller, so a stored result is known to match its settings."""
        spec, result = run(kind, spec, self.dataset)
        e = Experiment(id=uuid.uuid4().hex, name=name, notes=notes, kind=kind, spec=spec,
                       result=result, fingerprint=fingerprint(result), environment=environment(),
                       created=datetime.now(timezone.utc))
        with Session(self.engine) as s:
            s.add(e)
            s.commit()
            return e.to_dict()

    def list(self) -> list[dict]:
        with Session(self.engine) as s:
            q = select(Experiment).options(defer(Experiment.result)).order_by(
                Experiment.created.desc())
            return [e.to_dict(full=False) for e in s.scalars(q)]

    def get(self, id: str) -> dict | None:
        with Session(self.engine) as s:
            e = s.get(Experiment, id)
            return e.to_dict() if e else None

    def delete(self, id: str) -> bool:
        with Session(self.engine) as s:
            e = s.get(Experiment, id)
            if e is None:
                return False
            s.delete(e)
            s.commit()
            return True

    def reproduce(self, id: str) -> dict | None:
        """Run a stored experiment again and compare the outcome with what was saved."""
        e = self.get(id)
        if e is None:
            return None
        _, result = run(e["kind"], e["spec"], self.dataset)
        new = fingerprint(result)
        return {"identical": new == e["fingerprint"], "saved": e["fingerprint"], "now": new,
                "saved_environment": e["environment"], "environment": environment()}
