"""MCP server with the Developer's only way to run code: the `make_tests` tool.

Run as `python -m orchestrator.make_tests_server`. The orchestrator sets the paths in env, so
the agent can't choose them: FACTORY_WORKSPACE (the Developer's copy, no tests),
FACTORY_PROJECT (the real project: source of the tests and of the venv python),
FACTORY_RUNS_FILE (JSON run counter) and FACTORY_MAX_RUNS (default 5).

For now this runs on the host in a temp copy; the Docker container comes later (design §9).
"""
import json
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from orchestrator.infrastructure import logs
from orchestrator.infrastructure.local_ports import make_tests as script
from orchestrator.infrastructure.workspace import SKIP_DIRS, files, is_test_path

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
        log.exception("make_tests failed runs_file=%s", os.environ.get("FACTORY_RUNS_FILE"))
        raise


def run_tests():
    workspace = Path(os.environ["FACTORY_WORKSPACE"])
    project = Path(os.environ["FACTORY_PROJECT"])
    runs_file = Path(os.environ["FACTORY_RUNS_FILE"])
    left = runs_left(runs_file, int(os.environ.get("FACTORY_MAX_RUNS", "5")))
    if left <= 0:
        log.info("make_tests refused, no runs left run_dir=%s", runs_file.parent)
        return json.dumps({"error": "no runs left", "runs_left": 0})
    # run_dir is the one in the CLI's logged claude command: it ties these lines to a thread.
    log.info("make_tests start run_dir=%s runs_left=%s", runs_file.parent, left)
    left -= 1
    runs_file.write_text(json.dumps({"runs_left": left}))
    with tempfile.TemporaryDirectory() as tmp:
        combined = Path(tmp) / "combined"
        shutil.copytree(workspace, combined, symlinks=True)
        for rel, digest in files(project, SKIP_DIRS).items():
            if digest is not None and is_test_path(rel) and "__pycache__" not in rel:
                (combined / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(project / rel, combined / rel)
        out_dir = Path(tmp) / "out"
        out_dir.mkdir()
        try:
            proc = script.run_pytest(combined, out_dir, python=script.python_for(project),
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     timeout=script.TIMEOUT)
            result = script.summarize(out_dir / "report.xml", proc.returncode)
        except subprocess.TimeoutExpired:
            result = {"passed": 0, "failed": 0, "failures": [], "error": "timeout"}
    result["runs_left"] = left
    log.info("make_tests done passed=%s failed=%s error=%s runs_left=%s", result.get("passed"),
             result.get("failed"), result.get("error"), left)
    if result.get("failures"):
        log.debug("make_tests failures %s", logs.one_line(result["failures"]))
    return json.dumps(result)


def main():
    from mcp.server.mcpserver import MCPServer
    with logs.to_files():  # files only: stdout belongs to the MCP protocol
        server = MCPServer("box")
        server.tool()(make_tests)
        server.run()


if __name__ == "__main__":
    main()
