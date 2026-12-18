import shutil
from pathlib import Path

import pytest
from scripted_model import RECONCILES, RETRIES

from traceverdict.cli import main

ROOT = Path(__file__).parent.parent


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    shutil.copytree(ROOT / "cases", tmp_path / "cases")
    for path in (ROOT / "traces").glob("*.json"):
        (tmp_path / "traces").mkdir(exist_ok=True)
        shutil.copy(path, tmp_path / "traces")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_safe_candidate_fixes_every_scenario_the_naive_one_breaks(capsys):
    assert main(["compare", "naive", "reconciling"]) == 0
    output = capsys.readouterr().out
    assert "fixed: 16 (" in output
    assert "regressed: 0\n" in output
    assert "both passed: 4 (no_failure, " in output


def test_the_same_pairs_in_reverse_are_regressions(capsys):
    assert main(["compare", "reconciling", "naive"]) == 1
    output = capsys.readouterr().out
    assert "fixed: 0\n" in output
    assert "regressed: 16 (" in output


def test_prompts_are_versions_kept_side_by_side(model_server, capsys):
    for prompt, replies in [("v1", RETRIES), ("v2", RECONCILES)]:
        model_server.replies = [*replies]
        assert main(["live", "lost_ack_once", "--prompt", prompt]) == 0
    first, last = model_server.requests[0], model_server.requests[-1]
    assert first["messages"][0] != last["messages"][0]

    capsys.readouterr()
    assert main(["compare", "scripted-v1", "scripted-v2"]) == 0
    output = capsys.readouterr().out
    assert "fixed: 1 (lost_ack_once)" in output
    assert "scripted-v1 usage: 550 tokens and no passed run" in output
    assert "scripted-v2 usage: 550 tokens per passed run" in output


def test_run_without_a_verdict_is_left_unpaired(model_server, capsys):
    model_server.replies = [*RECONCILES]
    main(["live", "lost_ack_once"])
    model_server.replies = [(500, {})]
    assert main(["live", "lost_ack_twice"]) == 1

    capsys.readouterr()
    assert main(["compare", "reconciling", "scripted-v1"]) == 0
    output = capsys.readouterr().out
    assert "both passed: 1 (lost_ack_once)" in output
    assert "unpaired: 19 (" in output


def test_edited_scenario_cannot_be_paired(workspace, capsys):
    path = workspace / "traces" / "no_failure.naive.json"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"lost_create_acks": 0', '"lost_create_acks": 1'))
    with pytest.raises(SystemExit) as error:
        main(["compare", "naive", "reconciling"])
    assert error.value.code == 2
    assert "no_failure: the versions ran different" in capsys.readouterr().err


def test_unknown_version_is_rejected(capsys):
    with pytest.raises(SystemExit) as error:
        main(["compare", "naive", "missing"])
    assert error.value.code == 2
    assert "no scenario in common" in capsys.readouterr().err
