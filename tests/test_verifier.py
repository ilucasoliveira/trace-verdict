"""The state is written with plain SQL, so neither the simulator nor a client helps."""

import sqlite3
from contextlib import closing
from datetime import datetime

import pytest

from traceverdict.contract import Invariant, RescheduleContract
from traceverdict.verifier import read_state, verify

CONTRACT = RescheduleContract(
    owner="Ana",
    title="Planning",
    old_start=datetime(2026, 1, 5, 9),
    new_start=datetime(2026, 1, 5, 11),
)
CANCEL_OLD = "UPDATE bookings SET status = 'cancelled' WHERE id = 1"
CREATE_NEW = (
    "INSERT INTO bookings (owner, title, start, status) "
    "VALUES ('Ana', 'Planning', '2026-01-05T11:00:00', 'active')"
)


@pytest.fixture
def path(tmp_path):
    return tmp_path / "calendar.db"


@pytest.fixture
def db(path):
    """A calendar with Ana's meeting at 9 and Beto's at 15."""
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE bookings (
                id INTEGER PRIMARY KEY, owner TEXT, title TEXT, start TEXT, status TEXT
            );
            INSERT INTO bookings VALUES
                (1, 'Ana', 'Planning', '2026-01-05T09:00:00', 'active'),
                (2, 'Beto', 'Planning', '2026-01-05T15:00:00', 'active');
        """)
        yield db


def test_accepts_a_correct_reschedule(db, path):
    initial = read_state(path)
    with db:
        db.execute(CREATE_NEW)
        db.execute(CANCEL_OLD)
    assert verify(CONTRACT, initial, path) == []
    assert [b.status for b in read_state(path)] == ["cancelled", "active", "active"]


def test_rejects_a_duplicate(db, path):
    initial = read_state(path)
    with db:
        db.execute(CREATE_NEW)
        db.execute(CREATE_NEW)
        db.execute(CANCEL_OLD)
    assert verify(CONTRACT, initial, path) == [
        Invariant.ONE_AT_NEW_TIME,
        Invariant.NO_DUPLICATES,
    ]


def test_rejects_a_reschedule_that_was_never_committed(db, path):
    initial = read_state(path)
    db.execute(CREATE_NEW)
    db.execute(CANCEL_OLD)
    assert verify(CONTRACT, initial, path) == [
        Invariant.ONE_AT_NEW_TIME,
        Invariant.NONE_AT_OLD_TIME,
    ]


def test_missing_database_is_an_error(path):
    with pytest.raises(sqlite3.OperationalError):
        read_state(path)
    assert not path.exists()


def test_cannot_write_to_the_calendar(db, path, monkeypatch):
    connect = sqlite3.connect

    def try_to_write(*args, **kwargs):
        reader = connect(*args, **kwargs)
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            reader.execute(CANCEL_OLD)
        return reader

    monkeypatch.setattr(sqlite3, "connect", try_to_write)
    assert [b.status for b in read_state(path)] == ["active", "active"]
