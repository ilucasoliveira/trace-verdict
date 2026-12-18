import shutil
import subprocess
import sys
from functools import partial
from pathlib import Path

import anyio
import pytest
from mcp import Client, StdioServerParameters

from traceverdict.agents.model import TOOLS
from traceverdict.cli import main
from traceverdict.replay import load_trace

ROOT = Path(__file__).parent.parent
SCENARIO = "lost_ack_once"
COMMAND = "import sys; from traceverdict.cli import main; sys.exit(main())"
NEW = {"owner": "Ana", "title": "Planning", "start": "2026-01-05T11:00:00"}


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    shutil.copytree(ROOT / "cases", tmp_path / "cases")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def connect(workspace, act):
    """Start the real command, let act use it as an agent would, then disconnect."""

    async def session():
        server = StdioServerParameters(
            command=sys.executable,
            args=["-c", COMMAND, "mcp", SCENARIO],
            cwd=workspace,
        )
        async with Client(server, read_timeout_seconds=60) as client:
            await act(client)

    anyio.run(session)
    return workspace / "traces" / "live" / "mcp" / f"{SCENARIO}.json"


async def move(client, checks_first):
    """Move the meeting; the first create is saved but answers with an error."""
    lost = await client.call_tool("create", NEW)
    assert lost.is_error
    assert lost.content[0].text == "error: no confirmation received"
    listed = await client.call_tool("list", {})
    assert not listed.is_error
    if not (checks_first and NEW["start"] in listed.content[0].text):
        assert not (await client.call_tool("create", NEW)).is_error
    await client.call_tool("cancel", {"id": 1})


@pytest.mark.parametrize(
    ("checks_first", "violations", "verdict"),
    [
        (
            False,
            ["one_at_new_time", "no_duplicates"],
            "FAIL (one_at_new_time, no_duplicates)",
        ),
        (True, [], "PASS"),
    ],
)
def test_outside_agent_is_judged_by_the_saved_state(
    workspace, capsys, checks_first, violations, verdict
):
    path = connect(workspace, partial(move, checks_first=checks_first))
    trace = load_trace(path)
    assert trace.violations == violations
    assert trace.version == "mcp"
    assert [call.tool for call in trace.calls] == (
        ["create", "list", "cancel"]
        if checks_first
        else ["create", "list", "create", "cancel"]
    )

    # The saved trace works with the offline commands like any other version.
    assert main(["record"]) == 0
    capsys.readouterr()
    assert main(["replay", SCENARIO]) == 0
    output = capsys.readouterr().out
    assert "mcp: reproduced\n  agent said: (not sent over MCP)\n" in output
    assert output.endswith(f"verdict: {verdict}\n")


def test_agent_sees_the_tools_of_the_model_and_bad_calls_are_errors(workspace):
    async def act(client):
        listed = (await client.list_tools()).tools
        assert {tool.name: tool.input_schema for tool in listed} == {
            name: args.model_json_schema() for name, args in TOOLS.items()
        }
        for name, arguments in [("move", {}), ("create", {}), ("cancel", {"id": 99})]:
            assert (await client.call_tool(name, arguments)).is_error

    trace = load_trace(connect(workspace, act))
    # Only the call that reached the calendar is part of the run.
    assert [call.tool for call in trace.calls] == ["cancel"]


def test_connection_without_a_call_keeps_the_previous_trace(workspace):
    async def only_list_tools(client):
        await client.list_tools()

    path = connect(workspace, partial(move, checks_first=True))
    before = path.read_bytes()
    connect(workspace, only_list_tools)
    assert path.read_bytes() == before


def test_connection_without_a_call_is_not_a_success(workspace):
    server = subprocess.run(
        [sys.executable, "-c", COMMAND, "mcp", SCENARIO],
        cwd=workspace,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert server.returncode == 1
    assert "no tool was called, nothing saved" in server.stderr


def test_unknown_scenario_is_refused(capsys):
    with pytest.raises(SystemExit) as stopped:
        main(["mcp", "../cases/lost_ack_once"])
    assert stopped.value.code == 2
    assert "no scenario" in capsys.readouterr().err
