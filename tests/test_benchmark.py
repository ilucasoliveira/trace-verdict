import json
import shutil
from collections import Counter
from pathlib import Path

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


def test_cli_reports_a_miss_and_a_false_alarm(tmp_path, monkeypatch, capsys):
    shutil.copytree(ROOT / "cases", tmp_path / "cases")
    (tmp_path / "benchmark").mkdir()
    pairs = {
        "regressions": ("reconciling", ["no_duplicates"]),
        "controls": ("naive", []),
    }
    for name, (client, expected) in pairs.items():
        pair = {"case": "lost_ack_once", "client": client, "expected": expected}
        path = tmp_path / "benchmark" / f"{name}.json"
        path.write_text(json.dumps([pair]), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main(["benchmark"]) == 1
    output = capsys.readouterr().out
    assert "missed: lost_ack_once reconciling (got PASS)" in output
    assert "false alarm: lost_ack_once naive" in output
