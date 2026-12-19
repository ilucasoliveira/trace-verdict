"""Command line: record, replay, reduce, package, run a model, compare, benchmark."""

import argparse
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from typing import NoReturn

import psycopg
from psycopg.errors import InsufficientPrivilege

from traceverdict.agents.model import PROMPTS, ModelUnavailable, model_name
from traceverdict.benchmark import run_benchmark
from traceverdict.compare import compare, describe
from traceverdict.export import anonymize
from traceverdict.manifest import (
    ScenarioChanged,
    connect,
    pending,
    plan,
    results,
    run_next,
    versions_of,
    without_verdict,
)
from traceverdict.package import read_package, write_package
from traceverdict.reduce import reduce
from traceverdict.replay import (
    Trace,
    VersionTaken,
    load_trace,
    record,
    replay,
    version_name,
)
from traceverdict.report import (
    Outcome,
    classify,
    describe_calls,
    describe_repeats,
    describe_usage,
    printable,
    summarize,
)
from traceverdict.scenario import CASES, CONTROLS, InvalidFile, Scenario, load
from traceverdict.telemetry import configure

TRACES = Path("traces")
LIVE_TRACES = TRACES / "live"


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # It may quote a file from someone else, which must not control the terminal.
        super().error(printable(message))


def main(argv: Sequence[str] | None = None) -> int:
    # A model may answer with characters that a Windows console cannot print.
    sys.stdout.reconfigure(errors="replace")
    parser = _Parser(prog="traceverdict", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("record", help="run every scenario and rewrite its traces")
    commands.add_parser("benchmark", help="run known regressions and controls")
    replay_parser = commands.add_parser("replay", help="replay one scenario's traces")
    replay_parser.add_argument("scenario_id", help="or a .zip made by package")
    live_parser = commands.add_parser("live", help="run a language model and report")
    live_parser.add_argument("scenario_id", nargs="?", help="default: every scenario")
    live_parser.add_argument("--prompt", choices=PROMPTS, default="v1")
    mcp_parser = commands.add_parser(
        "mcp", help="offer one scenario to an outside agent over MCP and judge it"
    )
    mcp_parser.add_argument("scenario_id")
    compare_parser = commands.add_parser(
        "compare", help="pair two versions by scenario; exit 1 on a regression"
    )
    compare_parser.add_argument("base", help="a rule-based client or a live version")
    compare_parser.add_argument("candidate")
    compare_parser.add_argument("--batch", help="read the runs from this batch")
    batch_parser = commands.add_parser(
        "batch", help="run every scenario for each version and keep it in PostgreSQL"
    )
    batch_parser.add_argument("name", help="an existing name continues that batch")
    batch_parser.add_argument("version", nargs="+", choices=[*CONTROLS, *PROMPTS])
    batch_parser.add_argument(
        "--workers", type=int, choices=range(1, 17), default=1, metavar="1-16"
    )
    batch_parser.add_argument(
        "--repeat",
        type=int,
        choices=range(1, 101),
        default=1,
        metavar="1-100",
        help="runs per scenario and version",
    )
    export_parser = commands.add_parser(
        "export", help="copy the traces of one version without personal data"
    )
    export_parser.add_argument("version")
    export_parser.add_argument("folder", type=Path, help="must not exist yet")
    export_parser.add_argument("--batch", help="read the runs from this batch")
    reduce_parser = commands.add_parser(
        "reduce", help="find the fewest calls that cause the same failure"
    )
    reduce_parser.add_argument("scenario_id")
    reduce_parser.add_argument("version")
    reduce_parser.add_argument("--batch", help="read the runs from this batch")
    package_parser = commands.add_parser(
        "package", help="pack a failed run in a zip file to attach to a pull request"
    )
    package_parser.add_argument("scenario_id")
    package_parser.add_argument("version")
    package_parser.add_argument("file", type=Path, help="a new .zip file")
    package_parser.add_argument("--batch", help="read the runs from this batch")
    args = parser.parse_args(argv)

    if args.command in ("live", "batch"):  # The other commands stay offline.
        configure()
    try:
        return _run(parser, args)
    # Not every psycopg.Error: the others would be a defect in this code.
    except (psycopg.OperationalError, InsufficientPrivilege) as error:
        parser.error(f"manifest database failed: {error}")
    except (InvalidFile, OSError) as error:
        parser.error(str(error))


def _run(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:

    if args.command == "record":
        return _record_all()
    if args.command == "benchmark":
        report, passed = run_benchmark()
        print(report)
        return 0 if passed else 1
    if args.command == "live":
        cases = sorted(CASES.glob("*.json"))
        if args.scenario_id:
            cases = [case for case in cases if case.stem == args.scenario_id]
        if not cases:
            parser.error(f"no scenario to run in {CASES}")
        try:
            return _run_live(cases, args.prompt)
        except VersionTaken as error:
            parser.error(str(error))
    if args.command == "mcp":
        cases = {path.stem: path for path in CASES.glob("*.json")}
        if args.scenario_id not in cases:
            parser.error(f"no scenario {args.scenario_id} in {CASES}")
        return _run_mcp(cases[args.scenario_id])
    if args.command == "compare":
        unjudged = {}
        try:
            if args.batch:
                with connect() as db:
                    # A regression may be in a run that has not happened yet.
                    if left := pending(db, args.batch, [args.base, args.candidate]):
                        raise ValueError(
                            f"batch {args.batch} has {left} pending runs of these "
                            "versions; finish it before comparing"
                        )
                    for name in [args.base, args.candidate]:
                        unjudged[name] = without_verdict(db, args.batch, name)
            base = _version(args.base, args.batch)
            candidate = _version(args.candidate, args.batch)
            comparison = compare(base, candidate)
        except ValueError as error:
            parser.error(str(error))
        print(f"{args.base} -> {args.candidate}\n{describe(comparison)}")
        uneven = [
            f"{id} {len(base[id])} -> {len(candidate[id])}"
            for id in sorted(base.keys() & candidate.keys())
            if len(base[id]) != len(candidate[id])
        ]
        if uneven:  # Always passing means less on the side with fewer attempts.
            names = ", ".join(uneven)
            print(f"  different number of attempts: {len(uneven)} ({names})")
        for name, count in unjudged.items():
            if count:
                print(f"  {name} runs without a verdict: {count}")
        # Only the pairs, so both sides paid for the same work.
        for name, runs in [(args.base, base), (args.candidate, candidate)]:
            paired = [
                trace for id in base.keys() & candidate.keys() for trace in runs[id]
            ]
            if any(trace.usage for trace in paired):
                print(f"  {name} {describe_usage(paired)}")
        return 1 if comparison.regressed else 0
    if args.command == "batch":
        scenarios = {path.stem: load(path) for path in CASES.glob("*.json")}
        if not scenarios:
            parser.error(f"no scenario to run in {CASES}")
        try:
            return _run_batch(
                args.name, args.version, scenarios, args.workers, args.repeat
            )
        except (ScenarioChanged, VersionTaken) as error:
            parser.error(str(error))
    if args.command == "export":
        try:
            runs = _version(args.version, args.batch)
            # One file per scenario; picking one attempt would hide the others.
            if any(len(traces) > 1 for traces in runs.values()):
                raise ValueError(
                    f"{args.version} has repeated runs in batch {args.batch}"
                )
            safe = {id: anonymize(traces[0]) for id, traces in runs.items()}
            if not safe:
                parser.error(f"no trace of {args.version}")
            args.folder.mkdir(parents=True)  # Never writes over other traces.
        except (ValueError, FileExistsError) as error:
            parser.error(str(error))
        for id, trace in safe.items():
            _save(trace, args.folder / f"{id}.json")
        print(f"{len(safe)} traces exported to {args.folder}")
        return 0
    if args.command == "reduce":
        try:
            runs = _runs(args.scenario_id, args.version, args.batch)
            for number, trace in enumerate(runs, start=1):
                print(f"run {number} of {len(runs)}: {_describe_reduced(trace)}")
        except ValueError as error:
            parser.error(str(error))
        return 0

    if args.command == "package":
        try:
            runs = _runs(args.scenario_id, args.version, args.batch)
            write_package(args.file, args.scenario_id, runs)
        except (ValueError, OSError) as error:
            parser.error(str(error))
        print(f"failed run packaged in {args.file}")
        return 0

    if args.scenario_id.lower().endswith(".zip"):
        try:
            traces = read_package(Path(args.scenario_id))
        except ValueError as error:
            parser.error(str(error))
        return _replay([(f"{name} ({t.version})", t) for name, t in traces.items()])
    paths = [_trace_path(args.scenario_id, client) for client in CONTROLS]
    for path in paths:
        if not path.is_file():
            parser.error(
                f"no trace at {path}: run this from the project folder "
                "and check the scenario name"
            )
    live_paths = [
        folder / f"{args.scenario_id}.json" for folder in sorted(LIVE_TRACES.glob("*"))
    ]
    paths += [path for path in live_paths if path.is_file()]
    return _replay([(trace.version, trace) for trace in map(load_trace, paths)])


def _version(name: str, batch: str | None) -> dict[str, list[Trace]]:
    """Load every judged trace of one version, keyed by scenario."""
    if batch:
        with connect() as db:
            runs = results(db, batch, name)
        judged = {
            id: [trace for trace in traces if trace] for id, traces in runs.items()
        }
        return {id: traces for id, traces in judged.items() if traces}
    if name in CONTROLS:
        folder, suffix = TRACES, f".{name}.json"
    else:
        folder, suffix = LIVE_TRACES / name, ".json"
    return {
        path.name.removesuffix(suffix): [load_trace(path)]
        for path in sorted(folder.glob(f"*{suffix}"))
    }


def _runs(scenario_id: str, version: str, batch: str | None) -> list[Trace]:
    runs = _version(version, batch).get(scenario_id)
    if not runs:
        raise ValueError(f"no trace of {version} for {scenario_id}")
    return runs


def _describe_reduced(trace: Trace) -> str:
    if not trace.violations:
        return "PASS, nothing to reduce"
    reduced = reduce(trace)
    return (
        f"FAIL ({', '.join(reduced.violations)}), "
        f"{len(trace.calls)} -> {len(reduced.calls)} calls\n{describe_calls(reduced)}"
    )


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


def _check_owner(folder: Path, model: str) -> None:
    """Refuse a folder of live traces that belongs to another model."""
    for path in folder.glob("*.json"):
        try:
            owner = load_trace(path).model
        except ValueError:
            continue  # An unreadable trace names no model; live may write it again.
        if owner != model:
            raise VersionTaken(
                f"{folder} has traces of model {owner}; "
                f"move them before running {model}"
            )


def _run_live(cases: list[Path], prompt: str) -> int:
    version = version_name("model", model_name(), prompt)
    folder = LIVE_TRACES / version
    _check_owner(folder, model_name())
    folder.mkdir(parents=True, exist_ok=True)
    outcomes, judged = [], []
    for case in cases:
        trace, detail = None, ""
        with TemporaryDirectory() as temporary:
            database = Path(temporary) / "calendar.db"
            try:
                trace = record(load(case), "model", database, prompt)
            except ModelUnavailable as error:
                detail = f" ({printable(str(error))})"
        if trace:
            judged.append(trace)
            _save(trace, folder / case.name)
            if trace.violations:
                detail = f" ({', '.join(trace.violations)})"
        outcomes.append(classify(trace))
        print(f"{case.stem}: {outcomes[-1]}{detail}", flush=True)
    print(f"\n{version}: {summarize(outcomes)}")
    print(describe_usage(judged))
    return 1 if Outcome.INFRASTRUCTURE_ERROR in outcomes else 0


def _run_mcp(case: Path) -> int:
    # Imported here because it doubles the start time of the other commands.
    from traceverdict.mcp_server import serve

    with TemporaryDirectory() as temporary:
        trace = serve(load(case), Path(temporary) / "calendar.db")
    # Only stderr is free: stdout carries the protocol.
    if not trace.calls:
        # Clients also connect just to list the tools, which is not a run.
        print("no tool was called, nothing saved", file=sys.stderr)
        return 1
    folder = LIVE_TRACES / trace.version
    folder.mkdir(parents=True, exist_ok=True)
    _save(trace, folder / case.name)
    broken = ", ".join(trace.violations)
    print(f"verdict: {f'FAIL ({broken})' if broken else 'PASS'}", file=sys.stderr)
    return 0


def _work(name: str, stop: Event) -> None:
    with connect() as db:
        while not stop.is_set() and (line := run_next(db, name)):
            print(f"{line}\n", end="", flush=True)


def _run_batch(
    name: str,
    versions: list[str],
    scenarios: dict[str, Scenario],
    workers: int,
    repeat: int,
) -> int:
    with connect() as db:
        plan(db, name, versions, scenarios, repeat)
        stop = Event()
        with ThreadPoolExecutor(workers) as pool:
            tasks = [pool.submit(_work, name, stop) for _ in range(workers)]
            try:
                # Windows only notices Ctrl+C between waits, so no wait is endless.
                while wait(tasks, timeout=0.5).not_done:
                    pass
            finally:
                stop.set()
        for task in tasks:
            task.result()  # Raises what the worker raised.

        failed = False
        for version in versions_of(db, name):
            runs = results(db, name, version)
            traces = [trace for attempts in runs.values() for trace in attempts]
            print(f"\n{version}: {summarize([classify(t) for t in traces])}")
            if any(len(attempts) > 1 for attempts in runs.values()):
                print(describe_repeats(runs))
            judged = [trace for trace in traces if trace]
            if any(trace.usage for trace in judged):
                print(describe_usage(judged))
            failed = failed or None in traces
        left = pending(db, name)
    if left:
        print(f"\n{left} runs still pending")
    return 1 if failed or left else 0


def _save(trace: Trace, path: Path) -> None:
    path.write_text(
        trace.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def _replay(traces: list[tuple[str, Trace]]) -> int:
    all_reproduced = True
    for name, recorded in traces:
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
        # A package may come from someone else; its text must not control the terminal.
        answer = replayed.answer or (
            "(not sent over MCP)"
            if replayed.client == "mcp"
            else "(gave up without an answer)"
        )
        print(f"{name}: {outcome}")
        print(f"  agent said: {printable(answer)}")
        print(f"  verdict: {f'FAIL ({broken})' if broken else 'PASS'}")
    return 0 if all_reproduced else 1
