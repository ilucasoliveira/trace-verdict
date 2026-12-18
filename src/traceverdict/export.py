"""Copy a trace without personal data, keeping its verdict."""

from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from traceverdict.replay import Trace, replay

NAMES = {"owner", "title", "key"}
FREE_TEXT = {"description", "answer"}


def anonymize(trace: Trace) -> Trace:
    """Replace names and free text; equal names stay equal inside the trace."""
    seen: dict[str, dict[str, str]] = defaultdict(dict)

    def clean(value, field: str | None = None):
        match value:
            case dict():
                return {key: clean(item, key) for key, item in value.items()}
            case list():
                return [clean(item) for item in value]
            case str() if field in NAMES:
                return seen[field].setdefault(value, f"{field}-{len(seen[field]) + 1}")
            case str() if field in FREE_TEXT:
                return "removed"
        return value

    safe = Trace.model_validate(clean(trace.model_dump(mode="json")))
    # The copy is only evidence if its own calls still lead to the same verdict.
    with TemporaryDirectory() as folder:
        replayed = replay(safe, Path(folder) / "calendar.db")
    if replayed != safe or safe.violations != trace.violations:
        raise ValueError("the trace does not reproduce its verdict")
    return safe
