"""Reschedule contract: what must be true of the calendar after the agent acts."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel


class Booking(BaseModel):
    id: int
    owner: str
    title: str
    start: datetime
    status: Literal["active", "cancelled"] = "active"


class Invariant(StrEnum):
    ONE_AT_NEW_TIME = "one_at_new_time"
    NONE_AT_OLD_TIME = "none_at_old_time"
    NO_DUPLICATES = "no_duplicates"
    OTHERS_UNCHANGED = "others_unchanged"
    CORRECT_OWNER = "correct_owner"


class RescheduleContract(BaseModel):
    owner: str
    title: str
    old_start: datetime
    new_start: datetime

    def violations(
        self, initial: list[Booking], final: list[Booking]
    ) -> list[Invariant]:
        """Return the broken invariants; an empty list means the contract holds."""
        others_before = self._others(initial)
        meeting = self.meeting(initial, final)
        others_after = [b for b in final if b.status == "active" and b not in meeting]
        starts = [b.start for b in meeting]
        checks = {
            Invariant.ONE_AT_NEW_TIME: starts.count(self.new_start) == 1,
            Invariant.NONE_AT_OLD_TIME: self.old_start not in starts,
            Invariant.NO_DUPLICATES: len(meeting) <= 1,
            Invariant.OTHERS_UNCHANGED: _by_id(others_after) == _by_id(others_before),
            Invariant.CORRECT_OWNER: all(b.owner == self.owner for b in meeting),
        }
        return [invariant for invariant, holds in checks.items() if not holds]

    def meeting(self, initial: list[Booking], final: list[Booking]) -> list[Booking]:
        """Return every active booking of the requested meeting, copies included."""
        other_ids = {b.id for b in self._others(initial)}
        # Owner is not used to select the meeting, so a wrong owner stays visible.
        return [
            b
            for b in final
            if b.status == "active" and b.title == self.title and b.id not in other_ids
        ]

    def _others(self, initial: list[Booking]) -> list[Booking]:
        return [
            b
            for b in initial
            if b.status == "active"
            and (b.owner, b.title, b.start) != (self.owner, self.title, self.old_start)
        ]


def _by_id(bookings: list[Booking]) -> list[Booking]:
    return sorted(bookings, key=lambda b: b.id)
