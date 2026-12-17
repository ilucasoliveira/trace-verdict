import shutil
from pathlib import Path

import pytest
from scripted_model import RECONCILES, RETRIES, use_raw

from traceverdict.cli import main
from traceverdict.manifest import connect, results
from traceverdict.replay import load_trace

ROOT = Path(__file__).parent.parent


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch, manifest_database):
    shutil.copytree(ROOT / "cases", tmp_path / "cases")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def one_case(workspace):
    for path in (workspace / "cases").iterdir():
        if path.stem != "lost_ack_once":
            path.unlink()


def test_batch_saves_the_same_traces_as_record(capsys):
    assert main(["batch", "first", "naive", "reconciling"]) == 0
    with connect() as db:
        for client in ["naive", "reconciling"]:
            saved = results(db, "first", client)
            assert len(saved) == 20
            for id, trace in saved.items():
                assert trace == load_trace(ROOT / "traces" / f"{id}.{client}.json")

    output = capsys.readouterr().out
    assert "naive: 4 of 20 judged runs passed" in output
    assert "reconciling: 20 of 20 judged runs passed" in output


def test_batch_is_compared_by_pair(capsys):
    main(["batch", "first", "naive", "reconciling"])
    capsys.readouterr()
    assert main(["compare", "naive", "reconciling", "--batch", "first"]) == 0
    assert "fixed: 16 (" in capsys.readouterr().out
    assert main(["compare", "reconciling", "naive", "--batch", "first"]) == 1


def test_finished_run_is_not_repeated(model_server, one_case):
    model_server.replies = [*RETRIES]
    assert main(["batch", "first", "v1"]) == 0
    asked = len(model_server.requests)
    assert main(["batch", "first", "v1"]) == 0
    assert len(model_server.requests) == asked


def test_batch_keeps_the_scenario_it_was_planned_with(model_server, one_case):
    model_server.replies = [(500, {})]
    assert main(["batch", "first", "v1"]) == 1
    path = Path("cases/lost_ack_once.json")
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"lost_create_acks": 1', '"lost_create_acks": 0'))
    main(["batch", "first", "v1", "naive"])
    with connect() as db:
        row = db.execute("SELECT scenario FROM runs WHERE version = 'scripted-v1'")
        assert row.fetchone()["scenario"]["lost_create_acks"] == 1


def test_null_character_from_the_model_is_saved(model_server, one_case):
    create = '{"owner": "Ana", "title": "\\u0000", "start": "2026-01-05T11:00:00"}'
    model_server.replies = [use_raw("create", create), *RECONCILES]
    assert main(["batch", "first", "v1"]) == 0
    with connect() as db:
        trace = results(db, "first", "scripted-v1")["lost_ack_once"]
    assert trace.calls[0].title == "\0"


def test_missing_database_is_a_readable_error(monkeypatch, capsys):
    monkeypatch.setenv("TRACEVERDICT_DATABASE_URL", "postgresql://u:hush@127.0.0.1:1/d")
    with pytest.raises(SystemExit) as error:
        main(["batch", "first", "naive"])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "manifest database failed" in message
    assert "hush" not in message
