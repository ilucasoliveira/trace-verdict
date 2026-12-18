"""Record a run as JSON and replay its tool calls without calling the client."""

import re
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from functools import partial
from pathlib import Path
from time import perf_counter
from typing import Annotated, Literal

from pydantic import BaseModel, Field, NonNegativeFloat

from traceverdict.agents.model import Tokens, model_name
from traceverdict.contract import Booking, Invariant
from traceverdict.scenario import CLIENTS, Client, Scenario
from traceverdict.simulator import AcknowledgementLost, Calendar
from traceverdict.telemetry import span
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


# An outside agent connects over MCP, so it can be recorded but not started.
Recorded = Client | Literal["mcp"]
Call = Annotated[ListCall | CreateCall | CancelCall, Field(discriminator="tool")]


class Usage(Tokens):
    seconds: NonNegativeFloat = 0  # Whole task: every model and tool call.


class Trace(BaseModel):
    scenario: Scenario
    client: Recorded
    # Only set when the client is a language model.
    model: str | None = None
    prompt: str | None = None
    usage: Usage | None = None  # Measured once; a replay copies it.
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
        with span("tool list"):
            return super().list()

    def create(
        self, owner: str, title: str, start: datetime, key: str | None = None
    ) -> Booking:
        call = CreateCall(
            owner=owner, title=title, start=start, key=key, acknowledged=False
        )
        self.calls.append(call)
        with span("tool create"):
            booking = super().create(owner, title, start, key)
        call.acknowledged = True
        return booking

    def cancel(self, id: int) -> None:
        self.calls.append(CancelCall(id=id))
        with span("tool cancel"):
            super().cancel(id)


class VersionTaken(Exception):
    """Another model already has runs under this version name."""


def version_name(client: Recorded, model: str | None, prompt: str | None) -> str:
    """Name one version of an agent; it is also the folder of its live traces.

    Two models may get the same name, so whoever saves runs checks for VersionTaken.
    """
    if model is None:
        return client
    return re.sub(r"[^\w.]+", "-", f"{model}-{prompt}")


def load_trace(path: Path) -> Trace:
    return Trace.model_validate_json(path.read_bytes(), extra="forbid")


def record(
    scenario: Scenario,
    client: Client,
    path: Path,
    prompt: str = "v1",
    model: str | None = None,
) -> Trace:
    """Run one client on a new calendar at path and judge the saved state."""
    act = partial(CLIENTS[client], **dict(scenario.request))
    if client != "model":
        return run_and_judge(scenario, client, act, path)

    version = {"model": model or model_name(), "prompt": prompt}
    usage = Usage(prompt_tokens=0, completion_tokens=0)
    started = perf_counter()
    trace = run_and_judge(
        scenario, client, partial(act, **version, tokens=usage), path, **version
    )
    usage.seconds = round(perf_counter() - started, 3)
    trace.usage = usage
    return trace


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

    return run_and_judge(
        trace.scenario,
        trace.client,
        repeat_calls,
        path,
        model=trace.model,
        prompt=trace.prompt,
        usage=trace.usage,
    )


def run_and_judge(
    scenario: Scenario,
    client: Recorded,
    act: Callable[[Calendar], str | None],
    path: Path,
    model: str | None = None,
    prompt: str | None = None,
    usage: Usage | None = None,
) -> Trace:
    """Let act use a new calendar, then build the trace from the saved state."""
    name = version_name(client, model, prompt)
    with (
        span("run", **{"traceverdict.version": name}) as current,
        closing(RecordingCalendar(path, scenario.lost_create_acks)) as calendar,
    ):
        calendar.seed(scenario.initial)
        try:
            answer = act(calendar)
        except AcknowledgementLost:
            answer = None  # The client gave up; what it left behind is still judged.
        violations = verify(scenario.request, scenario.initial, path)
        current.set_attribute("traceverdict.violations", violations)
    return Trace(
        scenario=scenario,
        client=client,
        model=model,
        prompt=prompt,
        usage=usage,
        calls=calendar.calls,
        answer=answer,
        final=read_state(path),
        violations=violations,
    )
