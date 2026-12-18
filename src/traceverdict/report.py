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


def describe_repeats(runs: dict[str, list[Trace | None]]) -> str:
    """Sort scenarios by how often they passed; mixed verdicts mean flaky.

    Attempts without a verdict are left out here: summarize already counts them.
    """
    groups: dict[str, list[str]] = {
        "always passed": [],
        "never passed": [],
        "flaky": [],
    }
    for id, traces in sorted(runs.items()):
        passed = [not trace.violations for trace in traces if trace]
        if not passed:
            continue
        if all(passed):
            group = "always passed"
        elif any(passed):
            group = "flaky"
        else:
            group = "never passed"
        groups[group].append(f"{id}: {sum(passed)} of {len(passed)}")
    lines = ["scenarios: " + ", ".join(f"{g} {len(ids)}" for g, ids in groups.items())]
    lines += [f"  flaky {line}" for line in groups["flaky"]]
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


def printable(text: str) -> str:
    """Blank out line breaks and escape codes, so a trace cannot forge output."""
    return "".join(c if c.isprintable() else " " for c in text)


def describe_calls(trace: Trace) -> str:
    """One line per call, as left by reduce."""
    if not trace.calls:
        return "  (no calls: same result as doing nothing)"
    lines = []
    for call in trace.calls:
        fields = call.model_dump(
            mode="json", exclude={"tool", "acknowledged"}, exclude_none=True
        )
        line = " ".join([f"  {call.tool}", *(f"{k}={v}" for k, v in fields.items())])
        lines.append(printable(line))
    return "\n".join(lines)
