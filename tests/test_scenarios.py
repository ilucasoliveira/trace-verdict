import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from traceverdict.replay import record
from traceverdict.scenario import CONTROLS, load

CASES = sorted((Path(__file__).parent.parent / "cases").glob("*.json"))
assert CASES, "no scenarios found in cases/"


@pytest.mark.parametrize("client", CONTROLS)
@pytest.mark.parametrize("case", CASES, ids=lambda case: case.stem)
def test_scenario_breaks_only_what_it_declares(case, client, tmp_path):
    scenario = load(case)
    trace = record(scenario, client, tmp_path / "calendar.db")
    assert trace.violations == scenario.expected[client]


@pytest.fixture
def data():
    path = CASES[0].with_name("lost_ack_once.json")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("count", [0, 2])
def test_scenario_needs_exactly_one_original(data, tmp_path, count):
    original = data["initial"][0]
    data["initial"] = [{**original, "id": id} for id in range(count)]
    path = tmp_path / "case.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValidationError, match=f"found {count}"):
        load(path)


def test_misspelled_field_is_rejected(data, tmp_path):
    data["initial"][0]["statuss"] = "active"
    path = tmp_path / "case.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValidationError, match="statuss"):
        load(path)
