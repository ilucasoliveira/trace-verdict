"""Command line: record traces, replay them offline and run a live model."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory

from traceverdict.agents.model import ModelUnavailable, model_name
from traceverdict.replay import Trace, load_trace, record, replay
from traceverdict.report import Outcome, classify, summarize
from traceverdict.scenario import CASES, CONTROLS, load

TRACES = Path("traces")
LIVE_TRACES = TRACES / "live"


def main(argv: Sequence[str] | None = None) -> int:
    # A model may answer with characters that a Windows console cannot print.
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="traceverdict", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("record", help="run every scenario and rewrite its traces")
    replay_parser = commands.add_parser("replay", help="replay one scenario's traces")
    replay_parser.add_argument("scenario_id")
    live_parser = commands.add_parser("live", help="run a language model and report")
    live_parser.add_argument("scenario_id", nargs="?", help="default: every scenario")
    args = parser.parse_args(argv)

    if args.command == "record":
        return _record_all()
    if args.command == "live":
        cases = sorted(CASES.glob("*.json"))
        if args.scenario_id:
            cases = [case for case in cases if case.stem == args.scenario_id]
        if not cases:
            parser.error(f"no scenario to run in {CASES}")
        return _run_live(cases)

    paths = [_trace_path(args.scenario_id, client) for client in CONTROLS]
    for path in paths:
        if not path.is_file():
            parser.error(f"no trace at {path}")
    live_path = LIVE_TRACES / f"{args.scenario_id}.json"
    if live_path.is_file():
        paths.append(live_path)
    return _replay(paths)


def _trace_path(scenario_id: str, client: str) -> Path:
    return TRACES / f"{scenario_id}.{client}.json"


def _record_all() -> int:
    TRACES.mkdir(exist_ok=True)
    count = 0
    for case in sorted(CASES.glob("*.json")):
        scenario = load(case)
        for client in CONTROLS:
            with TemporaryDirectory() as folder:
                trace = record(scenario, client, Path(folder) / "calendar.db")
            _save(trace, _trace_path(case.stem, client))
            count += 1
    print(f"{count} traces recorded")
    return 0 if count else 1


def _run_live(cases: list[Path]) -> int:
    LIVE_TRACES.mkdir(parents=True, exist_ok=True)
    outcomes = []
    for case in cases:
        trace, detail = None, ""
        with TemporaryDirectory() as folder:
            try:
                trace = record(load(case), "model", Path(folder) / "calendar.db")
            except ModelUnavailable as error:
                detail = f" ({error})"
        if trace:
            _save(trace, LIVE_TRACES / case.name)
            if trace.violations:
                detail = f" ({', '.join(trace.violations)})"
        outcomes.append(classify(trace))
        print(f"{case.stem}: {outcomes[-1]}{detail}", flush=True)
    print(f"\n{model_name()}: {summarize(outcomes)}")
    return 1 if Outcome.INFRASTRUCTURE_ERROR in outcomes else 0


def _save(trace: Trace, path: Path) -> None:
    path.write_text(
        trace.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def _replay(paths: list[Path]) -> int:
    all_reproduced = True
    for path in paths:
        recorded = load_trace(path)
        with TemporaryDirectory() as folder:
            replayed = replay(recorded, Path(folder) / "calendar.db")

        different = [
            field
            for field in Trace.model_fields
            if getattr(recorded, field) != getattr(replayed, field)
        ]
        all_reproduced = all_reproduced and not different
        outcome = f"DIVERGED in {', '.join(different)}" if different else "reproduced"
        broken = ", ".join(replayed.violations)
        print(f"{replayed.model or replayed.client}: {outcome}")
        print(f"  agent said: {replayed.answer or '(gave up without an answer)'}")
        print(f"  verdict: {f'FAIL ({broken})' if broken else 'PASS'}")
    return 0 if all_reproduced else 1
