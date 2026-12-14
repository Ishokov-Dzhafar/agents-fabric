"""MCP server with the shared role tools of one role and stage.

Run as `python -m orchestrator.role_tools_server`. The orchestrator sets FACTORY_TOOLS_ROLE,
FACTORY_TOOLS_STAGE, FACTORY_TOOLS_ROOT, FACTORY_RUN_ID and FACTORY_RUNS_DIR in env, so the model
can't choose them. The Developer's `make_tests` runs `make_tests_server.run_tests` with its env.
"""
import os
import sys
from pathlib import Path


def make_tests_for(role, stage):
    if (role, stage) != ("developer", "code"):
        return None
    from orchestrator.make_tests_server import run_tests
    return run_tests


def main():
    # Launch with `python -P -m`. As a second line of defence the working folder (a project that
    # may have its own `domain`) leaves the path and this repository comes first on it.
    here = os.path.abspath(os.getcwd())
    sys.path[:] = [entry for entry in sys.path if os.path.abspath(entry or ".") != here]
    root = str(Path(__file__).resolve().parent.parent)
    sys.path.insert(0, root)
    try:
        from infrastructure import logs
        from infrastructure.llm import role_tools_mcp
    except ImportError:
        sys.stderr.write("role tools: cannot start\n")
        return 2
    with logs.to_files():  # files only: stdout belongs to the MCP protocol
        return role_tools_mcp.main(make_tests_for)


if __name__ == "__main__":
    sys.exit(main())
