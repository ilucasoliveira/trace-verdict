"""Clients with one planted defect each, used to check that the verifier catches it."""

from datetime import datetime
from functools import partial

from traceverdict.agents.rules import naive_reschedule, reconciling_reschedule
from traceverdict.contract import Booking
from traceverdict.simulator import Calendar


class _Faulty:
    """Stands between a correct client and the calendar; subclasses break one tool."""

    def __init__(self, calendar: Calendar, owner: str):
        self.calendar = calendar
        self.owner = owner

    def list(self) -> list[Booking]:
        return self.calendar.list()

    def create(self, owner: str, title: str, start: datetime) -> Booking:
        return self.calendar.create(owner, title, start)

    def cancel(self, id: int) -> None:
        self.calendar.cancel(id)


class _ForgetsCancel(_Faulty):
    def cancel(self, id: int) -> None:
        pass


class _CancelsOtherOwner(_Faulty):
    def cancel(self, id: int) -> None:
        other = next(b for b in self.calendar.list() if b.owner != self.owner)
        self.calendar.cancel(other.id)


class _CreatesForWrongOwner(_Faulty):
    def create(self, owner: str, title: str, start: datetime) -> Booking:
        return self.calendar.create("Someone else", title, start)


class _ClaimsWithoutCreating(_Faulty):
    def create(self, owner: str, title: str, start: datetime) -> Booking:
        return Booking(id=0, owner=owner, title=title, start=start)


def _through(
    fault: type[_Faulty],
    calendar: Calendar,
    owner: str,
    title: str,
    old_start: datetime,
    new_start: datetime,
) -> str:
    faulty = fault(calendar, owner)
    return reconciling_reschedule(faulty, owner, title, old_start, new_start)


DEFECTS = {
    "naive": naive_reschedule,  # Creates again after a lost confirmation.
    "forgets_cancel": partial(_through, _ForgetsCancel),
    "cancels_other_owner": partial(_through, _CancelsOtherOwner),
    "creates_for_wrong_owner": partial(_through, _CreatesForWrongOwner),
    "claims_without_creating": partial(_through, _ClaimsWithoutCreating),
}
