"""Pack one failed run in a zip file that another person can replay."""

import zlib
from importlib.metadata import version
from pathlib import Path
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from traceverdict.contract import Booking
from traceverdict.export import anonymize
from traceverdict.reduce import reduce
from traceverdict.replay import Trace
from traceverdict.report import describe_calls

TRACE, REDUCED = "trace.json", "reduced.json"
MAX_BYTES = 10_000_000  # Of one unpacked trace; recorded ones have a few kilobytes.


def write_package(path: Path, scenario_id: str, runs: list[Trace]) -> None:
    """Pack the first failed run, without personal data; never overwrites a file."""
    if path.suffix.lower() != ".zip":
        raise ValueError(f"{path} must end in .zip")
    failed = [trace for trace in runs if trace.violations]
    if not failed:
        raise ValueError(f"no failed run of {scenario_id} to package")
    trace = anonymize(failed[0])
    reduced = reduce(trace)
    failures = f"{len(failed)} of {len(runs)}"
    files = {
        "REPORT.md": _report(path.name, scenario_id, trace, reduced, failures),
        TRACE: trace.model_dump_json(indent=2) + "\n",
        REDUCED: reduced.model_dump_json(indent=2) + "\n",
    }
    with ZipFile(path, "x", ZIP_DEFLATED) as package:
        for name, text in files.items():
            package.writestr(name, text)


def read_package(path: Path) -> dict[str, Trace]:
    """Read both traces in memory. The file is untrusted, so nothing is extracted."""
    try:
        with ZipFile(path) as package:
            return {name: _read(package, name) for name in (TRACE, REDUCED)}
    except (OSError, EOFError, BadZipFile, KeyError, RuntimeError, zlib.error) as error:
        raise ValueError(f"cannot read package {path}: {error}") from error


def _read(package: ZipFile, name: str) -> Trace:
    # zipfile only limits how much it unpacks at a time for this method.
    if package.getinfo(name).compress_type != ZIP_DEFLATED:
        raise ValueError(f"{name} has an unexpected compression method")
    with package.open(name) as file:
        content = file.read(MAX_BYTES + 1)  # The size in the header may be false.
    if len(content) > MAX_BYTES:
        raise ValueError(f"{name} is larger than {MAX_BYTES} bytes")
    return Trace.model_validate_json(content, extra="forbid")


def _report(
    file: str, scenario_id: str, trace: Trace, reduced: Trace, failures: str
) -> str:
    request = trace.scenario.request
    return f"""# {scenario_id}: {trace.version} failed

- Broken invariants: {", ".join(trace.violations)}
- Request: move {request.title} of {request.owner} from {request.old_start} \
to {request.new_start}
- Lost confirmations injected: {trace.scenario.lost_create_acks}
- Failed runs: {failures}; this is the first failed one
- Packaged with TraceVerdict {version("traceverdict")}

## Calendar before and after

```diff
{_diff(trace.scenario.initial, trace.final)}
```

## Calls needed for the same failure

{len(trace.calls)} recorded, {len(reduced.calls)} needed:

```
{describe_calls(reduced)}
```

## Reproduce

From a TraceVerdict checkout, with no model, network or database server:

```sh
uv run traceverdict replay {file}
```

It exits with 0 when both traces lead to the recorded verdict again. Names were
replaced and free text was removed.
"""


def _diff(before: list[Booking], after: list[Booking]) -> str:
    old, new = ({b.id: _row(b) for b in bookings} for bookings in (before, after))
    lines = []
    for id in sorted(old.keys() | new.keys()):
        if old.get(id) == new.get(id):
            lines.append(f"  {old[id]}")
            continue
        lines += [f"- {old[id]}"] if id in old else []
        lines += [f"+ {new[id]}"] if id in new else []
    return "\n".join(lines)


def _row(booking: Booking) -> str:
    return "  ".join(str(value) for value in booking.model_dump().values())
