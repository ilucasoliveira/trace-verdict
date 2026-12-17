import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from threading import Barrier
from time import monotonic, sleep

import pytest
from scripted_model import RECONCILES, RETRIES, use_raw

from traceverdict import manifest
from traceverdict.cli import main
from traceverdict.manifest import connect, pending, results
from traceverdict.replay import load_trace, record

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


def test_workers_share_the_batch_without_repeating_a_run(monkeypatch):
    runs = Counter()
    # Nobody passes the barrier unless four runs are open at the same time.
    together = Barrier(4, timeout=20)

    def slow_record(scenario, client, *args):
        trace = record(scenario, client, *args)
        runs[scenario.description, client] += 1
        together.wait()
        return trace

    monkeypatch.setattr(manifest, "record", slow_record)
    assert main(["batch", "first", "naive", "reconciling", "--workers", "4"]) == 0
    assert len(runs) == 40
    assert set(runs.values()) == {1}


# Finishes two runs, then holds the third one open until it is killed.
STUCK_WORKER = """
import time
from traceverdict import cli, manifest

record, runs = manifest.record, []

def stuck(*args):
    runs.append(args)
    if len(runs) == 3:
        print("stuck", flush=True)
        time.sleep(600)
    return record(*args)

manifest.record = stuck
cli.main(["batch", "first", "naive"])
"""


def test_batch_continues_after_its_process_is_killed(monkeypatch, capsys):
    process = subprocess.Popen(
        [sys.executable, "-c", STUCK_WORKER], stdout=subprocess.PIPE, text=True
    )
    try:
        assert "stuck\n" in iter(process.stdout.readline, "")
        with connect() as db:
            assert pending(db, "first") == 18
            # The run in progress is locked, so a second process cannot take it.
            free = "SELECT 1 FROM runs WHERE status = 'pending' FOR UPDATE SKIP LOCKED"
            assert len(db.execute(free).fetchall()) == 17
            process.kill()
            process.wait()
            deadline = monotonic() + 10
            while len(db.execute(free).fetchall()) < 18 and monotonic() < deadline:
                sleep(0.05)
    finally:
        process.kill()
        process.communicate()

    runs = []
    monkeypatch.setattr(
        manifest, "record", lambda *args: runs.append(args) or record(*args)
    )
    assert main(["batch", "first", "naive"]) == 0
    assert len(runs) == 18
    assert "naive: 4 of 20 judged runs passed" in capsys.readouterr().out


def test_run_without_a_verdict_is_tried_again(model_server, one_case, capsys):
    model_server.replies = [(500, {})]
    assert main(["batch", "first", "v1"]) == 1
    assert "infrastructure error: 1" in capsys.readouterr().out
    model_server.replies = [*RECONCILES]
    assert main(["batch", "first", "v1"]) == 0
    assert "scripted-v1: 1 of 1 judged runs passed" in capsys.readouterr().out


def test_defect_in_a_worker_is_not_hidden(monkeypatch):
    def broken(*args):
        raise RuntimeError("defect")

    monkeypatch.setattr(manifest, "record", broken)
    with pytest.raises(RuntimeError, match="defect"):
        main(["batch", "first", "naive", "--workers", "2"])
    with connect() as db:
        assert pending(db, "first") == 20
