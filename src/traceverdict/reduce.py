"""Shrink a recorded run to the calls that are needed for the same verdict."""

from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

from traceverdict.replay import Call, Trace, replay


def reduce(trace: Trace) -> Trace:
    """Drop one call at a time while a replay still breaks the same invariants.

    No single call can be left out of the result, but a shorter sequence may exist.
    """
    with TemporaryDirectory() as folder:
        number = count()

        def run(calls: list[Call]) -> Trace:
            path = Path(folder) / f"{next(number)}.db"  # A new calendar every time.
            return replay(trace.model_copy(update={"calls": calls}), path)

        smallest = run(trace.calls)
        if smallest.violations != trace.violations:
            raise ValueError("the recorded verdict is not reproduced")

        index = 0
        while index < len(smallest.calls):
            calls = smallest.calls
            shorter = run(calls[:index] + calls[index + 1 :])
            # "Still fails" is not enough: doing nothing also fails.
            if shorter.violations == trace.violations:
                smallest = shorter
                index = 0  # A call that was needed before may not be needed now.
            else:
                index += 1
    return smallest
