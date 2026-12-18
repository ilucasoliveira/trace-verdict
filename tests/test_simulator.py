import sqlite3
from contextlib import closing
from datetime import datetime

import pytest

from traceverdict.simulator import AcknowledgementLost, Calendar, KeyReused

NINE = datetime(2026, 1, 5, 9)
ELEVEN = datetime(2026, 1, 5, 11)


def saved_rows(path):
    """Read the file through a separate connection, without using Calendar."""
    with closing(sqlite3.connect(path)) as db:
        return db.execute(
            "SELECT owner, start, status FROM bookings ORDER BY id"
        ).fetchall()


def test_create_list_and_cancel(tmp_path):
    path = tmp_path / "calendar.db"
    with closing(Calendar(path)) as calendar:
        old = calendar.create("Ana", "Planning", NINE)
        new = calendar.create("Ana", "Planning", ELEVEN)
        assert calendar.list() == [old, new]

        calendar.cancel(old.id)
        assert calendar.list() == [new]

    assert saved_rows(path) == [
        ("Ana", "2026-01-05T09:00:00", "cancelled"),
        ("Ana", "2026-01-05T11:00:00", "active"),
    ]


def test_lost_acknowledgement_still_saves_the_booking(tmp_path):
    path = tmp_path / "calendar.db"
    with closing(Calendar(path, lost_create_acks=1)) as calendar:
        with pytest.raises(AcknowledgementLost):
            calendar.create("Ana", "Planning", ELEVEN)
        assert saved_rows(path) == [("Ana", "2026-01-05T11:00:00", "active")]


def test_retry_without_key_duplicates_the_booking(tmp_path):
    with closing(Calendar(tmp_path / "calendar.db", lost_create_acks=1)) as calendar:
        with pytest.raises(AcknowledgementLost):
            calendar.create("Ana", "Planning", ELEVEN)
        calendar.create("Ana", "Planning", ELEVEN)
        assert [b.start for b in calendar.list()] == [ELEVEN, ELEVEN]


def test_retry_with_same_key_keeps_one_booking(tmp_path):
    with closing(Calendar(tmp_path / "calendar.db", lost_create_acks=1)) as calendar:
        with pytest.raises(AcknowledgementLost):
            calendar.create("Ana", "Planning", ELEVEN, key="move-ana")
        # Another insert in between: the retry must not return the latest row.
        calendar.create("Beto", "Planning", NINE)
        retried = calendar.create("Ana", "Planning", ELEVEN, key="move-ana")

        assert (retried.owner, retried.start) == ("Ana", ELEVEN)
        assert [b.owner for b in calendar.list()] == ["Ana", "Beto"]


@pytest.mark.parametrize(
    "other",
    [
        ("Beto", "Planning", ELEVEN),
        ("Ana", "Budget", ELEVEN),
        ("Ana", "Planning", NINE),
    ],
    ids=["owner", "title", "start"],
)
def test_key_of_another_booking_is_refused(tmp_path, other):
    with closing(Calendar(tmp_path / "calendar.db")) as calendar:
        saved = calendar.create("Ana", "Planning", ELEVEN, key="move-ana")
        with pytest.raises(KeyReused):
            calendar.create(*other, key="move-ana")
        assert calendar.list() == [saved]


def test_cancel_unknown_booking_fails(tmp_path):
    with closing(Calendar(tmp_path / "calendar.db")) as calendar:
        with pytest.raises(LookupError):
            calendar.cancel(99)
