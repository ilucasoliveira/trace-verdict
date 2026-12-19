import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from traceverdict.cli import main
from traceverdict.contract import Invariant
from traceverdict.export import anonymize
from traceverdict.replay import load_trace, replay, run_and_judge
from traceverdict.scenario import InvalidFile, load
from traceverdict.simulator import AcknowledgementLost, KeyReused

ROOT = Path(__file__).parent.parent
TRACES = sorted((ROOT / "traces").glob("*.json"))
assert TRACES, "no traces found in traces/"
LIVE_TRACES = sorted((ROOT / "traces" / "live").glob("*/*.json"))
NAIVE = ROOT / "traces" / "lost_ack_once.naive.json"
DUPLICATED = [Invariant.ONE_AT_NEW_TIME, Invariant.NO_DUPLICATES]


@pytest.mark.parametrize("path", [*TRACES, *LIVE_TRACES], ids=lambda path: path.stem)
def test_trace_is_reproduced(path, tmp_path):
    trace = load_trace(path)
    assert replay(trace, tmp_path / "calendar.db") == trace


def test_saved_traces_match_the_current_code(tmp_path, monkeypatch):
    shutil.copytree(ROOT / "cases", tmp_path / "cases")
    monkeypatch.chdir(tmp_path)
    assert main(["record"]) == 0
    recorded = {
        path.name: path.read_text(encoding="utf-8")
        for path in (tmp_path / "traces").iterdir()
    }
    assert recorded == {path.name: path.read_text(encoding="utf-8") for path in TRACES}


def test_verdict_comes_from_the_calls_not_from_the_client(tmp_path):
    trace = load_trace(NAIVE)
    assert replay(trace, tmp_path / "original.db").violations == DUPLICATED

    tools = [call.tool for call in trace.calls]
    assert tools == ["list", "create", "create", "cancel"]
    del trace.calls[2]
    assert replay(trace, tmp_path / "edited.db").violations == []


def test_keys_are_recorded_replayed_and_anonymized(tmp_path):
    scenario = load(ROOT / "cases" / "lost_ack_once.json")
    request = scenario.request
    new = (request.owner, request.title, request.new_start)

    def act(calendar):
        with pytest.raises(AcknowledgementLost):
            calendar.create(*new, key="move-ana")
        calendar.create(*new, key="move-ana")
        with pytest.raises(KeyReused):
            calendar.create("Beto", *new[1:], key="move-ana")
        calendar.cancel(1)

    trace = run_and_judge(scenario, "reconciling", act, tmp_path / "run.db")
    assert trace.violations == []  # Without the key, the retry is a duplicate.
    assert [call.key for call in trace.calls[:3]] == ["move-ana"] * 3
    assert replay(trace, tmp_path / "replay.db") == trace
    # anonymize also replays its copy, so the key has to work there too.
    assert [call.key for call in anonymize(trace).calls[:3]] == ["key-1"] * 3


def test_unknown_tool_is_rejected(tmp_path):
    path = tmp_path / "trace.json"
    text = NAIVE.read_text(encoding="utf-8")
    path.write_text(text.replace('"cancel"', '"shell"'), encoding="utf-8")
    with pytest.raises(InvalidFile, match="shell"):
        load_trace(path)


def test_cli_accepts_a_reproduced_defect(monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    assert main(["replay", "lost_ack_once"]) == 0
    output = capsys.readouterr().out
    assert "naive: reproduced" in output
    assert "FAIL (one_at_new_time, no_duplicates)" in output
    assert "reconciling: reproduced" in output


def test_cli_reports_a_false_recorded_verdict(tmp_path, monkeypatch, capsys):
    shutil.copytree(ROOT / "traces", tmp_path / "traces")
    trace = load_trace(NAIVE)
    trace.violations = []
    (tmp_path / "traces" / NAIVE.name).write_text(
        trace.model_dump_json(), encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    assert main(["replay", "lost_ack_once"]) == 1
    output = capsys.readouterr().out
    assert "naive: DIVERGED in violations" in output
    assert "reconciling: reproduced" in output


def test_cli_prints_an_answer_the_console_cannot_encode(tmp_path):
    shutil.copytree(ROOT / "traces", tmp_path / "traces")
    trace = load_trace(NAIVE)
    trace.answer = "Done \u2705"
    (tmp_path / "traces" / NAIVE.name).write_text(
        trace.model_dump_json(), encoding="utf-8"
    )
    code = "from traceverdict.cli import main; main(['replay', 'lost_ack_once'])"
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        capture_output=True,
        check=True,
    )
    assert b"agent said: Done ?" in result.stdout


def test_cli_rejects_an_unknown_scenario(monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    with pytest.raises(SystemExit) as error:
        main(["replay", "missing"])
    assert error.value.code == 2
    assert "no trace at" in capsys.readouterr().err


def test_cli_outside_the_project_folder_says_where_to_run(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as error:
        main(["replay", "lost_ack_once"])
    assert error.value.code == 2
    assert "run this from the project folder" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("command", "broken"),
    [
        (["replay", "lost_ack_once"], "traces/lost_ack_once.naive.json"),
        (["reduce", "lost_ack_once", "naive"], "traces/lost_ack_once.naive.json"),
        (["compare", "naive", "reconciling"], "traces/lost_ack_once.naive.json"),
        (["record"], "cases/lost_ack_once.json"),
        (["live", "lost_ack_once"], "cases/lost_ack_once.json"),
        (["mcp", "lost_ack_once"], "cases/lost_ack_once.json"),
        (["benchmark"], "benchmark/controls.json"),
    ],
    ids=lambda value: value[0] if isinstance(value, list) else "",
)
def test_cli_names_the_invalid_file(command, broken, tmp_path, monkeypatch, capsys):
    for folder in ("cases", "traces", "benchmark"):
        shutil.copytree(ROOT / folder, tmp_path / folder)
    monkeypatch.chdir(tmp_path)
    path = tmp_path / broken
    path.write_text(r'{"\u001b[2J\nfake": 1}', encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main(command)
    # Not 1, which means that the result differs from the recording.
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert path.name in message
    assert "\x1b" not in message
    assert "\nfake" not in message


def test_cli_outside_the_repository_is_a_readable_error(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as error:
        main(["benchmark"])
    assert error.value.code == 2
    assert "regressions.json" in capsys.readouterr().err
