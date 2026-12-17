"""Command line: record traces from the scenarios and replay them offline."""

import argparse
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory

from traceverdict.replay import Trace, load_trace, record, replay
from traceverdict.scenario import CLIENTS, load

CASES = Path("cases")
TRACES = Path("traces")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="traceverdict", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("record", help="run every scenario and rewrite its traces")
    replay_parser = commands.add_parser("replay", help="replay one scenario's traces")
    replay_parser.add_argument("scenario_id")
    args = parser.parse_args(argv)

    if args.command == "record":
        return _record_all()

    paths = [_trace_path(args.scenario_id, client) for client in CLIENTS]
    for path in paths:
        if not path.is_file():
            parser.error(f"no trace at {path}")
    return _replay(paths)


def _trace_path(scenario_id: str, client: str) -> Path:
    return TRACES / f"{scenario_id}.{client}.json"


def _record_all() -> int:
    TRACES.mkdir(exist_ok=True)
    count = 0
    for case in sorted(CASES.glob("*.json")):
        scenario = load(case)
        for client in CLIENTS:
            with TemporaryDirectory() as folder:
                trace = record(scenario, client, Path(folder) / "calendar.db")
            _trace_path(case.stem, client).write_text(
                trace.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n"
            )
            count += 1
    print(f"{count} traces recorded")
    return 0 if count else 1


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
        print(f"{replayed.client}: {outcome}")
        print(f"  agent said: {replayed.answer or '(gave up without an answer)'}")
        print(f"  verdict: {f'FAIL ({broken})' if broken else 'PASS'}")
    return 0 if all_reproduced else 1
