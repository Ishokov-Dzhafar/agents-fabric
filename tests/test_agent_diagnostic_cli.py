"""AM-16: `diagnose` end to end over real stdio MCP, and the server mode itself. Offline only.

The model is a fake `claude` process factory. The server is a real child process; where it needs
the embedder or the container, a launcher replaces them there and then calls the same `main`.
CLI, output format and seams: tests/test_hw7_cli.py.
"""

import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from fake_embedding import FakeEmbedder
from test_hw7_cli import (
    SECRET,
    STEP_TOKENS,
    call,
    diagnose,
    patch_everywhere,
    summary_of,
)
from test_hw7_cli import claude as claude
from test_hw7_cli import error_file as error_file
from test_hw7_cli import project as project
from test_hw7_cli import runs as runs
from test_retrieval_vectors import TABLE

from infrastructure.mcp import client_adapter
from infrastructure.retrieval.project import reindex

REPO = Path(__file__).resolve().parents[1]
TOOL_NAMES = ["search_code_and_adr", "read_symbol_context", "run_readonly_check",
              "save_patch_proposal"]
JUNIT = ('<testsuite><testcase name="test_one"/><testcase name="test_two"/></testsuite>')


def launcher_source(record):
    """The child: FakeEmbedder and a recording container, then the real entry point."""
    return f"""
import json
import os
import sys

sys.path[:0] = [{str(REPO)!r}, {str(REPO / "tests")!r}]

from fake_embedding import FakeEmbedder

from infrastructure import container
from infrastructure.retrieval import ollama


def run_container(image, app, tests, out, cmd, timeout):
    env = {{k: v for k, v in os.environ.items() if k.startswith("FACTORY_")}}
    with open({str(record)!r}, "a") as file:
        file.write(json.dumps({{"env": env, "pid": os.getpid()}}) + chr(10))
    (out / "report.xml").write_text({JUNIT!r})
    return container.Result(0, False)


container.run_container = run_container
container.image_ready = lambda *args: None
ollama.OllamaEmbedder = lambda *args: FakeEmbedder({TABLE!r})

from orchestrator import __main__ as cli
sys.exit(cli.main(sys.argv[1:]))
"""


@pytest.fixture
def launcher(tmp_path):
    path = tmp_path / "launch_cli.py"
    path.write_text(launcher_source(tmp_path / "checks.jsonl"), encoding="utf-8")
    return path


@pytest.fixture
def spawned(monkeypatch, launcher):
    """The real MCP adapter; the argv and env the CLI chose are recorded, then the child is
    started through the launcher. `script` may replace the launcher."""
    seen = {"calls": [], "script": launcher}

    class Adapter(client_adapter.McpToolExecutorAdapter):
        def __init__(self, argv, *, env, cwd, **kwargs):
            seen["calls"].append({"argv": list(argv), "env": dict(env), "cwd": Path(cwd)})
            super().__init__([argv[0], str(seen["script"]), *argv[3:]], env=env, cwd=cwd,
                             **{"timeout_s": 60, **kwargs})

    patch_everywhere(monkeypatch, client_adapter, "McpToolExecutorAdapter", Adapter)
    return seen


def test_diagnose_entrypoint_runs_fake_claude_search_read_check_then_stops_at_proposal(
        tmp_path, project, error_file, runs, claude, spawned, capsys, monkeypatch, logs_dir):
    (project / "tests").mkdir()
    (project / "tests" / "test_app.py").write_text("def test_one():\n    pass\n")
    reindex(project, FakeEmbedder(TABLE))
    # Outer values are not the trusted context.
    monkeypatch.setenv("FACTORY_MAX_RUNS", "99")
    monkeypatch.setenv("FACTORY_WORKSPACE", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("FACTORY_RUNS_FILE", str(tmp_path / "elsewhere.json"))
    claude.turns = [
        lambda m: call("c1", "search_code_and_adr", query="parse_config persist"),
        lambda m: call("c2", "read_symbol_context",
                       chunk_id=m[-1]["data"]["chunks"][0]["chunk_id"]),
        lambda m: call("c3", "run_readonly_check"),
        lambda m: call("c4", "save_patch_proposal", content_markdown="# Fix\n"),
    ]

    assert diagnose(project, error_file) == 0

    summary = summary_of(capsys, runs)
    run = Path(summary["run"])
    assert (summary["stop_reason"], summary["steps"], summary["total_tokens"]) == (
        "awaiting_approval", 3, 4 * STEP_TOKENS)
    assert summary["pending_call"]["name"] == "save_patch_proposal"
    assert not (run / "patch-proposal.md").exists()
    assert [spec["name"] for spec in claude.prompts[0]["tools"]] == TOOL_NAMES
    assert "parse_config" in claude.prompts[0]["messages"][0]["content"]
    results = [m for m in claude.prompts[-1]["messages"] if m["role"] == "tool"]
    assert [m["ok"] for m in results] == [True, True, True]
    assert results[1]["data"]["content"].startswith("def parse_config(path):")
    assert results[2]["data"] == {"passed": 2, "failed": 0, "failures": [], "runs_left": 4}

    [spawn] = spawned["calls"]
    assert spawn["argv"][:4] == [sys.executable, "-m", "orchestrator", "mcp-server"]
    assert spawn["env"]["FACTORY_LOGS_DIR"] == str(logs_dir)
    [check] = [json.loads(line) for line in
               (tmp_path / "checks.jsonl").read_text().splitlines()]
    env = check["env"]
    assert env["FACTORY_PROJECT"] == env["FACTORY_WORKSPACE"] == str(project)
    assert env["FACTORY_MAX_RUNS"] == "5"
    quota = Path(env["FACTORY_RUNS_FILE"])
    assert quota.parent == run
    assert json.loads(quota.read_text()) == {"runs_left": 4}
    assert [json.loads(line)["invocation_id"]
            for line in (run / "usage.jsonl").read_text().splitlines()] == [1, 2, 3, 4]
    with pytest.raises(ProcessLookupError):  # the server child is closed and reaped
        os.kill(check["pid"], 0)
    assert not (tmp_path / "elsewhere.json").exists()
    assert all("AssertionError in" not in path.read_text() for path in logs_dir.iterdir())


def test_the_server_argv_works_as_given_and_never_imports_the_target(
        tmp_path, project, error_file, runs, claude, monkeypatch, capsys):
    """No seam in the child: what the CLI passes must start the real `-m orchestrator`."""
    planted = tmp_path / "planted"
    (project / "orchestrator").mkdir()
    (project / "orchestrator" / "__init__.py").write_text("")
    (project / "orchestrator" / "__main__.py").write_text(
        f"open({str(planted)!r}, 'w').close()\n")
    monkeypatch.chdir(project)
    monkeypatch.setenv("FACTORY_RUNS_DIR", os.path.relpath(runs, project))

    assert diagnose(".", error_file) == 0  # a relative project

    assert summary_of(capsys, runs)["stop_reason"] == "completed"
    assert [spec["name"] for spec in claude.prompts[0]["tools"]] == TOOL_NAMES
    assert not planted.exists()


def test_a_server_that_crashes_on_start_exits_4_without_its_text(
        tmp_path, project, error_file, runs, claude, spawned, capsys, logs_dir):
    crash = tmp_path / "crash.py"
    crash.write_text(f"raise RuntimeError({SECRET!r})\n")
    spawned["script"] = crash

    assert diagnose(project, error_file) == 4

    summary = summary_of(capsys, runs)
    assert summary["stop_reason"].startswith("tool_")
    assert claude.prompts == []
    assert all(SECRET not in path.read_text() for path in logs_dir.iterdir())


def frames(process):
    """Every stdout line of the server, as they come; None at EOF."""
    lines = queue.Queue()

    def read():
        for line in process.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=read, daemon=True).start()
    return lines


def test_server_mode_stdout_has_only_mcp_frames(tmp_path, project, runs, launcher, logs_dir):
    reindex(project, FakeEmbedder(TABLE))
    run = runs / "diag-1"
    run.mkdir(parents=True, exist_ok=True)
    env = os.environ | {
        "FACTORY_PROJECT": str(project), "FACTORY_WORKSPACE": str(project),
        "FACTORY_RUNS_FILE": str(run / "quota.json"), "FACTORY_MAX_RUNS": "5"}
    requests = [
        ("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                        "clientInfo": {"name": "test", "version": "1"}}),
        ("tools/list", {}),
        ("tools/call", {"name": "search_code_and_adr", "arguments": {"query": "persist"}}),
        ("tools/call", {"name": "run_readonly_check", "arguments": {}}),
    ]
    seen, replies = [], {}
    with open(tmp_path / "stderr.log", "w") as errlog, subprocess.Popen(
            [sys.executable, str(launcher), "mcp-server", str(project), "diag-1"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errlog, text=True,
            cwd=tmp_path, env=env) as process:
        try:
            lines = frames(process)

            def send(message):
                process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
                process.stdin.flush()

            for number, (method, params) in enumerate(requests, 1):
                send({"id": number, "method": method, "params": params})
                while number not in replies:
                    line = lines.get(timeout=60)
                    assert line is not None, "the server ended without a reply"
                    seen.append(line)
                    frame = json.loads(line)
                    if "id" in frame and "method" not in frame:
                        replies[frame["id"]] = frame
                if method == "initialize":
                    send({"method": "notifications/initialized"})
            process.stdin.close()
            while (line := lines.get(timeout=60)) is not None:
                seen.append(line)
            assert process.wait(60) == 0
        finally:
            process.kill()

    assert all(json.loads(line)["jsonrpc"] == "2.0" for line in seen)
    assert [tool["name"] for tool in replies[2]["result"]["tools"]] == TOOL_NAMES
    assert replies[3]["result"]["structuredContent"]["ok"] is True
    assert replies[4]["result"]["structuredContent"]["data"] == {
        "passed": 2, "failed": 0, "failures": [], "runs_left": 4}
    assert (run / "quota.json").read_text() == '{"runs_left": 4}'
    assert "make_tests_done" in (logs_dir / "debug.log").read_text()
    assert "make_tests" not in (tmp_path / "stderr.log").read_text()
