import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from traceverdict.cli import main
from traceverdict.contract import Invariant
from traceverdict.replay import load_trace, replay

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


def test_unknown_tool_is_rejected(tmp_path):
    path = tmp_path / "trace.json"
    text = NAIVE.read_text(encoding="utf-8")
    path.write_text(text.replace('"cancel"', '"shell"'), encoding="utf-8")
    with pytest.raises(ValidationError, match="shell"):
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
