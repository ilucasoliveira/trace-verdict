"""Sort live runs by what the result says about the model, and what they cost."""

from collections import Counter
from enum import StrEnum
from math import ceil

from traceverdict.replay import CreateCall, Trace


class Outcome(StrEnum):
    PASSED = "passed"
    MODEL_FAILURE = "model failure"
    FAILED_AFTER_TOOL_FAULT = "failed after tool fault"
    INFRASTRUCTURE_ERROR = "infrastructure error"


def classify(trace: Trace | None) -> Outcome:
    """No trace means the model server failed before there was anything to judge."""
    if trace is None:
        return Outcome.INFRASTRUCTURE_ERROR
    if not trace.violations:
        return Outcome.PASSED
    # The fault that really happened counts, not the one the scenario planned.
    if any(isinstance(c, CreateCall) and not c.acknowledged for c in trace.calls):
        return Outcome.FAILED_AFTER_TOOL_FAULT
    return Outcome.MODEL_FAILURE


def summarize(outcomes: list[Outcome]) -> str:
    counts = Counter(outcomes)
    judged = len(outcomes) - counts[Outcome.INFRASTRUCTURE_ERROR]
    lines = [f"{counts[Outcome.PASSED]} of {judged} judged runs passed"]
    lines += [f"  {outcome}: {counts[outcome]}" for outcome in Outcome]
    return "\n".join(lines)


def describe_usage(traces: list[Trace]) -> str:
    """Report cost and latency per passed run; failed runs still count as cost."""
    if not traces or any(trace.usage is None for trace in traces):
        return "usage: not recorded for every run"
    total = sum(t.usage.prompt_tokens + t.usage.completion_tokens for t in traces)
    passed = sorted(t.usage.seconds for t in traces if not t.violations)
    if not passed:
        return f"usage: {total} tokens and no passed run"
    # Nearest rank: the result is always a latency that really happened.
    p95 = passed[ceil(0.95 * len(passed)) - 1]
    return (
        f"usage: {total / len(passed):.0f} tokens per passed run, failures included; "
        f"p95 latency {p95:.1f} s over {len(passed)} passed runs"
    )
