"""Independent verdict: reads the saved state directly, never the agent's answer."""

import sqlite3
from contextlib import closing
from pathlib import Path

from traceverdict.contract import Booking, Invariant, RescheduleContract


def read_state(path: Path) -> list[Booking]:
    """Read every committed booking, cancelled ones included."""
    # Read-only mode also fails on a missing file instead of creating an empty one.
    uri = f"{path.resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT id, owner, title, start, status FROM bookings")
        return [Booking(**row) for row in rows]


def verify(
    contract: RescheduleContract, initial: list[Booking], path: Path
) -> list[Invariant]:
    """Judge the saved state; an empty list means the contract holds."""
    return contract.violations(initial, read_state(path))
