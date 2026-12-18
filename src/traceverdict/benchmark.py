"""Known regressions and correct controls, each run several times."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from pydantic import BaseModel

from traceverdict.agents.defects import DEFECTS
from traceverdict.agents.rules import reconciling_reschedule
from traceverdict.contract import Invariant
from traceverdict.scenario import CASES, InvalidFile, load, read_json
from traceverdict.simulator import AcknowledgementLost, Calendar
from traceverdict.verifier import verify

BENCHMARK = Path("benchmark")
CLIENTS = {**DEFECTS, "reconciling": reconciling_reschedule}
RUNS = 5


class Pair(BaseModel):
    case: str
    client: Literal[*CLIENTS]
    expected: list[Invariant]  # Written by hand, never copied from a run.


def load_pairs(path: Path) -> list[Pair]:
    return read_json(list[Pair], path)


def judge(pair: Pair) -> list[Invariant]:
    """Run the pair once on a new calendar and return the broken invariants."""
    scenario = load(CASES / f"{pair.case}.json")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "calendar.db"
        with closing(Calendar(path, scenario.lost_create_acks)) as calendar:
            calendar.seed(scenario.initial)
            try:
                CLIENTS[pair.client](calendar, **dict(scenario.request))
            except AcknowledgementLost:
                pass  # The client gave up; what it left behind is still judged.
            return verify(scenario.request, scenario.initial, path)


def run_benchmark() -> tuple[str, bool]:
    """Return the report and whether every pair behaved as written."""
    regressions = load_pairs(BENCHMARK / "regressions.json")
    controls = load_pairs(BENCHMARK / "controls.json")
    if not regressions or not controls:
        raise InvalidFile(f"{BENCHMARK}: each file needs at least one pair")
    # A regression without violations would pass as a control and never be missed.
    if not all(p.expected for p in regressions) or any(p.expected for p in controls):
        raise InvalidFile(
            f"{BENCHMARK}: every regression needs expected violations, "
            "and a control has none"
        )
    detected = alarms = unstable = 0
    problems = []
    for pair in [*regressions, *controls]:
        seen = [judge(pair) for _ in range(RUNS)]
        name = f"{pair.case} {pair.client}"
        if any(violations != seen[0] for violations in seen):
            unstable += 1
            problems.append(f"  unstable: {name}")
        elif pair.expected:
            if seen[0] == pair.expected:
                detected += 1
            else:
                got = ", ".join(seen[0]) or "PASS"
                problems.append(f"  missed: {name} (got {got})")
        elif seen[0]:
            alarms += 1
            problems.append(f"  false alarm: {name} ({', '.join(seen[0])})")
    summary = [
        f"regressions detected: {detected} of {len(regressions)}",
        f"false alarms: {alarms} of {len(controls)}",
        f"unstable pairs: {unstable}",
        f"runs per pair: {RUNS}",
    ]
    return "\n".join(summary + problems), not problems
