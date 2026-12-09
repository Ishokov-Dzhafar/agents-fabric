"""MCP server with the Developer's only way to run code: the `make_tests` tool.

Run as `python -m orchestrator.make_tests_server`. The orchestrator sets the paths in env, so
the agent can't choose them: FACTORY_WORKSPACE (the Developer's copy, no tests),
FACTORY_PROJECT (the real project: source of the tests and of the image name),
FACTORY_RUNS_FILE (JSON run counter) and FACTORY_MAX_RUNS (default 5).

The tests run only in the Docker container (see scripts/make_tests.py): no pytest on the host.
"""
import json
import logging
import os
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from infrastructure import logs
from infrastructure.local_ports import make_tests as script

log = logging.getLogger("orchestrator.make_tests")  # not __name__: "__main__" under -m


def runs_left(runs_file, default):
    try:
        return json.loads(runs_file.read_text())["runs_left"]
    except FileNotFoundError:
        return default


def make_tests() -> str:
    """Run the tests on your code. Returns a short report: counts, up to 5 failures, runs_left."""
    try:
        return run_tests()
    except Exception:
        # The MCP SDK catches it, so it never leaves main.
        logs.event(log, "make_tests_failed", level=logging.ERROR)
        raise ToolError("make_tests failed; see diagnostic logs") from None


def run_tests():
    workspace = Path(os.environ["FACTORY_WORKSPACE"])
    project = Path(os.environ["FACTORY_PROJECT"])
    runs_file = Path(os.environ["FACTORY_RUNS_FILE"])
    left = runs_left(runs_file, int(os.environ.get("FACTORY_MAX_RUNS", "5")))
    if left <= 0:
        logs.event(log, "make_tests_refused", runs_left=0)
        return json.dumps({"error": "no runs left", "runs_left": 0})
    logs.event(log, "make_tests_start", runs_left=left)
    result = script.summarize(*script.run_checked(project, workspace, project))
    left -= 1  # only after the run: a SandboxError above costs nothing
    runs_file.write_text(json.dumps({"runs_left": left}))
    result["runs_left"] = left
    logs.event(log, "make_tests_done", passed=result.get("passed"), failed=result.get("failed"),
               error="error" in result, runs_left=left)
    return json.dumps(result)


def main():
    from mcp.server.mcpserver import MCPServer
    with logs.to_files():  # files only: stdout belongs to the MCP protocol
        server = MCPServer("box")
        server.tool()(make_tests)
        server.run()


if __name__ == "__main__":
    main()
