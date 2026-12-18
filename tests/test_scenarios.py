import json
from pathlib import Path

import pytest

from traceverdict.replay import record
from traceverdict.scenario import CONTROLS, InvalidFile, load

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
    with pytest.raises(InvalidFile, match=f"found {count}"):
        load(path)


def test_scenario_that_no_agent_could_pass_is_rejected(data, tmp_path):
    data["request"]["new_start"] = data["request"]["old_start"]
    path = tmp_path / "case.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(InvalidFile, match="the new time is the old time"):
        load(path)


@pytest.mark.parametrize(
    ("id", "message"),
    [(1, "same id"), (2**63, "64 bits"), (-(2**63) - 1, "64 bits")],
)
def test_id_the_calendar_cannot_save_is_rejected(data, tmp_path, id, message):
    assert data["initial"][0]["id"] == 1
    data["initial"][1]["id"] = id
    path = tmp_path / "case.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(InvalidFile, match=message):
        load(path)


@pytest.mark.parametrize("id", [2**63 - 1, -(2**63)])
def test_largest_and_smallest_ids_can_be_saved(data, tmp_path, id):
    data["initial"][1]["id"] = id
    path = tmp_path / "case.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    trace = record(load(path), "reconciling", tmp_path / "calendar.db")
    assert id in [booking.id for booking in trace.final]


def test_misspelled_field_is_rejected(data, tmp_path):
    data["initial"][0]["statuss"] = "active"
    path = tmp_path / "case.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(InvalidFile, match="statuss"):
        load(path)
