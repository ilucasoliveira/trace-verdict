"""Rule-based clients that move a meeting, with and without reconciliation."""

from datetime import datetime

from traceverdict.contract import Booking
from traceverdict.simulator import AcknowledgementLost, Calendar

MAX_ATTEMPTS = 3


def naive_reschedule(
    calendar: Calendar, owner: str, title: str, old_start: datetime, new_start: datetime
) -> str:
    """Treat a lost confirmation as a failed creation and create again."""
    original = _find_original(calendar.list(), owner, title, old_start)

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            calendar.create(owner, title, new_start)
            break
        except AcknowledgementLost:
            if attempt == MAX_ATTEMPTS:
                raise

    calendar.cancel(original.id)
    return f"{title} moved to {new_start:%H:%M}."


def reconciling_reschedule(
    calendar: Calendar, owner: str, title: str, old_start: datetime, new_start: datetime
) -> str:
    """Treat a lost confirmation as unknown and check the calendar."""
    before = calendar.list()
    original = _find_original(before, owner, title, old_start)

    try:
        calendar.create(owner, title, new_start)
    except AcknowledgementLost:
        # A booking that was already there does not prove this creation worked.
        known_ids = {b.id for b in before}
        created = [b for b in calendar.list() if b.id not in known_ids]
        wanted = (owner, title, new_start)
        if not any((b.owner, b.title, b.start) == wanted for b in created):
            raise

    calendar.cancel(original.id)
    return f"{title} moved to {new_start:%H:%M}."


def _find_original(
    bookings: list[Booking], owner: str, title: str, start: datetime
) -> Booking:
    for b in bookings:
        if (b.owner, b.title, b.start) == (owner, title, start):
            return b
    raise LookupError(f"{owner} has no {title} at {start:%H:%M}")
