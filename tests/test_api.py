import json

import pytest
from fastapi.testclient import TestClient

from epiloom.api import create_app
from epiloom.cli import main
from epiloom.experiments import run
from epiloom.experiments.run import fingerprint

CSV = "date,cases\n" + "\n".join(f"2024-01-{d:02d},{c}" for d, c in
                                 enumerate([1, 3, 7, 15, 28, 45, 60, 66, 58, 41, 25, 13, 6, 2], 1))
FREE = {"beta": {"low": 0.05, "high": 5}, "infectious_period": {"low": 0.5, "high": 20},
        "initial_infected": {"low": 0.05, "high": 50}}


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(f"sqlite:///{tmp_path}/t.db", frontend=tmp_path / "none"))


def test_catalogue(client):
    assert client.get("/api/health").json()["ok"]
    models = {m["key"]: m for m in client.get("/api/models").json()["models"]}
    assert len(models) == 11
    # Stages and age groups are shown as S, E, I and R, so the interface treats them like SEIR.
    assert models["seir_gamma"]["compartments"] == models["seir_age"]["compartments"] == [
        "S", "E", "I", "R"]
    assert [g["key"] for g in models["seir_age"]["groups"]] == ["child", "adult", "older"]
    d = client.get("/api/datasets").json()
    assert len(d["bundled"]) == 10 and "Germany" in d["covid"]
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


def test_age_model_reports_each_group(client):
    r = client.post("/api/run/simulate", json={
        "model": "seir_age", "immune_fraction": 0.2, "stochastic_runs": 5,
        "params": {"child_contacts": 2.0, "older_contacts": 0.5}}).json()["result"]
    groups = {g["label"].split(",")[0]: g for g in r["by_group"]}
    assert set(r["compartments"]) == {"S", "E", "I", "R"}
    assert sum(g["people"] for g in groups.values()) == pytest.approx(1e5, rel=1e-6)
    # Busier groups are infected more, and nobody can exceed the 80% who started susceptible.
    assert groups["Children"]["attack_rate"] > groups["Adults"]["attack_rate"] > groups[
        "Older adults"]["attack_rate"]
    assert max(g["attack_rate"] for g in groups.values()) < 0.8
    bad = client.post("/api/run/simulate", json={
        "model": "seir_age", "params": {"child_share": 0.6, "older_share": 0.4}})
    assert bad.status_code == 422 and "adults" in bad.text


def test_staged_model_fits_prevalence_data(client):
    r = client.post("/api/run/fit", json={"model": "seir_gamma", "free": FREE, "bayes": False,
                                         "fixed": {"latent_period": 1.0}}).json()
    assert r["result"]["r0"] > 1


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
    f.write_text("[1]")
    assert main(["run", str(f)]) == 1
    f.write_text(json.dumps({"kind": "simulate", "spec": {"days": -1}}))
    assert main(["run", str(f)]) == 1
    assert "days: " in capsys.readouterr().err


@pytest.mark.parametrize("kind,spec,words", [
    ("population", {"people": 1000, "overrides": {"latent_period": None}}, "cannot be left empty"),
    ("population", {"people": 1000, "overrides": {"dispersion_k": None}}, "cannot be left empty"),
    ("pandemic", {"overrides": {"infectious_period": None}}, "cannot be left empty"),
    ("pandemic", {"seed_country": "ZZZ"}, "Unknown seed country"),
    ("pandemic", {"only": ["USA", "CAN"], "seed_country": "CHN"}, "must be one of"),
])
def test_blank_or_wrong_disease_settings_are_refused_clearly(client, kind, spec, words):
    r = client.post(f"/api/run/{kind}", json=spec)
    assert r.status_code == 422 and words in r.json()["detail"]


def test_seed_country_is_not_case_sensitive(client):
    spec = {"only": ["usa", "can"], "seed_country": "usa", "days": 60, "seed_infections": 500}
    r = client.post("/api/run/pandemic", json=spec)
    assert r.status_code == 200, r.text


def test_changing_the_fatality_changes_deaths(client):
    from epiloom.diseases import get_disease
    d = get_disease("covid_ancestral")
    ages = [30, 60, 85]
    assert d.age_fatality(ages, d.value("cfr")) == pytest.approx(d.age_fatality(ages))
    double = d.age_fatality(ages, 2 * d.value("cfr"))
    assert double == pytest.approx([min(1, 2 * x) for x in d.age_fatality(ages)])
    flat = get_disease("measles")
    assert flat.age_fatality([5, 80], 0.02) == pytest.approx([0.02, 0.02])
    base = {"only": ["USA", "CAN", "MEX"], "seed_country": "USA", "days": 200,
            "seed_infections": 2000, "trigger": None}
    low = client.post("/api/run/pandemic", json=base).json()["result"]["totals"]["deaths"]
    high = client.post("/api/run/pandemic", json={
        **base, "overrides": {"cfr": 3 * d.value("cfr")}}).json()["result"]["totals"]["deaths"]
    assert high > 2 * low


def test_sampler_work_is_capped(client):
    r = client.post("/api/run/fit", json={"free": FREE, "chains": 64, "iterations": 6000})
    assert r.status_code == 422 and "chains x iterations" in r.json()["detail"]


def _app(tmp_path, **env):
    from epiloom.api.guard import Settings

    return create_app(f"sqlite:///{tmp_path}/g.db", frontend=tmp_path / "none",
                      settings=Settings(env))


def test_server_answers_only_this_machine_by_default(tmp_path):
    far = TestClient(_app(tmp_path), client=("203.0.113.9", 5000))
    assert far.get("/api/models").status_code == 403
    near = TestClient(_app(tmp_path), client=("127.0.0.1", 5000))
    assert near.get("/api/models").status_code == 200
    assert near.get("/api/health").json()["access"] == "this machine only"
    opened = TestClient(_app(tmp_path, EPILOOM_ALLOW_REMOTE="1"), client=("203.0.113.9", 5000))
    assert opened.get("/api/models").status_code == 200


def test_token_mode_for_a_trusted_group(tmp_path):
    token = "a-long-shared-secret-123"
    c = TestClient(_app(tmp_path, EPILOOM_TOKEN=token), client=("203.0.113.9", 5000))
    assert c.get("/api/models").status_code == 401
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/models", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert c.get("/?token=wrong", follow_redirects=False).status_code == 401
    r = c.get(f"/?token={token}", follow_redirects=False)
    assert r.status_code == 303 and "epiloom_token" in r.headers["set-cookie"]
    assert c.get("/api/models").status_code == 200  # the cookie now carries the token
    import pytest

    from epiloom.api.guard import Settings
    with pytest.raises(ValueError, match="16 characters"):
        Settings({"EPILOOM_TOKEN": "short"})


def test_body_size_and_rate_limits(tmp_path):
    c = TestClient(_app(tmp_path, EPILOOM_MAX_BODY="2000", EPILOOM_RUNS_PER_MINUTE="2"))
    big = {"model": "sir", "params": {}, "padding": "x" * 5000}
    assert c.post("/api/run/simulate", json=big).status_code == 413
    ok = {"model": "sir", "days": 10}
    assert c.post("/api/run/simulate", json=ok).status_code == 200
    assert c.post("/api/run/simulate", json=ok).status_code == 200
    assert c.post("/api/run/simulate", json=ok).status_code == 429
