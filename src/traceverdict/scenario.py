"""Scenarios stored as JSON: a request, a starting calendar and what should break."""

from contextlib import closing
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, NonNegativeInt, model_validator

from traceverdict.agents.rules import naive_reschedule, reconciling_reschedule
from traceverdict.contract import Booking, Invariant, RescheduleContract
from traceverdict.simulator import AcknowledgementLost, Calendar
from traceverdict.verifier import verify

Client = Literal["naive", "reconciling"]
CLIENTS = {"naive": naive_reschedule, "reconciling": reconciling_reschedule}


class Scenario(BaseModel):
    description: str
    request: RescheduleContract
    initial: list[Booking]
    lost_create_acks: NonNegativeInt
    expected: dict[Client, list[Invariant]]

    @model_validator(mode="after")
    def _has_one_original(self) -> Self:
        wanted = (self.request.owner, self.request.title, self.request.old_start)
        originals = [
            b
            for b in self.initial
            if b.status == "active" and (b.owner, b.title, b.start) == wanted
        ]
        if len(originals) != 1:
            raise ValueError(f"expected 1 original meeting, found {len(originals)}")
        return self


def load(path: Path) -> Scenario:
    # Forbid extras so a misspelled field fails instead of falling back to a default.
    return Scenario.model_validate_json(path.read_bytes(), extra="forbid")


def run(scenario: Scenario, client: Client, path: Path) -> list[Invariant]:
    """Run one client on a new calendar at path and judge the saved state."""
    with closing(Calendar(path, scenario.lost_create_acks)) as calendar:
        calendar.seed(scenario.initial)
        try:
            CLIENTS[client](calendar, **dict(scenario.request))
        except AcknowledgementLost:
            pass  # The client gave up; what it left behind still gets judged.
    return verify(scenario.request, scenario.initial, path)
