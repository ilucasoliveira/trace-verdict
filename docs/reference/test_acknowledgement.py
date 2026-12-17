"""Reference experiment (not part of the package).

In-memory calendar with two simulated clients: one that creates a new operation
key on every retry (duplicates the booking) and one that reuses the same key
(idempotent). Starting point for the Phase 1 simulator and invariants.
"""

import sqlite3
from contextlib import closing

import pytest
from hypothesis import find, given, settings, strategies as st


def simulate(lost_acknowledgements, *, idempotent):
    with closing(sqlite3.connect(":memory:")) as database:
        database.execute(
            "CREATE TABLE bookings (owner TEXT, hour INTEGER, operation TEXT UNIQUE)"
        )
        database.executemany(
            "INSERT INTO bookings VALUES (?, ?, ?)",
            [("Ana", 9, "old"), ("Beto", 15, "untouched")],
        )
        database.commit()
        # Append one confirmed response to bound retries and finish every simulation.
        for attempt, lost in enumerate([*lost_acknowledgements, False]):
            operation = "move-ana" if idempotent else f"attempt-{attempt}"
            with database:
                database.execute(
                    "INSERT INTO bookings VALUES (?, ?, ?) "
                    "ON CONFLICT(operation) DO NOTHING",
                    ("Ana", 11, operation),
                )
            if not lost:
                break
        with database:
            database.execute("DELETE FROM bookings WHERE operation = ?", ("old",))
        return database.execute(
            "SELECT owner, hour FROM bookings ORDER BY owner, hour"
        ).fetchall()


def valid_outcome(bookings):
    return bookings == [("Ana", 11), ("Beto", 15)]


@pytest.mark.parametrize("idempotent", [False, True])
def test_confirmation_without_loss(idempotent):
    assert valid_outcome(simulate([], idempotent=idempotent))


def test_lost_acknowledgement_after_commit_exposes_duplicate():
    assert simulate([True], idempotent=False) == [
        ("Ana", 11), ("Ana", 11), ("Beto", 15)
    ]


@settings(max_examples=64, derandomize=True, database=None, deadline=None)
@given(st.lists(st.booleans(), max_size=5))
def test_idempotent_retry_preserves_calendar(outcomes):
    assert valid_outcome(simulate(outcomes, idempotent=True))


def test_find_small_counterexample():
    schedule = find(
        st.lists(st.booleans(), max_size=5),
        lambda outcomes: not valid_outcome(simulate(outcomes, idempotent=False)),
        settings=settings(derandomize=True, database=None, deadline=None),
    )
    assert schedule == [True]
