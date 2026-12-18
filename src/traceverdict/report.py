"""Sort live runs by what the result says about the model."""

from collections import Counter
from enum import StrEnum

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
