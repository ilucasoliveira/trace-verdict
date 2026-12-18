import shutil
from pathlib import Path

import pytest
from scripted_model import DONE, RECONCILES, RETRIES, use

from traceverdict.cli import main
from traceverdict.replay import load_trace

ROOT = Path(__file__).parent.parent


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    shutil.copytree(ROOT / "cases", tmp_path / "cases")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.mark.parametrize(
    ("scenario_id", "replies", "outcome", "rate"),
    [
        ("lost_ack_once", RECONCILES, "passed", "1 of 1"),
        (
            "lost_ack_once",
            RETRIES,
            "failed after tool fault (one_at_new_time, no_duplicates)",
            "0 of 1",
        ),
        # The same calls with no injected fault leave only the model to blame.
        (
            "no_failure",
            RETRIES,
            "model failure (one_at_new_time, no_duplicates)",
            "0 of 1",
        ),
        # The scenario plans a fault, but the model stops before reaching it.
        (
            "lost_ack_once",
            [DONE],
            "model failure (one_at_new_time, none_at_old_time)",
            "0 of 1",
        ),
    ],
)
def test_judged_run_is_classified(
    model_server, capsys, workspace, scenario_id, replies, outcome, rate
):
    model_server.replies = [*replies]
    assert main(["live", scenario_id]) == 0
    output = capsys.readouterr().out
    assert f"{scenario_id}: {outcome}\n" in output
    assert f"scripted-v1: {rate} judged runs passed" in output
    assert (
        workspace / "traces" / "live" / "scripted-v1" / f"{scenario_id}.json"
    ).is_file()


def test_infrastructure_error_stays_out_of_the_rate(model_server, capsys, workspace):
    total = len(list((workspace / "cases").glob("*.json")))
    # The first scenario loses its server halfway; the others end without acting.
    model_server.replies = [use("list"), (500, {}), *[DONE] * (total - 1)]
    assert main(["live"]) == 1
    output = capsys.readouterr().out
    assert "accents_and_quotes: infrastructure error (http://127.0.0.1" in output
    assert f"0 of {total - 1} judged runs passed" in output
    assert f"model failure: {total - 1}\n" in output
    assert "infrastructure error: 1\n" in output
    saved = list((workspace / "traces" / "live" / "scripted-v1").iterdir())
    assert len(saved) == total - 1


def test_server_error_does_not_control_the_terminal(model_server, capsys):
    model_server.replies = [(None, b"\x1b[2Jlost_ack_once: passed\n")]
    assert main(["live", "lost_ack_once"]) == 1
    output = capsys.readouterr().out
    assert "lost_ack_once: infrastructure error (http://127.0.0.1" in output
    assert "\x1b" not in output


@pytest.mark.parametrize("url", ["foo", "http://[::1"])
def test_malformed_model_url_is_an_infrastructure_error(url, monkeypatch, capsys):
    monkeypatch.setenv("TRACEVERDICT_MODEL_URL", url)
    assert main(["live", "lost_ack_once"]) == 1
    output = capsys.readouterr().out
    assert f"lost_ack_once: infrastructure error ({url}: " in output


def test_live_trace_is_replayed_with_the_controls(model_server, capsys):
    main(["record"])
    model_server.replies = [*RETRIES]
    main(["live", "lost_ack_once"])
    capsys.readouterr()
    assert main(["replay", "lost_ack_once"]) == 0
    output = capsys.readouterr().out
    assert "naive: reproduced" in output
    assert "scripted-v1: reproduced" in output


@pytest.mark.parametrize("scenario_id", ["lost_ack_once", "no_failure"])
def test_traces_of_two_models_never_share_a_folder(
    model_server, monkeypatch, capsys, workspace, scenario_id
):
    monkeypatch.setenv("TRACEVERDICT_MODEL", "org/qwen")
    model_server.replies = [*RECONCILES, *RETRIES]
    assert main(["live", "lost_ack_once"]) == 0
    asked = len(model_server.requests)
    [path] = (workspace / "traces" / "live" / "org-qwen-v1").iterdir()
    saved = path.read_bytes()

    monkeypatch.setenv("TRACEVERDICT_MODEL", "org:qwen")
    with pytest.raises(SystemExit) as error:
        main(["live", scenario_id])
    assert error.value.code == 2
    assert "org-qwen-v1 has traces of model org/qwen" in capsys.readouterr().err
    assert len(model_server.requests) == asked
    assert list(path.parent.iterdir()) == [path]
    assert path.read_bytes() == saved


def test_same_model_writes_its_traces_again(model_server, workspace):
    folder = workspace / "traces" / "live" / "scripted-v1"
    model_server.replies = [*RETRIES, *RECONCILES, *RECONCILES]
    assert main(["live", "lost_ack_once"]) == 0
    assert main(["live", "lost_ack_once"]) == 0
    path = folder / "lost_ack_once.json"
    assert load_trace(path).violations == []

    path.write_text("{", encoding="utf-8")  # A run stopped while it was saving.
    assert main(["live", "lost_ack_once"]) == 0
    assert load_trace(path).violations == []


def test_unknown_scenario_is_rejected(capsys):
    with pytest.raises(SystemExit) as error:
        main(["live", "missing"])
    assert error.value.code == 2
    assert "no scenario" in capsys.readouterr().err
