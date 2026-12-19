"""A small agent that TraceVerdict judges through MCP. Copy it and change it.

Run it from the repository: uv run python examples/mcp_agent.py lost_ack_once
It exits with 0 on PASS, 1 on FAIL and 2 when there is no verdict.
"""

import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen

import anyio
from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parent.parent
SERVER = ["uv", "run", "traceverdict", "mcp"]
MODEL_URL = os.environ.get("TRACEVERDICT_MODEL_URL", "http://127.0.0.1:11434/v1")
MODEL = os.environ.get("TRACEVERDICT_MODEL", "qwen3:1.7b")

# Your agent starts here. Change the prompt, the model or the loop, then run it again.
PROMPT = (
    "You manage a shared calendar. Use the tools to do what the user asks, "
    "then answer with one short sentence. There is no move tool: to move a meeting, "
    "create it at the new time and cancel the old booking."
)


def ask_model(messages, tools):
    body = {"model": MODEL, "messages": messages, "tools": tools, "temperature": 0}
    request = Request(
        f"{MODEL_URL}/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=600) as response:
        return json.load(response)["choices"][0]["message"]


async def run_agent(scenario, ask):
    case = ROOT / "cases" / f"{scenario}.json"
    wanted = json.loads(case.read_text(encoding="utf-8"))["request"]
    task = (
        f'Move {wanted["owner"]}\'s meeting titled "{wanted["title"]}" '
        f"from {wanted['old_start']} to {wanted['new_start']}."
    )
    print("task:", task)
    server = StdioServerParameters(
        command=SERVER[0], args=[*SERVER[1:], scenario], cwd=ROOT
    )
    async with Client(server) as client:
        tools = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_schema,
                },
            }
            for tool in (await client.list_tools()).tools
        ]
        messages = [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": task},
        ]
        # The limit stops a model that never finishes.
        for _ in range(10):
            try:
                message = ask(messages, tools)
            except OSError as error:
                # Not the agent's fault, so this run gets no verdict.
                print(f"model server failed at {MODEL_URL}: {error}")
                return False
            if not message.get("tool_calls"):
                print("agent said:", message.get("content"))
                return True
            messages.append(message)
            for call in message["tool_calls"]:
                name = call["function"]["name"]
                arguments = call["function"]["arguments"]
                try:
                    result = await client.call_tool(name, json.loads(arguments or "{}"))
                    text = result.content[0].text
                except json.JSONDecodeError as error:
                    text = f"error: {error}"
                print(f"  {name} {arguments} -> {text}")
                messages.append(
                    {"role": "tool", "tool_call_id": call["id"], "content": text}
                )
        print("agent gave up: too many steps")
        return True


def main(scenario, ask=ask_model):
    if not (ROOT / "cases" / f"{scenario}.json").is_file():
        print(f"verdict: none, no scenario {scenario} in {ROOT / 'cases'}")
        return 2
    saved = ROOT / "traces" / "live" / "mcp" / f"{scenario}.json"
    # A run without a tool call saves nothing, so an older trace must not count.
    before = saved.stat().st_mtime_ns if saved.exists() else None
    if not anyio.run(run_agent, scenario, ask):
        print("verdict: none, check that the model is running and try again")
        return 2
    if not saved.exists() or saved.stat().st_mtime_ns == before:
        print("verdict: none, no tool call reached the calendar")
        return 2
    broken = json.loads(saved.read_text(encoding="utf-8"))["violations"]
    print(f"verdict: FAIL ({', '.join(broken)})" if broken else "verdict: PASS")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "lost_ack_once"))
