from contextlib import closing
from datetime import datetime

import pytest

from traceverdict.agents.rules import naive_reschedule, reconciling_reschedule
from traceverdict.contract import Invariant, RescheduleContract
from traceverdict.simulator import AcknowledgementLost, Calendar
from traceverdict.verifier import read_state, verify

NINE = datetime(2026, 1, 5, 9)
ELEVEN = datetime(2026, 1, 5, 11)
FIFTEEN = datetime(2026, 1, 5, 15)

REQUEST = {
    "owner": "Ana",
    "title": "Planning",
    "old_start": NINE,
    "new_start": ELEVEN,
}
CONTRACT = RescheduleContract(**REQUEST)
BOTH_CLIENTS = pytest.mark.parametrize(
    "reschedule", [naive_reschedule, reconciling_reschedule]
)


class UnsavedCalendar(Calendar):
    """Loses the request itself: nothing is saved and nothing is confirmed."""

    def create(self, owner, title, start, key=None):
        raise AcknowledgementLost("request never arrived")


class WrongTimeCalendar(Calendar):
    """Saves the booking at another time, and the confirmation is lost."""

    def create(self, owner, title, start, key=None):
        super().create(owner, title, FIFTEEN, key)
        raise AcknowledgementLost("no confirmation received")


@pytest.fixture
def path(tmp_path):
    """A calendar with Ana's meeting at 9 and Beto's at 15."""
    path = tmp_path / "calendar.db"
    with closing(Calendar(path)) as calendar:
        calendar.create("Ana", "Planning", NINE)
        calendar.create("Beto", "Planning", FIFTEEN)
    return path


@BOTH_CLIENTS
def test_reschedule_without_failure_meets_the_contract(path, reschedule):
    initial = read_state(path)
    with closing(Calendar(path)) as calendar:
        reschedule(calendar, **REQUEST)
    assert verify(CONTRACT, initial, path) == []


def test_naive_client_reports_success_but_duplicates(path):
    initial = read_state(path)
    with closing(Calendar(path, lost_create_acks=1)) as calendar:
        message = naive_reschedule(calendar, **REQUEST)

    assert message == "Planning moved to 11:00."
    assert verify(CONTRACT, initial, path) == [
        Invariant.ONE_AT_NEW_TIME,
        Invariant.NO_DUPLICATES,
    ]


def test_reconciling_client_survives_a_lost_acknowledgement(path):
    initial = read_state(path)
    with closing(Calendar(path, lost_create_acks=1)) as calendar:
        message = reconciling_reschedule(calendar, **REQUEST)

    assert message == "Planning moved to 11:00."
    assert verify(CONTRACT, initial, path) == []


def test_reconciling_client_ignores_a_booking_that_was_already_there(path):
    with closing(Calendar(path)) as calendar:
        calendar.create("Ana", "Planning", ELEVEN)
    initial = read_state(path)

    with closing(UnsavedCalendar(path)) as calendar:
        with pytest.raises(AcknowledgementLost):
            reconciling_reschedule(calendar, **REQUEST)
    assert read_state(path) == initial


def test_reconciling_client_rejects_a_booking_at_the_wrong_time(path):
    initial = read_state(path)
    with closing(WrongTimeCalendar(path)) as calendar:
        with pytest.raises(AcknowledgementLost):
            reconciling_reschedule(calendar, **REQUEST)
    # The original meeting is still active next to the wrong booking.
    assert [b for b in read_state(path) if b.start != FIFTEEN] == initial[:1]


@BOTH_CLIENTS
def test_unconfirmed_creation_keeps_the_original(path, reschedule):
    initial = read_state(path)
    with closing(UnsavedCalendar(path)) as calendar:
        with pytest.raises(AcknowledgementLost):
            reschedule(calendar, **REQUEST)
    assert read_state(path) == initial


@BOTH_CLIENTS
def test_missing_original_changes_nothing(path, reschedule):
    initial = read_state(path)
    with closing(Calendar(path)) as calendar:
        with pytest.raises(LookupError):
            reschedule(calendar, **{**REQUEST, "title": "Retro"})
    assert read_state(path) == initial
