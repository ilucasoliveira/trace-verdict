import json
import runpy
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
COMMAND = "import sys; from traceverdict.cli import main; sys.exit(main())"
NEW = {"owner": "Ana", "title": "Planning", "start": "2026-01-05T11:00:00"}


def scripted(*calls):
    """A model that makes these calls, one per turn, then answers."""
    turns = iter(calls)

    def ask(messages, tools):
        call = next(turns, None)
        if call is None:
            return {"content": "done"}
        name, arguments = call
        function = {"name": name, "arguments": json.dumps(arguments)}
        return {"tool_calls": [{"id": "1", "function": function}]}

    return ask


def test_example_agent_prints_the_verdict_of_its_own_run(tmp_path, capsys):
    shutil.copytree(ROOT / "cases", tmp_path / "cases")
    main = runpy.run_path(str(ROOT / "examples" / "mcp_agent.py"))["main"]
    main.__globals__["ROOT"] = tmp_path
    main.__globals__["SERVER"] = [sys.executable, "-c", COMMAND, "mcp"]

    careful = scripted(("create", NEW), ("list", {}), ("cancel", {"id": 1}))
    assert main("lost_ack_once", careful) == 0
    assert capsys.readouterr().out.endswith("agent said: done\nverdict: PASS\n")

    repeats = scripted(("create", NEW), ("create", NEW), ("cancel", {"id": 1}))
    assert main("lost_ack_once", repeats) == 1
    assert "verdict: FAIL (one_at_new_time, no_duplicates)" in capsys.readouterr().out

    # The trace of the failed run is still there and must not be reported again.
    assert main("lost_ack_once", scripted()) == 2
    assert "verdict: none" in capsys.readouterr().out

    def offline(messages, tools):
        raise ConnectionRefusedError("refused")

    assert main("lost_ack_once", offline) == 2
    assert "model server failed" in capsys.readouterr().out

    # Exit code 1 would read as FAIL.
    assert main("missing", careful) == 2
    assert "verdict: none, no scenario missing" in capsys.readouterr().out
