import shutil
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from scripted_model import RETRIES, use

from traceverdict.api import app
from traceverdict.replay import load_trace, replay

ROOT = Path(__file__).parent.parent


@pytest.fixture
def api(tmp_path, monkeypatch):
    shutil.copytree(ROOT / "cases", tmp_path / "cases")
    monkeypatch.chdir(tmp_path)
    return TestClient(app)


@pytest.mark.parametrize(
    ("client", "violations"),
    [("naive", ["one_at_new_time", "no_duplicates"]), ("reconciling", [])],
)
def test_run_is_judged_and_can_be_read_later(api, client, violations):
    created = api.post("/runs", json={"scenario_id": "lost_ack_once", "client": client})
    assert created.status_code == 201
    assert created.json()["trace"]["violations"] == violations

    # A new client shares nothing with the first one except the saved file.
    read = TestClient(app).get(f"/runs/{created.json()['id']}")
    assert read.status_code == 200
    assert read.json() == created.json()


def test_saved_run_can_be_replayed(api, tmp_path):
    body = {"scenario_id": "lost_ack_once", "client": "naive"}
    id = api.post("/runs", json=body).json()["id"]
    trace = load_trace(tmp_path / "runs" / f"{id}.json")
    assert replay(trace, tmp_path / "calendar.db") == trace


@pytest.mark.parametrize("scenario_id", ["missing", "../cases/lost_ack_once"])
def test_unknown_scenario_is_not_found(api, tmp_path, scenario_id):
    body = {"scenario_id": scenario_id, "client": "naive"}
    assert api.post("/runs", json=body).status_code == 404
    assert not (tmp_path / "runs").exists()


def test_invalid_input_is_rejected(api):
    body = {"scenario_id": "lost_ack_once", "client": "unknown"}
    assert api.post("/runs", json=body).status_code == 422
    assert api.get("/runs/not-a-uuid").status_code == 422


def test_unknown_field_is_rejected(api, tmp_path):
    body = {"scenario_id": "lost_ack_once", "client": "naive", "prompt": "v2"}
    response = api.post("/runs", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "prompt"]
    assert not (tmp_path / "runs").exists()


def test_model_run_is_judged(api, model_server):
    model_server.replies = [*RETRIES]
    body = {"scenario_id": "lost_ack_once", "client": "model"}
    trace = api.post("/runs", json=body).json()["trace"]
    assert trace["violations"] == ["one_at_new_time", "no_duplicates"]


def test_model_server_failure_saves_no_run(api, model_server, tmp_path):
    model_server.replies = [use("list"), (500, {})]
    body = {"scenario_id": "lost_ack_once", "client": "model"}
    assert api.post("/runs", json=body).status_code == 503
    assert not (tmp_path / "runs").exists()


def test_unknown_run_is_not_found(api):
    assert api.get(f"/runs/{uuid4()}").status_code == 404
