"""Shrink a recorded run to the calls that are needed for the same failure."""

from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

from traceverdict.contract import Invariant
from traceverdict.replay import Call, Trace, replay


def reduce(trace: Trace) -> Trace:
    """Drop one call at a time while a replay still fails for the same reason.

    No single call can be left out of the result, but a shorter sequence may exist.
    """
    with TemporaryDirectory() as folder:
        number = count()

        def run(calls: list[Call]) -> Trace:
            path = Path(folder) / f"{next(number)}.db"  # A new calendar every time.
            return replay(trace.model_copy(update={"calls": calls}), path)

        smallest = run(trace.calls)
        if _reason(smallest) != _reason(trace):
            raise ValueError("the recorded verdict is not reproduced")

        # shortcut: time grows with the square of the calls (200 took 106 s), drop
        # blocks of calls first if real runs reach the hundreds.
        index = 0
        while index < len(smallest.calls):
            calls = smallest.calls
            shorter = run(calls[:index] + calls[index + 1 :])
            # "Still fails" is not enough: doing nothing also fails.
            if _reason(shorter) == _reason(trace):
                smallest = shorter
                index = 0  # A call that was needed before may not be needed now.
            else:
                index += 1
    return smallest


def _reason(trace: Trace) -> tuple[list[Invariant], bool]:
    """The broken invariants, and whether the meeting is at the new time at all.

    one_at_new_time breaks both with no booking there and with more than one.
    """
    request = trace.scenario.request
    meeting = request.meeting(trace.scenario.initial, trace.final)
    return trace.violations, any(b.start == request.new_start for b in meeting)
