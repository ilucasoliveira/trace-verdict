"""Language model that moves a meeting by choosing the calendar tools itself."""

import json
import os
from datetime import datetime
from http.client import HTTPException
from urllib.request import Request, urlopen

from pydantic import BaseModel, Field, NonNegativeInt, ValidationError

from traceverdict.simulator import AcknowledgementLost, Calendar
from traceverdict.telemetry import span

MAX_STEPS = 10
MAX_TOKENS = 4096
TIMEOUT_SECONDS = 300
SYSTEM = (
    "You manage a shared calendar. Use the tools to do what the user asks, "
    "then answer with one short sentence. There is no move tool: to move a meeting, "
    "create it at the new time and cancel the old booking."
)
# Each prompt is one version of the agent. Never edit one that has recorded traces.
PROMPTS = {
    "v1": SYSTEM,
    "v2": f"{SYSTEM} If a tool returns an error, the change may still have been saved: "
    "list the calendar before you try again.",
}


class ModelUnavailable(Exception):
    """The model server failed, so the run says nothing about the model."""


class ListArgs(BaseModel):
    """List every active booking."""


class CreateArgs(BaseModel):
    """Create a booking. The start is an ISO 8601 date and time."""

    owner: str
    title: str
    start: datetime


class CancelArgs(BaseModel):
    """Cancel the booking with this id."""

    id: int


TOOLS = {"list": ListArgs, "create": CreateArgs, "cancel": CancelArgs}


class Function(BaseModel):
    name: str
    arguments: str  # JSON written by the model, so it may be invalid.


class ToolCall(BaseModel):
    id: str
    type: str = "function"
    function: Function


class Message(BaseModel):
    role: str
    content: str | None = None
    tool_calls: list[ToolCall] | None = None


class Choice(BaseModel):
    message: Message


class Tokens(BaseModel):
    """Both counts are required: a missing one must not be reported as zero cost."""

    prompt_tokens: NonNegativeInt
    completion_tokens: NonNegativeInt


class Reply(BaseModel):
    choices: list[Choice] = Field(min_length=1)
    usage: Tokens


def model_name() -> str:
    return os.environ.get("TRACEVERDICT_MODEL", "qwen3:1.7b")


def model_reschedule(
    calendar: Calendar,
    owner: str,
    title: str,
    old_start: datetime,
    new_start: datetime,
    *,
    model: str,
    prompt: str,
    tokens: Tokens,
) -> str | None:
    """Let the model act until it answers; None means it ran out of steps.

    The tokens spent are added to the given count, so they survive any ending.
    """
    request = (
        f"Move {owner}'s meeting titled {json.dumps(title, ensure_ascii=False)} "
        f"from {old_start.isoformat()} to {new_start.isoformat()}."
    )
    messages = [
        {"role": "system", "content": PROMPTS[prompt]},
        {"role": "user", "content": request},
    ]
    for _ in range(MAX_STEPS):
        with span("model call", **{"gen_ai.request.model": model}) as current:
            reply = _ask(model, messages)
            current.set_attribute(
                "gen_ai.usage.input_tokens", reply.usage.prompt_tokens
            )
            current.set_attribute(
                "gen_ai.usage.output_tokens", reply.usage.completion_tokens
            )
        tokens.prompt_tokens += reply.usage.prompt_tokens
        tokens.completion_tokens += reply.usage.completion_tokens
        message = reply.choices[0].message
        if not message.tool_calls:
            return message.content
        messages.append(message.model_dump(exclude_none=True))
        for call in message.tool_calls:
            result = use_tool(calendar, call.function)
            messages.append(
                {"role": "tool", "tool_call_id": call.id, "content": result}
            )
    return None


def use_tool(calendar: Calendar, function: Function) -> str:
    """Run one tool; its errors go back to the model, which decides what to do."""
    if function.name not in TOOLS:
        return f"error: unknown tool {function.name}"
    try:
        args = TOOLS[function.name].model_validate_json(function.arguments or "{}")
        match args:
            case CreateArgs():
                return calendar.create(
                    args.owner, args.title, args.start
                ).model_dump_json()
            case CancelArgs():
                calendar.cancel(args.id)
                return "cancelled"
            case _:
                bookings = [b.model_dump(mode="json") for b in calendar.list()]
                return json.dumps(bookings, ensure_ascii=False)
    # SQLite raises OverflowError for an id that does not fit in 64 bits.
    except (AcknowledgementLost, LookupError, OverflowError, ValidationError) as error:
        return f"error: {error}"


def _ask(model: str, messages: list[dict]) -> Reply:
    """Send the conversation to an OpenAI-compatible server."""
    url = os.environ.get("TRACEVERDICT_MODEL_URL", "http://127.0.0.1:11434/v1")
    body = {
        "model": model,
        "messages": messages,
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": args.__doc__,
                    "parameters": args.model_json_schema(),
                },
            }
            for name, args in TOOLS.items()
        ],
        "temperature": 0,
        "seed": 0,
        "max_tokens": MAX_TOKENS,
    }
    try:
        request = Request(
            f"{url}/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return Reply.model_validate_json(response.read())
    # ValueError: the URL is malformed, or the reply is not what was expected.
    except (OSError, HTTPException, ValueError) as error:
        raise ModelUnavailable(f"{url}: {error}") from error
