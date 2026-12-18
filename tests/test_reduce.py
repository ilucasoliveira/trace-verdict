from datetime import datetime
from pathlib import Path

import pytest

from traceverdict.cli import main
from traceverdict.contract import Invariant
from traceverdict.reduce import reduce
from traceverdict.replay import CancelCall, CreateCall, load_trace, replay
from traceverdict.report import describe_calls

ROOT = Path(__file__).parent.parent
NAIVE = ROOT / "traces" / "lost_ack_twice.naive.json"
FAILED = [
    path
    for path in sorted((ROOT / "traces").rglob("*.json"))
    if load_trace(path).violations
]
assert FAILED, "no failed traces found in traces/"


def tools(trace):
    return [call.tool for call in trace.calls]


@pytest.mark.parametrize(
    "path", FAILED, ids=lambda path: f"{path.parent.name}-{path.stem}"
)
def test_every_call_left_is_needed_for_the_same_failure(path, tmp_path):
    trace = load_trace(path)
    reduced = reduce(trace)
    assert reduced.violations == trace.violations
    assert replay(reduced, tmp_path / "reduced.db") == reduced
    for index in range(len(reduced.calls)):
        calls = reduced.calls[:index] + reduced.calls[index + 1 :]
        shorter = reduced.model_copy(update={"calls": calls})
        result = replay(shorter, tmp_path / f"{index}.db")
        assert result.violations != trace.violations


def test_duplicate_needs_two_creates_and_the_cancel():
    trace = load_trace(NAIVE)
    assert tools(trace) == ["list", "create", "create", "create", "cancel"]
    assert tools(reduce(trace)) == ["create", "create", "cancel"]
    assert len(trace.calls) == 5  # The recorded run is left as it was.


def test_call_that_becomes_useless_after_another_removal_is_dropped():
    trace = load_trace(NAIVE)
    # Cancelling the first copy leaves two, so all three creates are needed
    # until this cancel is removed.
    trace.calls.insert(4, CancelCall(id=3))
    assert tools(reduce(trace)) == ["create", "create", "cancel"]


def run(hours, cancelled, path):
    """Create one booking per hour, from id 3 on, then cancel some of them."""
    trace = load_trace(NAIVE)
    creates = [
        CreateCall(
            owner="Ana",
            title="Planning",
            start=datetime(2026, 1, 5, hour),
            key=None,
            acknowledged=True,
        )
        for hour in hours
    ]
    calls = [*creates, *(CancelCall(id=id) for id in cancelled)]
    return replay(trace.model_copy(update={"calls": calls}), path)


def at_new_time(trace):
    return sum(b.status == "active" and b.start.hour == 11 for b in trace.final)


@pytest.mark.parametrize(
    ("hours", "cancelled", "copies"),
    [([11, 9, 11], [4], 2), ([10, 11, 10, 11], [1, 4, 6], 0)],
    ids=["too many", "none"],
)
def test_failure_is_not_swapped_for_the_opposite_one(
    hours, cancelled, copies, tmp_path
):
    # Dropping a create shifts the later ids, so the cancels hit other bookings
    # and the same invariants break for the opposite reason.
    trace = run(hours, cancelled, tmp_path / "run.db")
    reduced = reduce(trace)
    assert at_new_time(trace) == at_new_time(reduced) == copies
    assert reduced.violations == trace.violations


def test_undone_work_is_not_described_as_never_done(tmp_path):
    trace = run([11], [3], tmp_path / "run.db")
    reduced = reduce(trace)
    assert reduced.calls == []
    assert describe_calls(reduced) == "  (no calls: same result as doing nothing)"


@pytest.mark.parametrize(
    ("title", "shown"),
    [
        ("x\x1b[2J\nrun 1 of 1: PASS", "x [2J run 1 of 1: PASS"),
        ("Reunião às 11h", "Reunião às 11h"),
    ],
    ids=["hostile", "accented"],
)
def test_title_cannot_forge_a_line_of_the_report(title, shown):
    trace = load_trace(NAIVE)
    trace.calls = [trace.calls[1].model_copy(update={"title": title})]
    expected = f"  create owner=Ana title={shown} start=2026-01-05T11:00:00"
    assert describe_calls(trace) == expected


def test_trace_that_is_not_reproduced_is_rejected():
    trace = load_trace(NAIVE)
    trace.violations = [Invariant.CORRECT_OWNER]
    with pytest.raises(ValueError, match="not reproduced"):
        reduce(trace)


def test_cli_prints_the_smallest_failing_calls(monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    assert main(["reduce", "lost_ack_twice", "naive"]) == 0
    output = capsys.readouterr().out
    assert "FAIL (one_at_new_time, no_duplicates), 5 -> 3 calls" in output
    assert output.count("  create owner=Ana") == 2
    assert "  cancel id=1" in output
    assert "  list" not in output


def test_cli_has_nothing_to_reduce_in_a_run_that_passed(monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    assert main(["reduce", "lost_ack_twice", "reconciling"]) == 0
    assert "PASS, nothing to reduce" in capsys.readouterr().out


def test_cli_reduces_every_attempt_of_a_batch(manifest_database, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    main(["batch", "first", "naive", "--repeat", "2"])
    capsys.readouterr()
    assert main(["reduce", "lost_ack_twice", "naive", "--batch", "first"]) == 0
    output = capsys.readouterr().out
    assert "run 1 of 2: FAIL" in output
    assert "run 2 of 2: FAIL" in output


@pytest.mark.parametrize("names", [("missing", "naive"), ("lost_ack_twice", "missing")])
def test_cli_rejects_an_unknown_run(names, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    with pytest.raises(SystemExit) as error:
        main(["reduce", *names])
    assert error.value.code == 2
    assert f"no trace of {names[1]} for {names[0]}" in capsys.readouterr().err
