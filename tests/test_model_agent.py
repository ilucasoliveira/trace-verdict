import json
from pathlib import Path

import pytest
from scripted_model import DONE, RECONCILES, RETRIES, use, use_raw

from traceverdict.agents import model
from traceverdict.agents.model import MAX_STEPS, ModelUnavailable
from traceverdict.contract import Invariant
from traceverdict.replay import record, replay
from traceverdict.scenario import load

CASES = Path(__file__).parent.parent / "cases"
LOST_ACK = load(CASES / "lost_ack_once.json")
DUPLICATED = [Invariant.ONE_AT_NEW_TIME, Invariant.NO_DUPLICATES]


@pytest.mark.parametrize(
    ("replies", "violations"), [(RETRIES, DUPLICATED), (RECONCILES, [])]
)
def test_same_answer_gets_the_verdict_of_the_state(
    model_server, tmp_path, replies, violations
):
    model_server.replies = [*replies]
    trace = record(LOST_ACK, "model", tmp_path / "calendar.db")
    assert trace.answer == "Planning moved to 11:00."
    assert trace.violations == violations
    assert trace.model == "scripted"


def test_model_run_is_replayed_without_the_model(model_server, tmp_path):
    model_server.replies = [*RETRIES]
    trace = record(LOST_ACK, "model", tmp_path / "recorded.db")
    asked = len(model_server.requests)
    assert replay(trace, tmp_path / "replayed.db") == trace
    assert len(model_server.requests) == asked


def test_model_sees_the_request_and_the_tool_results(model_server, tmp_path):
    model_server.replies = [*RECONCILES]
    record(LOST_ACK, "model", tmp_path / "calendar.db")
    first, *_, last = model_server.requests
    assert [tool["function"]["name"] for tool in first["tools"]] == [
        "list",
        "create",
        "cancel",
    ]
    assert "2026-01-05T09:00:00" in first["messages"][1]["content"]
    assert (first["temperature"], first["seed"]) == (0, 0)

    results = [m["content"] for m in last["messages"] if m["role"] == "tool"]
    assert [b["id"] for b in json.loads(results[0])] == [1, 2]
    assert results[1] == "error: no confirmation received"
    assert [b["id"] for b in json.loads(results[2])] == [1, 2, 3]
    assert results[3] == "cancelled"


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (use("shell", command="dir"), "unknown tool shell"),
        (use("cancel", id=99), "booking 99 does not exist"),
        (use("cancel", id=2**64), "too large"),
        (use("create", owner="Ana", title="Planning", start="soon"), "start"),
        (use_raw("create", "{not json"), "Invalid JSON"),
    ],
)
def test_bad_call_goes_back_to_the_model(model_server, tmp_path, reply, error):
    model_server.replies = [reply, DONE]
    trace = record(LOST_ACK, "model", tmp_path / "recorded.db")
    result = model_server.requests[-1]["messages"][-1]["content"]
    assert result.startswith("error: ")
    assert error in result
    assert trace.violations == [Invariant.ONE_AT_NEW_TIME, Invariant.NONE_AT_OLD_TIME]
    assert replay(trace, tmp_path / "replayed.db") == trace


def test_model_that_never_answers_is_stopped(model_server, tmp_path):
    model_server.replies = [use("list")] * (MAX_STEPS + 1)
    trace = record(LOST_ACK, "model", tmp_path / "calendar.db")
    assert trace.answer is None
    assert len(trace.calls) == MAX_STEPS


def test_usage_adds_up_every_model_call(model_server, tmp_path):
    model_server.replies = [*RETRIES]
    usage = record(LOST_ACK, "model", tmp_path / "calendar.db").usage
    assert (usage.prompt_tokens, usage.completion_tokens) == (500, 50)
    assert usage.seconds > 0


WITHOUT_USAGE = {"choices": DONE[1]["choices"]}
WITHOUT_CHOICES = {"choices": [], "usage": DONE[1]["usage"]}


@pytest.mark.parametrize(
    "reply",
    [
        (500, {}),
        (200, {}),
        (200, WITHOUT_USAGE),
        (200, WITHOUT_CHOICES),
        (None, b"not HTTP\n"),
    ],
)
def test_server_failure_gives_no_verdict(model_server, tmp_path, reply):
    model_server.replies = [use("list"), reply]
    with pytest.raises(ModelUnavailable):
        record(LOST_ACK, "model", tmp_path / "calendar.db")


@pytest.mark.parametrize(
    "usage",
    [{}, {"total_tokens": 110}, {"prompt_tokens": 100}, {"completion_tokens": 10}],
)
def test_missing_token_count_is_not_recorded_as_zero(model_server, tmp_path, usage):
    status, body = DONE
    model_server.replies = [(status, {**body, "usage": usage})]
    with pytest.raises(ModelUnavailable):
        record(LOST_ACK, "model", tmp_path / "calendar.db")


def test_silent_server_is_not_waited_for_forever(monkeypatch, tmp_path):
    def silent(request, timeout):
        assert timeout == model.TIMEOUT_SECONDS
        raise TimeoutError

    monkeypatch.setattr(model, "urlopen", silent)
    with pytest.raises(ModelUnavailable):
        record(LOST_ACK, "model", tmp_path / "calendar.db")


def test_missing_server_gives_no_verdict(monkeypatch, tmp_path):
    # Port 0 never accepts connections.
    monkeypatch.setenv("TRACEVERDICT_MODEL_URL", "http://127.0.0.1:0/v1")
    with pytest.raises(ModelUnavailable):
        record(LOST_ACK, "model", tmp_path / "calendar.db")
