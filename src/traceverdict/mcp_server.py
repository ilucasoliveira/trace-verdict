"""MCP server that lets an outside agent use the calendar, then judges the result."""

import json
from pathlib import Path

import anyio
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import CallToolResult, ListToolsResult, TextContent, Tool

from traceverdict.agents.model import TOOLS, Function, use_tool
from traceverdict.replay import Trace, run_and_judge
from traceverdict.scenario import Scenario
from traceverdict.simulator import Calendar


def serve(scenario: Scenario, path: Path) -> Trace:
    """Offer one scenario until the agent disconnects, then read the saved state."""

    def act(calendar: Calendar) -> None:
        # Same thread as the calendar: SQLite refuses a connection from another one.
        anyio.run(_serve_stdio, build_server(calendar))

    return run_and_judge(scenario, "mcp", act, path)


def build_server(calendar: Calendar) -> Server:
    """Offer the same tools, descriptions and errors that the language model gets."""

    async def list_tools(context, params) -> ListToolsResult:
        return ListToolsResult(
            tools=[
                Tool(
                    name=name,
                    description=args.__doc__,
                    input_schema=args.model_json_schema(),
                )
                for name, args in TOOLS.items()
            ]
        )

    async def call_tool(context, params) -> CallToolResult:
        arguments = json.dumps(params.arguments or {})
        text = use_tool(calendar, Function(name=params.name, arguments=arguments))
        return CallToolResult(
            content=[TextContent(type="text", text=text)],
            is_error=text.startswith("error: "),
        )

    return Server("traceverdict", on_list_tools=list_tools, on_call_tool=call_tool)


async def _serve_stdio(server: Server) -> None:
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())
