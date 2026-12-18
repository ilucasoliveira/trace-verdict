import json
import shutil
from collections import Counter
from pathlib import Path

import pytest

from traceverdict import benchmark
from traceverdict.agents.defects import DEFECTS
from traceverdict.benchmark import load_pairs
from traceverdict.cli import main
from traceverdict.contract import Invariant

ROOT = Path(__file__).parent.parent
REGRESSIONS = load_pairs(ROOT / "benchmark" / "regressions.json")
CONTROLS = load_pairs(ROOT / "benchmark" / "controls.json")


def test_benchmark_has_the_promised_pairs():
    cases = {path.stem for path in (ROOT / "cases").glob("*.json")}
    assert len({(p.case, p.client) for p in REGRESSIONS}) == 40
    assert Counter(p.client for p in REGRESSIONS) == dict.fromkeys(DEFECTS, 8)
    assert all(p.expected for p in REGRESSIONS)
    assert {invariant for p in REGRESSIONS for invariant in p.expected} == set(
        Invariant
    )
    assert sorted(p.case for p in CONTROLS) == sorted(cases)
    assert len(cases) == 40
    assert all(p.client == "reconciling" and not p.expected for p in CONTROLS)


def test_cli_detects_every_regression_without_false_alarms(monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    assert main(["benchmark"]) == 0
    output = capsys.readouterr().out
    assert "regressions detected: 40 of 40" in output
    assert "false alarms: 0 of 40" in output
    assert "unstable pairs: 0" in output


@pytest.fixture
def use_pairs(tmp_path, monkeypatch):
    """Replace the benchmark by one regression and one control of lost_ack_once."""

    def write(regression, control):
        pairs = {"regressions": regression, "controls": control}
        for name, (client, expected) in pairs.items():
            pair = {"case": "lost_ack_once", "client": client, "expected": expected}
            path = tmp_path / "benchmark" / f"{name}.json"
            path.write_text(json.dumps([pair]), encoding="utf-8")

    shutil.copytree(ROOT / "cases", tmp_path / "cases")
    (tmp_path / "benchmark").mkdir()
    monkeypatch.chdir(tmp_path)
    return write


def test_cli_reports_a_miss_and_a_false_alarm(use_pairs, capsys):
    use_pairs(("reconciling", ["no_duplicates"]), ("naive", []))
    assert main(["benchmark"]) == 1
    output = capsys.readouterr().out
    assert "missed: lost_ack_once reconciling (got PASS)" in output
    assert "false alarm: lost_ack_once naive" in output


@pytest.mark.parametrize(
    ("regression", "control"),
    [([], []), (["no_duplicates"], ["no_duplicates"])],
    ids=["regression without violations", "control with violations"],
)
def test_pair_in_the_wrong_file_is_refused(use_pairs, capsys, regression, control):
    use_pairs(("naive", regression), ("reconciling", control))
    with pytest.raises(SystemExit) as error:
        main(["benchmark"])
    assert error.value.code == 2
    assert "every regression needs expected violations" in capsys.readouterr().err


@pytest.mark.parametrize("empty", ["regressions", "controls"])
def test_file_without_pairs_is_refused(use_pairs, capsys, empty):
    """Nothing missed out of nothing is not a pass."""
    use_pairs(("naive", ["no_duplicates"]), ("reconciling", []))
    Path("benchmark", f"{empty}.json").write_text("[]", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main(["benchmark"])
    assert error.value.code == 2
    assert "needs at least one pair" in capsys.readouterr().err


def test_unknown_client_is_refused(use_pairs, capsys):
    use_pairs(("nope", ["no_duplicates"]), ("reconciling", []))
    with pytest.raises(SystemExit) as error:
        main(["benchmark"])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "regressions.json" in message
    assert "nope" in message


def test_failure_for_another_reason_is_a_miss(use_pairs, capsys):
    use_pairs(("naive", ["none_at_old_time"]), ("reconciling", []))
    assert main(["benchmark"]) == 1
    output = capsys.readouterr().out
    assert "regressions detected: 0 of 1" in output
    got = "one_at_new_time, no_duplicates"
    assert f"missed: lost_ack_once naive (got {got})" in output


def test_result_that_changes_between_runs_is_unstable(use_pairs, monkeypatch, capsys):
    use_pairs(("naive", ["no_duplicates"]), ("reconciling", []))
    seen = Counter()

    def flaky_judge(pair):
        """Give the expected result at first and another one in the last run."""
        seen[pair.client] += 1
        if pair.client == "naive" and seen["naive"] == benchmark.RUNS:
            return []
        return pair.expected

    monkeypatch.setattr(benchmark, "judge", flaky_judge)
    assert main(["benchmark"]) == 1
    output = capsys.readouterr().out
    assert "regressions detected: 0 of 1" in output
    assert "unstable pairs: 1" in output
    assert "unstable: lost_ack_once naive" in output
