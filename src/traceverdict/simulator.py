"""Disposable SQLite calendar that can lose a confirmation after the commit."""

import sqlite3
from datetime import datetime
from pathlib import Path

from traceverdict.contract import Booking

SCHEMA = """
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY,
    owner TEXT NOT NULL,
    title TEXT NOT NULL,
    start TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    operation_key TEXT UNIQUE
)
"""
SELECT = "SELECT id, owner, title, start, status FROM bookings"


class AcknowledgementLost(Exception):
    """The caller got no confirmation; the booking may have been saved."""


class KeyReused(Exception):
    """The key already belongs to a booking with other data; nothing was saved."""


class Calendar:
    def __init__(self, path: Path, lost_create_acks: int = 0):
        self._lost_create_acks = lost_create_acks
        self._db = sqlite3.connect(path)
        self._db.row_factory = sqlite3.Row
        self._db.execute(SCHEMA)

    def close(self) -> None:
        self._db.close()

    def seed(self, bookings: list[Booking]) -> None:
        """Save the starting bookings exactly as given, ids and status included."""
        with self._db:
            self._db.executemany(
                "INSERT INTO bookings (id, owner, title, start, status) "
                "VALUES (:id, :owner, :title, :start, :status)",
                [b.model_dump(mode="json") for b in bookings],
            )

    def list(self) -> list[Booking]:
        rows = self._db.execute(f"{SELECT} WHERE status = 'active' ORDER BY id")
        return [Booking(**row) for row in rows]

    def create(
        self, owner: str, title: str, start: datetime, key: str | None = None
    ) -> Booking:
        """Save a booking; a key that was already used returns the saved one.

        The saved booking is returned even if it was cancelled since.
        """
        with self._db:
            cursor = self._db.execute(
                "INSERT INTO bookings (owner, title, start, operation_key) "
                "VALUES (?, ?, ?, ?) ON CONFLICT (operation_key) DO NOTHING",
                (owner, title, start.isoformat(), key),
            )

        if cursor.rowcount == 1:
            query, value = f"{SELECT} WHERE id = ?", cursor.lastrowid
        else:
            query, value = f"{SELECT} WHERE operation_key = ?", key
        booking = Booking(**self._db.execute(query, (value,)).fetchone())
        if (booking.owner, booking.title, booking.start) != (owner, title, start):
            raise KeyReused(f"key {key} was used for another booking")

        # The commit already happened, so the booking survives this error.
        if self._lost_create_acks > 0:
            self._lost_create_acks -= 1
            raise AcknowledgementLost("no confirmation received")
        return booking

    def cancel(self, id: int) -> None:
        with self._db:
            cursor = self._db.execute(
                "UPDATE bookings SET status = 'cancelled' WHERE id = ?", (id,)
            )
        if cursor.rowcount == 0:
            raise LookupError(f"booking {id} does not exist")
