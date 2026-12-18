from pathlib import Path

from traceverdict.replay import Usage, load_trace
from traceverdict.report import describe_repeats, describe_usage

TRACES = Path(__file__).parent.parent / "traces"


def runs(client, latencies):
    trace = load_trace(TRACES / f"lost_ack_once.{client}.json")
    usages = [
        Usage(prompt_tokens=90, completion_tokens=10, seconds=seconds)
        for seconds in latencies
    ]
    return [trace.model_copy(update={"usage": usage}) for usage in usages]


def test_failed_runs_raise_the_cost_but_not_the_latency():
    passed = runs("reconciling", [1.0, 2.0])
    assert "100 tokens per passed run" in describe_usage(passed)
    mixed = describe_usage(passed + runs("naive", [99.0, 99.0]))
    assert "200 tokens per passed run" in mixed
    assert "p95 latency 2.0 s over 2 passed runs" in mixed


def test_p95_leaves_out_the_slowest_of_twenty():
    assert "p95 latency 19.0 s" in describe_usage(runs("reconciling", range(20, 0, -1)))


def test_no_passed_run_has_no_cost_per_success():
    assert describe_usage(runs("naive", [1.0])) == "usage: 100 tokens and no passed run"


def test_missing_usage_is_not_reported_as_free():
    trace = load_trace(TRACES / "lost_ack_once.reconciling.json")
    report = describe_usage([*runs("reconciling", [1.0]), trace])
    assert report == "usage: not recorded for every run"


def test_mixed_verdicts_mark_a_scenario_flaky():
    passed, failed = runs("reconciling", [1.0])[0], runs("naive", [1.0])[0]
    report = describe_repeats(
        {
            "b_flaky": [passed, failed, passed],
            "a_steady": [passed, passed],
            "c_broken": [failed, None],
            "d_no_verdict": [None, None],
        }
    )
    assert report == (
        "scenarios: always passed 1, never passed 1, flaky 1\n  flaky b_flaky: 2 of 3"
    )
