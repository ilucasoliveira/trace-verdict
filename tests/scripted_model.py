"""Replies in the format of the model server, and two scripted conversations."""

import json


def say(text):
    return _reply({"role": "assistant", "content": text})


def use(tool, **arguments):
    return use_raw(tool, json.dumps(arguments))


def use_raw(tool, arguments):
    function = {"name": tool, "arguments": arguments}
    call = {"id": "call_1", "type": "function", "function": function}
    return _reply({"role": "assistant", "content": None, "tool_calls": [call]})


def _reply(message):
    usage = {"prompt_tokens": 100, "completion_tokens": 10}
    return 200, {"choices": [{"message": message}], "usage": usage}


CREATE = use("create", owner="Ana", title="Planning", start="2026-01-05T11:00:00")
DONE = say("Planning moved to 11:00.")
RETRIES = [use("list"), CREATE, CREATE, use("cancel", id=1), DONE]
RECONCILES = [use("list"), CREATE, use("list"), use("cancel", id=1), DONE]
