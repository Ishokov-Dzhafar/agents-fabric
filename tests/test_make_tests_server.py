import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from infrastructure import logs
from infrastructure.llm.claude import mcp_config
from orchestrator import make_tests_server

ROOT = Path(__file__).resolve().parent.parent
MARKER = "TEST_SOURCE_MARKER"
TESTS = f'''from app import one

HIDDEN = "{MARKER}"


def test_ok():
    assert one() == 1


def test_bad():
    assert one() == 2
'''


def make_dirs(tmp_path):
    project, workspace = tmp_path / "project", tmp_path / "workspace"
    (project / "tests").mkdir(parents=True)
    (project / "tests" / "test_app.py").write_text(TESTS)
    (project / "tests" / "conftest.py").write_text("")
    for root in (project, workspace):
        root.mkdir(exist_ok=True)
        (root / "app.py").write_text("def one():\n    return 1\n")
    return project, workspace


@pytest.fixture
def env(tmp_path, monkeypatch):
    project, workspace = make_dirs(tmp_path)
    runs = tmp_path / "runs.json"
    monkeypatch.setenv("FACTORY_WORKSPACE", str(workspace))
    monkeypatch.setenv("FACTORY_PROJECT", str(project))
    monkeypatch.setenv("FACTORY_RUNS_FILE", str(runs))
    monkeypatch.delenv("FACTORY_MAX_RUNS", raising=False)
    return SimpleEnv(project, workspace, runs)


class SimpleEnv:
    def __init__(self, project, workspace, runs):
        self.project, self.workspace, self.runs = project, workspace, runs


def call():
    return json.loads(make_tests_server.make_tests())


def test_report_is_short_and_has_no_test_source(env):
    report = call()
    assert report["passed"] == 1 and report["failed"] == 1
    assert report["runs_left"] == 4
    assert report["failures"][0]["case"] == "test_bad"
    assert "error" not in report
    text = json.dumps(report)
    assert MARKER not in text and "def test_" not in text and "short test summary" not in text


def test_workspace_is_not_given_the_tests(env):
    call()
    assert not (env.workspace / "tests").exists()
    assert (env.project / "tests" / "test_app.py").read_text() == TESTS


def test_workspace_edits_are_what_runs(env):
    (env.workspace / "app.py").write_text("def one():\n    return 2\n")
    report = call()
    assert report["passed"] == 1 and report["failed"] == 1
    assert report["failures"][0]["case"] == "test_ok"


def test_runs_are_counted_and_exhausted(env, monkeypatch):
    monkeypatch.setenv("FACTORY_MAX_RUNS", "2")
    assert call()["runs_left"] == 1
    assert call()["runs_left"] == 0
    report = call()
    assert report == {"error": "no runs left", "runs_left": 0}
    assert json.loads(env.runs.read_text()) == {"runs_left": 0}


def test_uses_the_project_venv_python(env):
    python = env.project / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(f'#!/bin/sh\ntouch "{env.project}/venv_used"\nexec {sys.executable} "$@"\n')
    python.chmod(0o755)
    call()
    assert (env.project / "venv_used").exists()


def test_tool_has_no_parameters():
    import inspect
    assert not inspect.signature(make_tests_server.make_tests).parameters


def rpc(proc, message):
    proc.stdin.write(json.dumps(message) + "\n")
    proc.stdin.flush()
    return json.loads(proc.stdout.readline())


@pytest.fixture
def server(env):
    """The server as `claude` starts it, initialized over stdio."""
    server_env = dict(os.environ, PYTHONPATH=str(ROOT), FACTORY_WORKSPACE=str(env.workspace),
                      FACTORY_PROJECT=str(env.project), FACTORY_RUNS_FILE=str(env.runs))
    proc = subprocess.Popen([sys.executable, "-m", "orchestrator.make_tests_server"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                            stderr=subprocess.PIPE, env=server_env, cwd=env.workspace)
    try:
        init = rpc(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "t", "version": "0"}}})
        assert "result" in init
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
                         + "\n")
        yield proc
    finally:
        proc.kill()
        proc.wait()


def call_tool(proc):
    return rpc(proc, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                      "params": {"name": "make_tests", "arguments": {}}})["result"]


def test_stdio_protocol_smoke(server, logs_dir):
    tools = rpc(server, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    assert [t["name"] for t in tools] == ["make_tests"]
    assert tools[0]["inputSchema"].get("properties", {}) == {}
    report = json.loads(call_tool(server)["content"][0]["text"])
    assert report["passed"] == 1 and report["runs_left"] == 4
    text = (logs_dir / "debug.log").read_text()
    assert "make_tests_start runs_left=5" in text
    assert "make_tests_done passed=1 failed=1 error=False runs_left=4" in text
    line = f"make_tests failures {json.dumps(report['failures'], ensure_ascii=False)}\n"
    assert report["failures"][0]["case"] == "test_bad" and line not in text
    assert MARKER not in text
    assert not (logs_dir / "errors.log").exists()


def test_a_failing_tool_call_is_logged_with_its_traceback(env, server, logs_dir):
    env.runs.write_text("not json")
    assert call_tool(server)["isError"]
    errors = (logs_dir / "errors.log").read_text()
    assert "make_tests_failed" in errors and str(env.runs) not in errors
    assert "Traceback" in errors and "JSONDecodeError" in errors


def test_a_failure_without_the_env_keeps_its_error(env, monkeypatch, logs_dir):
    monkeypatch.delenv("FACTORY_RUNS_FILE")
    with logs.to_files(), pytest.raises(ToolError, match="make_tests failed; see diagnostic logs"):
        call()
    assert "make_tests_failed" in (logs_dir / "errors.log").read_text()


def test_server_answers_when_logs_cannot_be_written(env, tmp_path, monkeypatch, request):
    (tmp_path / "taken").write_text("")
    monkeypatch.setenv("FACTORY_LOGS_DIR", str(tmp_path / "taken"))
    result = call_tool(request.getfixturevalue("server"))
    assert json.loads(result["content"][0]["text"])["passed"] == 1


def resolved_packages(args, cwd):
    """Where `domain` and `infrastructure` come from for `python <args before -m> -c ...`."""
    flags = args[:args.index("-m")]
    code = "import domain, infrastructure; print(domain.__file__, infrastructure.__file__)"
    proc = subprocess.run([sys.executable, *flags, "-c", code], cwd=cwd, capture_output=True,
                          text=True, env=dict(os.environ, PYTHONPATH=str(ROOT)))
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.split()


def test_a_project_with_its_own_layer_folders_cannot_shadow_the_factorys(tmp_path):
    project = tmp_path / "project"
    for name in ("domain", "application", "infrastructure"):
        (project / name).mkdir(parents=True)
        (project / name / "__init__.py").write_text("")
    args = mcp_config("developer", project, tmp_path, tmp_path / "runs.json")[
        "mcpServers"]["box"]["args"]
    assert resolved_packages(args, project) == [str(ROOT / "domain" / "__init__.py"),
                                                str(ROOT / "infrastructure" / "__init__.py")]
    # Without -P the working directory comes first: this is what the flag prevents.
    assert resolved_packages([a for a in args if a != "-P"], project) == [
        str(project / "domain" / "__init__.py"), str(project / "infrastructure" / "__init__.py")]


def test_the_server_command_does_not_run_an_orchestrator_folder_planted_in_the_project(tmp_path):
    planted = tmp_path / "project" / "orchestrator"
    planted.mkdir(parents=True)
    marker = tmp_path / "executed"
    for name in ("__init__.py", "make_tests_server.py"):
        (planted / name).write_text(f"open({str(marker)!r}, 'w').close()\n")
    box = mcp_config("developer", planted.parent, tmp_path, tmp_path / "runs.json")[
        "mcpServers"]["box"]
    subprocess.run([box["command"], *box["args"]], cwd=planted.parent, stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=60, check=False, env={**os.environ, **box["env"]})
    assert not marker.exists()
