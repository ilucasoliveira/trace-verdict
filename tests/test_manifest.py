import os
import shutil
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from threading import Barrier
from time import monotonic, sleep

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from scripted_model import RECONCILES, RETRIES, use_raw

from traceverdict import manifest
from traceverdict.agents.model import PROMPTS
from traceverdict.cli import main
from traceverdict.manifest import (
    connect,
    pending,
    plan,
    results,
    run_next,
    versions_of,
    without_verdict,
)
from traceverdict.replay import load_trace, record
from traceverdict.scenario import load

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
            assert len(saved) == 40
            for id, traces in saved.items():
                assert traces == [load_trace(ROOT / "traces" / f"{id}.{client}.json")]

    output = capsys.readouterr().out
    assert "naive: 9 of 40 judged runs passed" in output
    assert "reconciling: 40 of 40 judged runs passed" in output


def test_batch_is_compared_by_pair(capsys):
    main(["batch", "first", "naive", "reconciling"])
    capsys.readouterr()
    assert main(["compare", "naive", "reconciling", "--batch", "first"]) == 0
    assert "fixed: 31 (" in capsys.readouterr().out
    assert main(["compare", "reconciling", "naive", "--batch", "first"]) == 1


def test_rule_based_clients_are_never_flaky(capsys):
    assert main(["batch", "first", "naive", "reconciling", "--repeat", "2"]) == 0
    output = capsys.readouterr().out
    assert "naive: 18 of 80 judged runs passed" in output
    assert "scenarios: always passed 9, never passed 31, flaky 0" in output
    assert "reconciling: 80 of 80 judged runs passed" in output
    assert "scenarios: always passed 40, never passed 0, flaky 0" in output


def test_repeats_are_planned_once(one_case, capsys):
    assert main(["batch", "first", "naive", "--repeat", "3"]) == 0
    assert main(["batch", "first", "naive", "--repeat", "3"]) == 0
    assert main(["batch", "first", "naive", "--repeat", "4"]) == 0
    with connect() as db:
        [traces] = results(db, "first", "naive").values()
    assert len(traces) == 4
    assert "#4: done" in capsys.readouterr().out


def test_every_scenario_runs_once_before_any_repeats(one_case, capsys):
    """A batch stopped early must still have covered every scenario and version."""
    main(["batch", "first", "naive", "reconciling", "--repeat", "2"])
    lines = [line for line in capsys.readouterr().out.splitlines() if "#" in line]
    assert lines == [
        "naive lost_ack_once #1: done",
        "reconciling lost_ack_once #1: done",
        "naive lost_ack_once #2: done",
        "reconciling lost_ack_once #2: done",
    ]


def test_one_attempt_is_reported_as_before(one_case, capsys):
    assert main(["batch", "first", "naive", "--repeat", "1"]) == 0
    assert "scenarios:" not in capsys.readouterr().out


def test_repeated_batch_is_compared_on_every_attempt(capsys):
    main(["batch", "first", "naive", "reconciling", "--repeat", "2"])
    assert main(["compare", "naive", "reconciling", "--batch", "first"]) == 0
    output = capsys.readouterr().out
    assert "fixed: 31 (" in output
    assert "both passed: 9 (" in output
    assert "unstable: 0\n" in output


def test_comparison_shows_different_numbers_of_attempts(one_case, capsys):
    """Passing once out of once is weaker than passing every time out of three."""
    main(["batch", "first", "naive", "--repeat", "3"])
    main(["batch", "first", "reconciling"])
    capsys.readouterr()
    assert main(["compare", "naive", "reconciling", "--batch", "first"]) == 0
    output = capsys.readouterr().out
    assert "  different number of attempts: 1 (lost_ack_once 3 -> 1)\n" in output

    main(["batch", "first", "reconciling", "--repeat", "3"])
    capsys.readouterr()
    assert main(["compare", "naive", "reconciling", "--batch", "first"]) == 0
    assert "different number" not in capsys.readouterr().out


def test_unfinished_batch_is_not_compared(workspace, capsys):
    # The first scenario passes on both sides; the regression is in the second.
    scenarios = {
        id: load(workspace / "cases" / f"{id}.json")
        for id in ["afternoon_meeting", "lost_ack_once"]
    }
    command = ["compare", "reconciling", "naive", "--batch", "first"]
    with connect() as db:
        plan(db, "first", ["naive", "reconciling"], scenarios)
        run_next(db, "first")
        run_next(db, "first")
        with pytest.raises(SystemExit) as error:
            main(command)
        assert error.value.code == 2
        assert "batch first has 2 pending runs" in capsys.readouterr().err

        while run_next(db, "first"):
            pass
    assert main(command) == 1
    assert "regressed: 1 (lost_ack_once)" in capsys.readouterr().out


def test_pending_runs_of_other_versions_do_not_block_a_comparison(one_case, capsys):
    main(["batch", "first", "naive", "reconciling"])
    scenarios = {"lost_ack_once": load(Path("cases/lost_ack_once.json"))}
    with connect() as db:
        plan(db, "first", ["v1"], scenarios)
        plan(db, "second", ["naive"], scenarios)
        assert pending(db, "first") == 1
    assert main(["compare", "naive", "reconciling", "--batch", "first"]) == 0
    assert "without a verdict" not in capsys.readouterr().out


def test_batches_in_one_database_are_independent(model_server, one_case):
    model_server.replies = [(500, {})]
    assert main(["batch", "failed", "v1"]) == 1
    scenarios = {"lost_ack_once": load(Path("cases/lost_ack_once.json"))}
    others = "SELECT * FROM runs WHERE batch <> 'mine' ORDER BY batch"
    with connect() as db:
        plan(db, "waiting", ["naive"], scenarios)
        before = db.execute(others).fetchall()
        assert [row["status"] for row in before] == ["error", "pending"]

        plan(db, "mine", ["naive"], scenarios)
        assert run_next(db, "mine") == "naive lost_ack_once #1: done"
        assert run_next(db, "mine") is None
        assert db.execute(others).fetchall() == before
        assert versions_of(db, "mine") == ["naive"]
        assert without_verdict(db, "failed", "scripted-v1") == 1
        assert without_verdict(db, "mine", "scripted-v1") == 0


def test_run_uses_the_prompt_and_model_it_was_planned_with(
    model_server, one_case, monkeypatch
):
    scenarios = {"lost_ack_once": load(Path("cases/lost_ack_once.json"))}
    model_server.replies = [*RECONCILES]
    with connect() as db:
        plan(db, "first", ["v2"], scenarios)
        monkeypatch.setenv("TRACEVERDICT_MODEL", "other")
        run_next(db, "first")
    asked = model_server.requests[0]
    assert asked["model"] == "scripted"
    assert asked["messages"][0]["content"] == PROMPTS["v2"]


def test_batch_with_a_run_held_elsewhere_does_not_exit_with_success(one_case, capsys):
    scenarios = {"lost_ack_once": load(Path("cases/lost_ack_once.json"))}
    with connect() as db:
        plan(db, "first", ["naive"], scenarios)
        with db.transaction():
            db.execute("SELECT 1 FROM runs FOR UPDATE")
            assert main(["batch", "first", "naive", "reconciling"]) == 1
    output = capsys.readouterr().out
    assert "reconciling: 1 of 1 judged runs passed" in output
    assert "1 runs still pending" in output


def test_comparison_shows_attempts_without_a_verdict(model_server, one_case, capsys):
    model_server.replies = [*RECONCILES, (500, {})]
    assert main(["batch", "first", "reconciling", "v1", "--repeat", "2"]) == 1
    capsys.readouterr()
    assert main(["compare", "reconciling", "scripted-v1", "--batch", "first"]) == 0
    output = capsys.readouterr().out
    assert "both passed: 1 (lost_ack_once)" in output
    assert "scripted-v1 runs without a verdict: 1" in output
    assert "reconciling runs without a verdict" not in output


def test_repeated_batch_is_not_exported_by_one_attempt(tmp_path, capsys):
    main(["batch", "first", "naive", "--repeat", "2"])
    with pytest.raises(SystemExit) as error:
        main(["export", "naive", str(tmp_path / "out"), "--batch", "first"])
    assert error.value.code == 2
    assert "naive has repeated runs in batch first" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


# The table as phase 3 left it, before attempts existed.
OLD_SCHEMA = """
CREATE TABLE runs (
    batch TEXT NOT NULL,
    version TEXT NOT NULL,
    scenario_id TEXT NOT NULL,
    client TEXT NOT NULL,
    model TEXT,
    prompt TEXT,
    scenario JSON NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'done', 'error')),
    trace JSON,
    error TEXT,
    PRIMARY KEY (batch, version, scenario_id),
    CHECK ((status = 'done') = (trace IS NOT NULL))
)
"""


def test_batch_from_before_repeats_gets_more_attempts(one_case):
    scenario = load(Path("cases/lost_ack_once.json")).model_dump_json()
    url = os.environ["TRACEVERDICT_DATABASE_URL"]
    with psycopg.connect(url, autocommit=True) as old:
        old.execute(OLD_SCHEMA)
        old.execute(
            "INSERT INTO runs (batch, version, scenario_id, client, scenario, "
            "status, error) VALUES ('old', 'naive', 'lost_ack_once', 'naive', %s, "
            "'error', 'server down')",
            (scenario,),
        )
    with connect() as db:
        row = db.execute("SELECT attempt, error FROM runs").fetchone()
    assert row == {"attempt": 1, "error": "server down"}

    # Attempt 2 shares the old primary key, so this fails without the migration.
    assert main(["batch", "old", "naive", "--repeat", "2"]) == 0
    with connect() as db:
        assert [len(t) for t in results(db, "old", "naive").values()] == [2]


def at_once(*tasks):
    """Start every task at the same moment and return what each one returned."""
    ready = Barrier(len(tasks), timeout=20)

    def start(task):
        ready.wait()
        return task()

    with ThreadPoolExecutor(len(tasks)) as pool:
        return list(pool.map(start, tasks))


@pytest.mark.parametrize("schema", [None, OLD_SCHEMA], ids=["new", "migrated"])
def test_processes_can_prepare_the_table_at_once(schema):
    url = os.environ["TRACEVERDICT_DATABASE_URL"]
    for _ in range(5):  # One round could be lucky.
        if schema:
            with psycopg.connect(url, autocommit=True) as old:
                old.execute(schema)
        for db in at_once(*[connect] * 4):
            db.close()
        with connect() as db:
            assert db.execute("SELECT attempt FROM runs").fetchall() == []
            db.execute("DROP TABLE runs")


def test_processes_can_plan_the_same_batch_at_once():
    cases = {path.stem: load(path) for path in Path("cases").glob("*.json")}
    clients = ["naive", "reconciling"]
    with connect() as first, connect() as second:
        for number in range(5):
            batch = f"batch-{number}"
            # Opposite orders make each one wait for rows of the other.
            at_once(
                partial(plan, first, batch, clients, cases),
                partial(plan, second, batch, clients[::-1], cases),
            )
            assert pending(first, batch) == 80


def test_finished_run_is_not_repeated(model_server, one_case):
    model_server.replies = [*RETRIES]
    assert main(["batch", "first", "v1"]) == 0
    asked = len(model_server.requests)
    assert main(["batch", "first", "v1"]) == 0
    assert len(model_server.requests) == asked


def edit_the_case():
    path = Path("cases/lost_ack_once.json")
    text = path.read_text(encoding="utf-8")
    edited = text.replace('"lost_create_acks": 1', '"lost_create_acks": 0')
    assert edited != text
    path.write_text(edited, encoding="utf-8")


def test_batch_keeps_the_scenario_it_was_planned_with(model_server, one_case):
    model_server.replies = [(500, {}), *RECONCILES]
    assert main(["batch", "first", "v1"]) == 1
    edit_the_case()
    assert main(["batch", "first", "v1"]) == 0
    with connect() as db:
        [trace] = results(db, "first", "scripted-v1")["lost_ack_once"]
    assert trace.scenario.lost_create_acks == 1


@pytest.mark.parametrize(
    "more", [["v1", "--repeat", "2"], ["v1", "naive"]], ids=["repeat", "version"]
)
def test_edited_scenario_is_not_added_to_a_batch(model_server, one_case, capsys, more):
    model_server.replies = [(500, {})]
    assert main(["batch", "first", "v1"]) == 1
    asked = len(model_server.requests)
    edit_the_case()
    with pytest.raises(SystemExit) as error:
        main(["batch", "first", *more])
    assert error.value.code == 2
    assert "batch first has other contents for lost_ack_once" in capsys.readouterr().err

    # Nothing was written: no new run, and the failed one was not reset.
    assert len(model_server.requests) == asked
    with connect() as db:
        rows = db.execute("SELECT version, attempt, status FROM runs").fetchall()
    assert rows == [{"version": "scripted-v1", "attempt": 1, "status": "error"}]
    assert main(["batch", "second", "naive"]) == 0


@pytest.mark.parametrize(
    ("replies", "more"),
    [([(500, {})], []), ([(500, {})], ["--repeat", "2"]), ([*RECONCILES], [])],
    ids=["pending", "repeat", "done"],
)
def test_batch_with_a_scenario_refused_since_then_is_a_readable_error(
    model_server, one_case, capsys, replies, more
):
    """Version 1.1.0 accepted a meeting moved to the time it already had."""
    model_server.replies = replies
    main(["batch", "first", "v1"])
    with connect() as db:
        for column in ("scenario", "trace"):
            db.execute(
                f"UPDATE runs SET {column} = replace({column}::text, "
                """'"new_start":"2026-01-05T11:00:00"', """
                """'"new_start":"2026-01-05T09:00:00"')::json"""
            )
    with pytest.raises(SystemExit) as error:
        main(["batch", "first", "v1", *more])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "batch first has lost_ack_once as this version refuses it" in message
    assert "the new time is the old time" in message


@pytest.mark.parametrize("more", [[], ["--repeat", "2"]], ids=["same", "repeat"])
def test_other_model_with_the_same_version_name_is_refused(
    model_server, one_case, monkeypatch, capsys, more
):
    monkeypatch.setenv("TRACEVERDICT_MODEL", "org/qwen")
    model_server.replies = [(500, {}), *RECONCILES]
    assert main(["batch", "first", "v1"]) == 1
    monkeypatch.setenv("TRACEVERDICT_MODEL", "org:qwen")
    with pytest.raises(SystemExit) as error:
        main(["batch", "first", "v1", *more])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "batch first already has org-qwen-v1 from model org/qwen" in message

    # Nothing was written: no new run, and the failed one was not reset.
    assert len(model_server.requests) == 1
    with connect() as db:
        rows = db.execute("SELECT model, attempt, status FROM runs").fetchall()
    assert rows == [{"model": "org/qwen", "attempt": 1, "status": "error"}]
    assert main(["batch", "second", "v1"]) == 0


def test_null_character_from_the_model_is_saved(model_server, one_case):
    create = '{"owner": "Ana", "title": "\\u0000", "start": "2026-01-05T11:00:00"}'
    model_server.replies = [use_raw("create", create), *RECONCILES]
    assert main(["batch", "first", "v1"]) == 0
    with connect() as db:
        [trace] = results(db, "first", "scripted-v1")["lost_ack_once"]
    assert trace.calls[0].title == "\0"


def test_server_error_with_raw_bytes_does_not_stop_the_batch(
    model_server, one_case, capsys
):
    """PostgreSQL text cannot hold a null character, and a terminal obeys an escape."""
    model_server.replies[:] = [(None, b"\x15\x03\x00\x1b[2J\n")]
    assert main(["batch", "first", "v1", "naive"]) == 1
    with connect() as db:
        assert pending(db, "first") == 0
        assert without_verdict(db, "first", "scripted-v1") == 1
    output = capsys.readouterr().out
    assert "lost_ack_once #1: error (" in output
    assert "\x1b" not in output


def test_missing_database_is_a_readable_error(monkeypatch, capsys):
    monkeypatch.setenv("TRACEVERDICT_DATABASE_URL", "postgresql://u:hush@127.0.0.1:1/d")
    with pytest.raises(SystemExit) as error:
        main(["batch", "first", "naive"])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "manifest database failed" in message
    assert "hush" not in message


def test_user_without_permission_is_a_readable_error(monkeypatch, capsys):
    url = os.environ["TRACEVERDICT_DATABASE_URL"]
    # A role that every PostgreSQL has: it reads all schemas and creates nothing.
    options = f"{conninfo_to_dict(url)['options']} -c role=pg_read_all_data"
    monkeypatch.setenv("TRACEVERDICT_DATABASE_URL", make_conninfo(url, options=options))
    with pytest.raises(SystemExit) as error:
        main(["batch", "first", "naive"])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "manifest database failed: permission denied for schema" in message


def test_malformed_database_url_is_not_repeated(monkeypatch, capsys):
    monkeypatch.setenv("TRACEVERDICT_DATABASE_URL", "postgresql://u:p%zzhush@h/d")
    with pytest.raises(SystemExit) as error:
        main(["batch", "first", "naive"])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "TRACEVERDICT_DATABASE_URL is not a valid connection string" in message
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
    assert len(runs) == 80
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
            assert pending(db, "first") == 38
            # The run in progress is locked, so a second process cannot take it.
            free = "SELECT 1 FROM runs WHERE status = 'pending' FOR UPDATE SKIP LOCKED"
            assert len(db.execute(free).fetchall()) == 37
            process.kill()
            process.wait()
            deadline = monotonic() + 10
            while len(db.execute(free).fetchall()) < 38 and monotonic() < deadline:
                sleep(0.05)
    finally:
        process.kill()
        process.communicate()

    runs = []
    monkeypatch.setattr(
        manifest, "record", lambda *args: runs.append(args) or record(*args)
    )
    assert main(["batch", "first", "naive"]) == 0
    assert len(runs) == 38
    assert "naive: 9 of 40 judged runs passed" in capsys.readouterr().out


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
        assert pending(db, "first") == 40
