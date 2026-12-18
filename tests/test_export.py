import json
import shutil
from pathlib import Path

import pytest

from traceverdict.cli import main
from traceverdict.export import anonymize
from traceverdict.replay import load_trace, replay

ROOT = Path(__file__).parent.parent
PATHS = [
    *sorted((ROOT / "traces").glob("*.json")),
    *sorted((ROOT / "traces" / "live").glob("*/*.json")),
]


def texts(value, field=None):
    """Every text in a JSON value, next to the field that holds it."""
    if isinstance(value, dict):
        return [t for key, item in value.items() for t in texts(item, key)]
    if isinstance(value, list):
        return [t for item in value for t in texts(item, field)]
    return [(field, value)] if isinstance(value, str) else []


@pytest.mark.parametrize(
    "path", PATHS, ids=lambda path: f"{path.parent.name}-{path.stem}"
)
def test_export_keeps_the_verdict_and_drops_the_names(path, tmp_path):
    trace = load_trace(path)
    safe = anonymize(trace)
    assert safe.violations == trace.violations
    assert replay(safe, tmp_path / "calendar.db") == safe

    # Listing what may stay makes a new text field fail here until somebody decides.
    for field, text in texts(safe.model_dump(mode="json")):
        if field in ("owner", "title", "key"):
            assert text.startswith(f"{field}-")
        elif field in ("description", "answer"):
            assert text == "removed"
        else:
            assert field in {
                "old_start",
                "new_start",
                "start",
                "status",
                "client",
                "model",
                "prompt",
                "tool",
                "naive",
                "reconciling",
                "violations",
            }


def test_different_people_stay_different():
    trace = load_trace(ROOT / "traces" / "lost_ack_once.naive.json")
    safe = anonymize(trace)
    assert (
        len({b.owner for b in trace.final}) == len({b.owner for b in safe.final}) == 2
    )


def test_giving_up_is_still_visible():
    trace = load_trace(ROOT / "traces" / "lost_ack_until_giving_up.naive.json")
    assert trace.answer is None
    assert anonymize(trace).answer is None


def test_trace_with_a_false_verdict_is_not_exported():
    trace = load_trace(ROOT / "traces" / "lost_ack_once.naive.json")
    trace.violations = []
    with pytest.raises(ValueError, match="does not reproduce"):
        anonymize(trace)


def test_cli_exports_a_version_once(tmp_path, monkeypatch, capsys):
    shutil.copytree(ROOT / "traces", tmp_path / "traces")
    monkeypatch.chdir(tmp_path)
    assert main(["export", "naive", "shared"]) == 0
    files = list((tmp_path / "shared").iterdir())
    assert len(files) == 20
    assert "Ana" not in "".join(json.dumps(f.read_text("utf-8")) for f in files)

    # A second export must not write over the first, nor over recorded traces.
    for arguments in (["naive", "shared"], ["missing", "other"]):
        with pytest.raises(SystemExit) as error:
            main(["export", *arguments])
        assert error.value.code == 2
