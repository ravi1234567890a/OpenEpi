import json

import pytest
from fastapi.testclient import TestClient

from openepi.api import create_app
from openepi.cli import main
from openepi.experiments import run
from openepi.experiments.run import fingerprint

CSV = "date,cases\n" + "\n".join(f"2024-01-{d:02d},{c}" for d, c in
                                 enumerate([1, 3, 7, 15, 28, 45, 60, 66, 58, 41, 25, 13, 6, 2], 1))
FREE = {"beta": {"low": 0.05, "high": 5}, "infectious_period": {"low": 0.5, "high": 20},
        "initial_infected": {"low": 0.05, "high": 50}}


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(f"sqlite:///{tmp_path}/t.db", frontend=tmp_path / "none"))


def test_catalogue(client):
    assert client.get("/api/health").json()["ok"]
    assert len(client.get("/api/models").json()["models"]) == 8
    d = client.get("/api/datasets").json()
    assert len(d["bundled"]) == 6 and "Germany" in d["covid"]
    assert client.get("/api/datasets/covid:Germany").status_code == 200
    assert client.get("/api/datasets/nope").status_code == 404
    w = client.get("/api/world").json()
    assert len(w["cases"]) == len(w["places"]) and len(w["cases"][0]) == len(w["weeks"])


@pytest.mark.parametrize("kind,spec", [
    ("simulate", {"stochastic_runs": 20, "interventions": [{"start": 20, "end": 50, "reduction": .5}]}),
    ("fit", {"free": FREE, "iterations": 300}),
    ("network", {"people": 300, "runs": 5}),
    ("forecast", {"every": 40}),
    ("rt", {}),
])
def test_every_kind_runs_saves_reports_and_reproduces(client, kind, spec):
    e = client.post("/api/experiments", json={"name": "a|b", "kind": kind, "spec": spec})
    assert e.status_code == 201, e.text
    e = e.json()
    assert client.post(f"/api/experiments/{e['id']}/reproduce").json()["identical"]
    r = client.get(f"/api/experiments/{e['id']}/report")
    assert "## Results" in r.text and e["fingerprint"][:16] in r.text
    assert ("Simulated" in r.text) == (kind in ("simulate", "network"))
    assert [x["id"] for x in client.get("/api/experiments").json()] == [e["id"]]
    assert client.delete(f"/api/experiments/{e['id']}").status_code == 204
    assert client.get(f"/api/experiments/{e['id']}").status_code == 404


@pytest.mark.parametrize("kind,spec", [
    ("simulate", {"days": -1}), ("simulate", {"model": "zzz"}), ("simulate", {"typo": 1}),
    ("simulate", {"params": {"beta": -1}}), ("simulate", {"stochastic_runs": 500, "days": 3650}),
    ("simulate", {"params": {"infectious_period": 0}}),
    ("fit", {"free": {}}), ("fit", {"free": {"beta": {"low": 2, "high": 1}}}),
    ("fit", {"free": FREE, "dataset": "nope"}),
    ("network", {"people": 10_000, "runs": 100}), ("network", {"people": 50, "mean_degree": 40}),
    ("forecast", {"dataset": "flu_school_1978"}), ("rt", {"dataset": "zika_yap_2007"}),
])
def test_bad_requests_get_a_readable_error(client, kind, spec):
    r = client.post(f"/api/run/{kind}", json=spec)
    assert r.status_code == 422 and isinstance(r.json()["detail"], str) and r.json()["detail"]


def test_import_check_fit_and_delete(client):
    body = {"csv": CSV, "name": "Mine", "population": 1000}
    assert client.post("/api/datasets", json={**body, "dry_run": True}).json()["key"] is None
    key = client.post("/api/datasets", json=body).json()["key"]
    r = client.post("/api/run/fit", json={"dataset": key, "free": FREE, "bayes": False})
    assert r.status_code == 200, r.text
    assert client.delete(f"/api/datasets/{key}").status_code == 204
    assert client.get(f"/api/datasets/{key}").status_code == 404
    bad = client.post("/api/datasets", json={**body, "csv": CSV.replace(",66", ",-66")}).json()
    assert not bad["ok"] and bad["key"] is None


def test_seed_changes_random_results_only():
    a, b, c = (run("simulate", {"stochastic_runs": 10, "seed": s})[1] for s in (1, 1, 2))
    assert fingerprint(a) == fingerprint(b) != fingerprint(c)
    assert a["compartments"] == c["compartments"]


def test_command_line(tmp_path, capsys):
    f = tmp_path / "e.json"
    f.write_text(json.dumps({"kind": "simulate", "spec": {"days": 10}}))
    assert main(["run", str(f)]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["simulated"]
    f.write_text("{}")
    assert main(["run", str(f)]) == 1
