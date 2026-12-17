"""Record a run as JSON and replay its tool calls without calling the client."""

import re
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from traceverdict.agents.model import model_name
from traceverdict.contract import Booking, Invariant
from traceverdict.scenario import CLIENTS, Client, Scenario
from traceverdict.simulator import AcknowledgementLost, Calendar
from traceverdict.verifier import read_state, verify


class ListCall(BaseModel):
    tool: Literal["list"] = "list"


class CreateCall(BaseModel):
    tool: Literal["create"] = "create"
    owner: str
    title: str
    start: datetime
    key: str | None
    acknowledged: bool


class CancelCall(BaseModel):
    tool: Literal["cancel"] = "cancel"
    id: int


Call = Annotated[ListCall | CreateCall | CancelCall, Field(discriminator="tool")]


class Trace(BaseModel):
    scenario: Scenario
    client: Client
    # Only set when the client is a language model.
    model: str | None = None
    prompt: str | None = None
    calls: list[Call]
    answer: str | None  # Shown to people; never used to reach the verdict.
    final: list[Booking]
    violations: list[Invariant]

    @property
    def version(self) -> str:
        return version_name(self.client, self.model, self.prompt)


class RecordingCalendar(Calendar):
    """A calendar that writes down every call the client makes."""

    def __init__(self, path: Path, lost_create_acks: int):
        super().__init__(path, lost_create_acks)
        self.calls: list[Call] = []

    def list(self) -> list[Booking]:
        self.calls.append(ListCall())
        return super().list()

    def create(
        self, owner: str, title: str, start: datetime, key: str | None = None
    ) -> Booking:
        call = CreateCall(
            owner=owner, title=title, start=start, key=key, acknowledged=False
        )
        self.calls.append(call)
        booking = super().create(owner, title, start, key)
        call.acknowledged = True
        return booking

    def cancel(self, id: int) -> None:
        self.calls.append(CancelCall(id=id))
        super().cancel(id)


def version_name(client: Client, model: str | None, prompt: str | None) -> str:
    """Name one version of an agent; it is also the folder of its live traces."""
    if model is None:
        return client
    return re.sub(r"[^\w.]+", "-", f"{model}-{prompt}")


def load_trace(path: Path) -> Trace:
    return Trace.model_validate_json(path.read_bytes(), extra="forbid")


def record(scenario: Scenario, client: Client, path: Path, prompt: str = "v1") -> Trace:
    """Run one client on a new calendar at path and judge the saved state."""
    version = {}
    if client == "model":
        version = {"model": model_name(), "prompt": prompt}
    act = partial(CLIENTS[client], **dict(scenario.request), **version)
    return _run(scenario, client, act, path, **version)


def replay(trace: Trace, path: Path) -> Trace:
    """Repeat the recorded calls on a new calendar; equal traces mean reproduced."""

    def repeat_calls(calendar: Calendar) -> str | None:
        for call in trace.calls:
            try:
                match call:
                    case ListCall():
                        calendar.list()
                    case CreateCall():
                        calendar.create(call.owner, call.title, call.start, call.key)
                    case CancelCall():
                        calendar.cancel(call.id)
            except (AcknowledgementLost, LookupError, OverflowError):
                pass  # The recorded calls already show how the client reacted.
        return trace.answer

    return _run(
        trace.scenario,
        trace.client,
        repeat_calls,
        path,
        model=trace.model,
        prompt=trace.prompt,
    )


def _run(
    scenario: Scenario,
    client: Client,
    act: Callable[[Calendar], str | None],
    path: Path,
    model: str | None = None,
    prompt: str | None = None,
) -> Trace:
    with closing(RecordingCalendar(path, scenario.lost_create_acks)) as calendar:
        calendar.seed(scenario.initial)
        try:
            answer = act(calendar)
        except AcknowledgementLost:
            answer = None  # The client gave up; what it left behind is still judged.
    return Trace(
        scenario=scenario,
        client=client,
        model=model,
        prompt=prompt,
        calls=calendar.calls,
        answer=answer,
        final=read_state(path),
        violations=verify(scenario.request, scenario.initial, path),
    )
