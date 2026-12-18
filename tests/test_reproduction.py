import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import pytest

from traceverdict import package
from traceverdict.cli import main
from traceverdict.package import read_package, write_package
from traceverdict.replay import ListCall, load_trace

ROOT = Path(__file__).parent.parent
TRACES = ROOT / "traces"
FAILED = TRACES / "lost_ack_twice.naive.json"
PASSED = TRACES / "lost_ack_twice.reconciling.json"


@pytest.fixture
def files(tmp_path):
    """The content of a correct package, to be changed by the test."""
    path = tmp_path / "correct.zip"
    write_package(path, "lost_ack_twice", [load_trace(FAILED)])
    with ZipFile(path) as source:
        return {name: source.read(name).decode() for name in source.namelist()}


def pack(path, files, compression=ZIP_DEFLATED):
    with ZipFile(path, "w", compression) as target:
        for name, text in files.items():
            target.writestr(name, text)
    return str(path)


def rejected(arguments, capsys):
    with pytest.raises(SystemExit) as error:
        main(arguments)
    assert error.value.code == 2
    return capsys.readouterr().err


def test_package_is_reproduced_away_from_the_repository(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    file = tmp_path / "failure.zip"
    assert main(["package", "lost_ack_twice", "naive", str(file)]) == 0
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    shutil.move(file, elsewhere)
    monkeypatch.chdir(elsewhere)
    capsys.readouterr()
    assert main(["replay", "failure.zip"]) == 0
    output = capsys.readouterr().out
    assert "trace.json (naive): reproduced" in output
    assert "reduced.json (naive): reproduced" in output
    assert output.count("FAIL (one_at_new_time, no_duplicates)") == 2
    assert [p.name for p in elsewhere.iterdir()] == ["failure.zip"]  # Not extracted.


@pytest.mark.parametrize("name", ["trace.json", "reduced.json"])
def test_changed_verdict_diverges(name, files, tmp_path, capsys):
    changed = files[name].replace(
        '"violations": [\n    "one_at_new_time",\n    "no_duplicates"\n  ]',
        '"violations": []',
    )
    assert changed != files[name]
    path = pack(tmp_path / "changed.zip", files | {name: changed})
    assert main(["replay", path]) == 1
    output = capsys.readouterr().out
    assert f"{name} (naive): DIVERGED in violations" in output
    assert output.count("DIVERGED") == 1


def test_report_shows_the_state_and_the_needed_calls(files):
    report = files["REPORT.md"]
    assert "- Broken invariants: one_at_new_time, no_duplicates" in report
    assert "- 1  owner-1  title-1  2026-01-05 09:00:00  active" in report
    assert "+ 1  owner-1  title-1  2026-01-05 09:00:00  cancelled" in report
    assert "  2  owner-2  title-1  2026-01-05 15:00:00  active" in report
    assert "5 recorded, 3 needed" in report
    assert "  cancel id=1" in report
    assert "replay correct.zip" in report


def test_report_names_the_installed_version(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "version", lambda name: f"9.9 of {name}")
    path = tmp_path / "failure.zip"
    write_package(path, "lost_ack_twice", [load_trace(FAILED)])
    with ZipFile(path) as source:
        assert b"TraceVerdict 9.9 of traceverdict\n" in source.read("REPORT.md")


def test_package_has_no_personal_data(files):
    original = load_trace(FAILED)
    private = {b.owner for b in original.final} | {b.title for b in original.final}
    private |= {original.answer, original.scenario.description}
    content = "".join(files.values())
    assert len(private) == 5
    assert not [text for text in private if text in content]


def test_first_failed_run_is_packed_and_the_others_are_counted(tmp_path):
    passed, failed = load_trace(PASSED), load_trace(FAILED)
    later = load_trace(TRACES / "lost_ack_once.naive.json")
    assert len(later.calls) != len(failed.calls)
    path = tmp_path / "failure.zip"
    write_package(path, "lost_ack_twice", [passed, failed, later])
    packed = read_package(path)["trace.json"]
    assert packed.violations == failed.violations
    assert len(packed.calls) == len(failed.calls)
    with ZipFile(path) as source:
        assert b"Failed runs: 2 of 3" in source.read("REPORT.md")


def test_cli_packages_a_run_of_a_batch(
    manifest_database, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(ROOT)
    main(["batch", "first", "naive", "--repeat", "2"])
    path = str(tmp_path / "failure.zip")
    assert main(["package", "lost_ack_twice", "naive", path, "--batch", "first"]) == 0
    with ZipFile(path) as source:
        assert b"Failed runs: 2 of 2" in source.read("REPORT.md")
    assert main(["replay", path]) == 0


def test_cli_refuses_to_package(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    taken, new = tmp_path / "taken.zip", tmp_path / "new.zip"
    taken.write_text("keep me")
    for scenario, client, file, message in [
        ("lost_ack_twice", "reconciling", new, "no failed run"),
        ("lost_ack_twice", "missing", new, "no trace of missing"),
        ("lost_ack_twice", "naive", tmp_path / "new.txt", "must end in .zip"),
        ("lost_ack_twice", "naive", taken, "taken.zip"),
    ]:
        assert message in rejected(["package", scenario, client, str(file)], capsys)
    assert taken.read_text() == "keep me"
    assert list(tmp_path.iterdir()) == [taken]


def test_cli_rejects_a_broken_package(files, tmp_path, monkeypatch, capsys):
    path = tmp_path / "broken.zip"
    assert "cannot read package" in rejected(["replay", str(path)], capsys)
    path.write_text("not a zip")
    assert "cannot read package" in rejected(["replay", str(path)], capsys)

    incomplete = {"trace.json": files["trace.json"]}
    assert "reduced.json" in rejected(["replay", pack(path, incomplete)], capsys)
    extra = files | {"trace.json": files["trace.json"].replace("{", '{"x": 1,', 1)}
    assert "Extra inputs" in rejected(["replay", pack(path, extra)], capsys)
    stored = pack(path, files, ZIP_STORED)
    assert "compression method" in rejected(["replay", stored], capsys)

    monkeypatch.setattr(package, "MAX_BYTES", 100)
    assert "larger than 100" in rejected(["replay", pack(path, files)], capsys)


def big_trace(bookings, calls):
    trace = load_trace(FAILED)
    other = trace.scenario.initial[1]
    missing = range(bookings - len(trace.scenario.initial))
    trace.scenario.initial += [
        other.model_copy(update={"id": 100 + i}) for i in missing
    ]
    trace.calls += [ListCall()] * (calls - len(trace.calls))
    return trace


def test_package_at_the_limits_is_read(files, tmp_path):
    trace = big_trace(100, 1_000)
    text = trace.model_dump_json()
    path = pack(tmp_path / "big.zip", files | {"trace.json": text})
    assert read_package(Path(path))["trace.json"] == trace


@pytest.mark.parametrize(
    ("bookings", "calls", "message"),
    [(101, 5, "more than 100 bookings"), (2, 1_001, "more than 1000 calls")],
)
def test_trace_too_long_to_replay_is_refused(
    files, tmp_path, capsys, bookings, calls, message
):
    trace = big_trace(bookings, calls)
    for name in ("trace.json", "reduced.json"):
        path = pack(tmp_path / "big.zip", files | {name: trace.model_dump_json()})
        assert message in rejected(["replay", path], capsys)

    new = tmp_path / "new.zip"
    with pytest.raises(ValueError, match=message):
        write_package(new, "lost_ack_twice", [trace])
    assert not new.exists()


def test_package_with_a_repeated_id_is_refused(files, tmp_path, capsys):
    trace = load_trace(FAILED)
    trace.scenario.initial[1].id = trace.scenario.initial[0].id
    text = trace.model_dump_json()
    path = pack(tmp_path / "repeated.zip", files | {"trace.json": text})
    assert "same id" in rejected(["replay", path], capsys)


def test_text_of_a_package_cannot_control_the_terminal(files, tmp_path, capsys):
    hostile = files["trace.json"].replace('"removed"', r'"\u001b[2Jfake"')
    path = pack(tmp_path / "hostile.zip", files | {"trace.json": hostile})
    main(["replay", path])
    output = capsys.readouterr().out
    assert "fake" in output
    assert "\x1b" not in output


def test_error_about_a_package_cannot_control_the_terminal(files, tmp_path, capsys):
    hostile = files["trace.json"].replace("{", r'{"\u001b[2J\nfake": 1,', 1)
    path = pack(tmp_path / "hostile.zip", files | {"trace.json": hostile})
    error = rejected(["replay", path], capsys)
    assert "fake" in error
    assert "\x1b" not in error
    assert "\nfake" not in error
