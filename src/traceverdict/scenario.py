"""Scenarios stored as JSON: a request, a starting calendar and what should break."""

from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, NonNegativeInt, model_validator

from traceverdict.agents.model import model_reschedule
from traceverdict.agents.rules import naive_reschedule, reconciling_reschedule
from traceverdict.contract import Booking, Invariant, RescheduleContract

CASES = Path("cases")

# Controls are rule-based and predictable, so a scenario can declare their result.
Control = Literal["naive", "reconciling"]
CONTROLS = {"naive": naive_reschedule, "reconciling": reconciling_reschedule}
Client = Control | Literal["model"]
CLIENTS = {**CONTROLS, "model": model_reschedule}


class Scenario(BaseModel):
    description: str
    request: RescheduleContract
    initial: list[Booking]
    lost_create_acks: NonNegativeInt
    expected: dict[Control, list[Invariant]]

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
