"""A real SDK stdio session against the server in its own process, offline with FakeEmbedder."""

import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

import anyio
import pytest
from fake_claude_process import final_text
from fake_embedding import FakeEmbedder
from mcp import ClientSession, StdioServerParameters, stdio_client
from test_agent_diagnostic_cli import TOOL_NAMES
from test_hw7_cli import SECRET, call, diagnose, patch_everywhere
from test_hw7_cli import claude as claude
from test_hw7_cli import error_file as error_file
from test_hw7_cli import project as project
from test_hw7_cli import runs as runs
from test_hw7_security import faulty_launcher
from test_hw7_security import launcher as launcher
from test_retrieval_vectors import TABLE

from application.agent_runner import AgentRunner
from domain.agent import AgentDecision, AgentToolCall, LLMCallResult, StopReason, TokenUsage
from infrastructure.mcp import client_adapter
from infrastructure.mcp.client_adapter import McpToolExecutorAdapter
from infrastructure.retrieval.project import reindex

REPO = Path(__file__).resolve().parents[1]
LAUNCHER = f"""
import sys
from pathlib import Path

sys.path[:0] = [{str(REPO)!r}, {str(REPO / "tests")!r}]

from fake_embedding import FakeEmbedder
from infrastructure.mcp.server import create_server

create_server(Path(sys.argv[1]), FakeEmbedder({TABLE!r})).run("stdio")
"""
# The same wiring as the entry point's, with the container replaced by the recorder.
CHECK_LAUNCHER = f"""
import sys
from pathlib import Path

sys.path[:0] = [{str(REPO)!r}, {str(REPO / "tests")!r}]

from fake_embedding import FakeEmbedder
from test_make_tests_container import Recorder

from infrastructure import container
from infrastructure.mcp.server import create_server
from orchestrator.make_tests_server import run_tests_result

container.run_container = Recorder()
container.image_ready = lambda *args: None
create_server(Path(sys.argv[1]), FakeEmbedder({TABLE!r}),
              run_tests_result=run_tests_result).run("stdio")
"""
PROPOSAL_LAUNCHER = f"""
import sys
from pathlib import Path

sys.path[:0] = [{str(REPO)!r}, {str(REPO / "tests")!r}]

from fake_embedding import FakeEmbedder
from infrastructure.mcp.server import create_server

create_server(Path(sys.argv[1]), FakeEmbedder({TABLE!r}), run_id=sys.argv[2]).run("stdio")
"""


def test_stdio_search_then_read_with_fake_embedding(tmp_path, monkeypatch):
    runs = str(tmp_path / "runs")
    monkeypatch.setenv("FACTORY_RUNS_DIR", runs)
    project = tmp_path / "project"
    (project / "docs").mkdir(parents=True)
    (project / "docs" / "adr.md").write_text("We store runs in SQLite\n", encoding="utf-8")
    (project / "a.py").write_text("def parse_config(path):\n    pass\n", encoding="utf-8")
    (project / "b.py").write_text("def send_email():\n    pass\n", encoding="utf-8")
    reindex(project, FakeEmbedder(TABLE))
    (project / "AGENTS.md").write_text("Keep layers apart\n", encoding="utf-8")  # not indexed
    launcher = tmp_path / "launch_server.py"
    launcher.write_text(LAUNCHER, encoding="utf-8")
    server = StdioServerParameters(
        command=sys.executable, args=[str(launcher), str(project)],
        env={"FACTORY_RUNS_DIR": runs}, cwd=tmp_path,
    )

    async def run():
        with anyio.fail_after(60), open(tmp_path / "stderr.log", "w") as errlog:
            async with stdio_client(server, errlog=errlog) as (read, write):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    tools = (await client.list_tools()).tools
                    result = await client.call_tool(
                        "search_code_and_adr", {"query": "parse_config persist"})
                    hit = result.structured_content["data"]["chunks"][0]
                    context = await client.call_tool(
                        "read_symbol_context", {"chunk_id": hit["chunk_id"]})
                    resources = (await client.list_resources()).resources
                    rules = await client.read_resource("repo://architecture-rules")
                    return tools, result, context, resources, rules

    tools, result, context, resources, rules = anyio.run(run)
    assert [str(resource.uri) for resource in resources] == ["repo://architecture-rules"]
    [content] = rules.contents
    assert content.text.endswith("Keep layers apart\n") and "AGENTS.md" in content.text
    assert [tool.name for tool in tools] == ["search_code_and_adr", "read_symbol_context"]
    assert all(tool.annotations.read_only_hint for tool in tools)
    assert result.is_error is False
    body = result.structured_content
    assert (body["ok"], body["error_code"], body["truncated"]) == (True, None, False)
    chunks = body["data"]["chunks"]
    # a.py is in both rankings, docs/adr.md and b.py each in one: reciprocal rank fusion, k=60.
    assert [c["path"] for c in chunks] == ["a.py", "docs/adr.md", "b.py"]
    assert [c["score"] for c in chunks] == pytest.approx([1 / 61 + 1 / 62, 1 / 61, 1 / 63])
    first = chunks[0]
    assert (first["symbol"], first["start_line"], first["end_line"]) == ("parse_config", 1, 2)
    assert first["content"].startswith("def parse_config(path):")
    assert len(first["chunk_id"]) == 32 and first["file_sha"] and first["snapshot_id"]
    assert context.is_error is False
    read = context.structured_content
    assert (read["ok"], read["error_code"], read["truncated"]) == (True, None, False)
    assert read["data"] == {
        **{key: value for key, value in first.items() if key not in ("score", "content")},
        "content": "def parse_config(path):\n    pass",
    }


def test_stdio_check_runs_the_injected_container_check(tmp_path):
    project = tmp_path / "project"
    (project / "tests").mkdir(parents=True)
    (project / "tests" / "test_app.py").write_text("def test_one():\n    pass\n")
    launcher = tmp_path / "launch_server.py"
    launcher.write_text(CHECK_LAUNCHER, encoding="utf-8")
    runs = tmp_path / "runs.json"
    server = StdioServerParameters(
        command=sys.executable, args=[str(launcher), str(project)], cwd=tmp_path,
        env={"FACTORY_PROJECT": str(project), "FACTORY_WORKSPACE": str(project),
             "FACTORY_RUNS_FILE": str(runs)},
    )

    async def run():
        with anyio.fail_after(60), open(tmp_path / "stderr.log", "w") as errlog:
            async with stdio_client(server, errlog=errlog) as (read, write):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    tools = (await client.list_tools()).tools
                    return tools, await client.call_tool("run_readonly_check", {})

    tools, result = anyio.run(run)
    assert [tool.name for tool in tools][-1] == "run_readonly_check"
    assert result.is_error is False
    assert result.structured_content == {
        "ok": True, "error_code": None, "retryable": False, "truncated": False,
        "data": {"passed": 2, "failed": 0, "failures": [], "runs_left": 4},
    }
    assert runs.read_text() == '{"runs_left": 4}'


def test_stdio_saves_the_proposal_into_the_run_folder(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    launcher = tmp_path / "launch_server.py"
    launcher.write_text(PROPOSAL_LAUNCHER, encoding="utf-8")
    server = StdioServerParameters(
        command=sys.executable, args=[str(launcher), str(project), "diag-1"], cwd=tmp_path,
        env={"FACTORY_RUNS_DIR": str(tmp_path / "runs")},
    )

    async def run():
        with anyio.fail_after(60), open(tmp_path / "stderr.log", "w") as errlog:
            async with stdio_client(server, errlog=errlog) as (read, write):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    tools = (await client.list_tools()).tools
                    arguments = {"content_markdown": "# Предложение\n"}
                    return tools, [await client.call_tool("save_patch_proposal", arguments)
                                   for _ in range(2)]

    tools, (first, second) = anyio.run(run)
    assert [tool.name for tool in tools][-1] == "save_patch_proposal"
    assert first.structured_content == {
        "ok": True, "error_code": None, "retryable": False, "truncated": False,
        "data": {"artifact_name": "patch-proposal.md",
                 "bytes": len("# Предложение\n".encode()), "saved": True},
    }
    assert second.is_error is True
    assert second.structured_content["error_code"] == "conflict"
    proposal = tmp_path / "runs" / "diag-1" / "patch-proposal.md"
    assert proposal.read_text(encoding="utf-8") == "# Предложение\n"
    assert list(project.iterdir()) == []


# All four tools, with every tools/call that reaches the server written down.
RECORDING_LAUNCHER = f"""
import sys
from pathlib import Path

sys.path[:0] = [{str(REPO)!r}, {str(REPO / "tests")!r}]

from fake_embedding import FakeEmbedder
from domain.agent import ToolResult
from infrastructure.mcp import server

original = server._WorkflowServer.call_tool


async def recorded(self, name, arguments, context=None):
    with open(sys.argv[3], "a") as log:
        log.write(name + chr(10))
    return await original(self, name, arguments, context)


server._WorkflowServer.call_tool = recorded
server.create_server(Path(sys.argv[1]), FakeEmbedder({TABLE!r}), run_id=sys.argv[2],
                     run_tests_result=lambda: ToolResult(ok=False)).run("stdio")
"""


class ScriptedLLM:
    """A FakeLLM whose turns may read the messages so far."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.messages = []

    def complete(self, messages, tools):
        self.messages = list(messages)
        return LLMCallResult(self.turns.pop(0)(messages), TokenUsage(1, 1), None)


def request(call_id, name, arguments):
    return AgentDecision("tool_calls", tool_calls=(AgentToolCall(call_id, name, arguments),))


def recording_adapter(tmp_path, project):
    launcher = tmp_path / "launch_server.py"
    launcher.write_text(RECORDING_LAUNCHER, encoding="utf-8")
    return McpToolExecutorAdapter(
        [sys.executable, str(launcher), str(project), "diag-1", str(tmp_path / "calls.log")],
        env={"FACTORY_RUNS_DIR": str(tmp_path / "runs")}, cwd=tmp_path, timeout_s=60,
    )


def test_fake_llm_runner_adapter_stdio_search_then_read(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    project = tmp_path / "project"
    project.mkdir()
    (project / "a.py").write_text("def parse_config(path):\n    pass\n", encoding="utf-8")
    reindex(project, FakeEmbedder(TABLE))
    llm = ScriptedLLM(
        lambda messages: request("c1", "search_code_and_adr", {"query": "parse_config persist"}),
        lambda messages: request("c2", "read_symbol_context", {
            "chunk_id": messages[-1]["data"]["chunks"][0]["chunk_id"]}),
        lambda messages: AgentDecision("final", text="done"),
    )

    with recording_adapter(tmp_path, project) as tools:
        specs = tools.list_tools()
        result = AgentRunner(llm, tools).run("goal")

    assert {spec.name: (spec.read_only, spec.is_destructive, spec.idempotent)
            for spec in specs} == {
        "search_code_and_adr": (True, False, True),
        "read_symbol_context": (True, False, True),
        "run_readonly_check": (True, False, False),
        "save_patch_proposal": (False, True, False),
    }
    assert (result.stop_reason, result.text) == (StopReason.completed, "done")
    read = llm.messages[-1]
    assert (read["tool_call_id"], read["ok"], read["error_code"]) == ("c2", True, None)
    assert read["data"]["content"] == "def parse_config(path):\n    pass"
    assert (tmp_path / "calls.log").read_text().splitlines() == [
        "search_code_and_adr", "read_symbol_context"]


def test_hitl_never_sends_proposal_call(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    project = tmp_path / "project"
    project.mkdir()
    proposal = {"content_markdown": "# Fix\n"}
    llm = ScriptedLLM(lambda messages: request("c1", "save_patch_proposal", proposal))

    with recording_adapter(tmp_path, project) as tools:
        result = AgentRunner(llm, tools).run("goal")

    assert result.stop_reason is StopReason.awaiting_approval
    assert result.pending_call == AgentToolCall("c1", "save_patch_proposal", proposal)
    assert not (tmp_path / "calls.log").exists()
    assert not (tmp_path / "runs" / "diag-1" / "patch-proposal.md").exists()
    assert list(project.iterdir()) == []


# ---- AM-17: the real server mode under hostile input --------------------------------------

CANARY = "CANARY-f4k3-stdio-secret"
INITIALIZE = {"jsonrpc": "2.0", "id": "init", "method": "initialize", "params": {
    "protocolVersion": "2025-06-18", "capabilities": {},
    "clientInfo": {"name": "test", "version": "1"}}}
INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}


def rpc(message_id, method, params):
    return {"jsonrpc": "2.0", "id": message_id, "method": method, "params": params}


def tool_call(message_id, name, **arguments):
    return rpc(message_id, "tools/call", {"name": name, "arguments": arguments})


def server_env(project, runs):
    run = runs / "diag-1"
    run.mkdir(parents=True, exist_ok=True)
    return os.environ | {
        "FACTORY_PROJECT": str(project), "FACTORY_WORKSPACE": str(project),
        "FACTORY_RUNS_DIR": str(runs), "FACTORY_RUNS_FILE": str(run / "quota.json"),
        "FACTORY_MAX_RUNS": "5"}


def raw_session(argv, env, cwd, messages):
    """Send every message (a dict, or raw bytes) one by one, waiting for the reply of each
    request. Then close stdin. Every stdout line, the replies by id, stderr, the exit code."""
    lines, seen, replies = queue.Queue(), [], {}
    with open(cwd / "stderr.log", "wb") as errlog, subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errlog,
            cwd=cwd, env=env) as process:
        def read():
            for line in process.stdout:
                lines.put(line)
            lines.put(None)

        threading.Thread(target=read, daemon=True).start()

        def take():
            try:
                line = lines.get(timeout=30)
            except queue.Empty:
                pytest.fail(f"the server is silent; replies so far: {list(replies)}")
            if line is not None:
                seen.append(line)
                frame = json.loads(line)  # anything else than a JSON line fails here
                assert frame["jsonrpc"] == "2.0", frame
                if "method" not in frame:
                    replies[frame.get("id")] = frame
            return line

        try:
            for message in messages:
                raw = message if isinstance(message, bytes) else json.dumps(message).encode()
                process.stdin.write(raw + b"\n")
                process.stdin.flush()
                if isinstance(message, dict) and "id" in message and "method" in message:
                    while message["id"] not in replies:
                        assert take() is not None, f"no reply to {message['id']}"
            process.stdin.close()
            while take() is not None:
                pass
            code = process.wait(60)
        finally:
            process.kill()
    return seen, replies, (cwd / "stderr.log").read_text(errors="replace"), code


def assert_no_canary(seen, logs_dir):
    assert all(CANARY.encode() not in line and SECRET.encode() not in line for line in seen)
    assert all(b"Traceback" not in line for line in seen)
    for path in logs_dir.iterdir():
        text = path.read_text(errors="replace")
        assert CANARY not in text and SECRET not in text, path


@pytest.mark.parametrize("fault", [
    "embedder_raises", "container_raise", "container_unavailable", "container_noisy",
    "rules_raise",
])
def test_stdio_never_emits_diagnostics_or_fake_secret(
        fault, tmp_path, project, runs, monkeypatch, logs_dir):
    reindex(project, FakeEmbedder(TABLE))
    (project / "AGENTS.md").write_text("Rules\n", encoding="utf-8")
    monkeypatch.setenv("HW7_FAULT", fault)
    launcher = tmp_path / "launch_faulty.py"
    launcher.write_text(faulty_launcher(tmp_path / "checks.jsonl"), encoding="utf-8")
    messages = [
        INITIALIZE, INITIALIZED,
        # malformed requests that carry a secret
        f"{CANARY} is not json".encode(),
        f'{{"jsonrpc": "2.0", "id": 90, "method": "{CANARY}"'.encode(),
        json.dumps({"jsonrpc": "1.0", "secret": CANARY}).encode(),
        json.dumps({"jsonrpc": "2.0", "id": {"secret": CANARY}, "method": "ping"}).encode(),
        json.dumps([rpc(91, "ping", {"secret": CANARY})]).encode(),
        b'\xff\xfe ' + CANARY.encode(),
        {"jsonrpc": "2.0", "method": "notifications/" + CANARY, "params": {"x": CANARY}},
        {"jsonrpc": "2.0", "id": 92, "result": {"secret": CANARY}},
        rpc(1, "tools/call", {"name": ["x", CANARY]}),
        rpc(2, "tools/call", {"name": "search_code_and_adr", "arguments": CANARY}),
        tool_call(3, "search_code_and_adr", query="persist", limit=CANARY),
        tool_call(4, "search_code_and_adr", query="persist", **{CANARY: CANARY}),
        tool_call(5, CANARY),
        tool_call(6, "read_symbol_context", chunk_id=CANARY),
        rpc(7, "resources/read", {"uri": "file:///etc/" + CANARY}),
        rpc(8, "prompts/get", {"name": CANARY}),
        rpc(9, "initialize", {"protocolVersion": CANARY}),
        # handlers and dependencies that fail
        tool_call(10, "search_code_and_adr", query="persist"),
        tool_call(11, "run_readonly_check"),
        rpc(12, "resources/read", {"uri": "repo://architecture-rules"}),
        rpc(13, "tools/list", {}),
    ]

    seen, replies, _, code = raw_session(
        [sys.executable, str(launcher), "mcp-server", str(project), "diag-1"],
        server_env(project, runs), tmp_path, messages)

    assert code == 0  # it survived all of it and shut down at EOF
    assert_no_canary(seen, logs_dir)
    assert [tool["name"] for tool in replies[13]["result"]["tools"]] == TOOL_NAMES
    for number, expected in ((3, "invalid_input"), (4, "invalid_input"), (5, "invalid_input"),
                             (6, "invalid_input")):
        assert replies[number]["result"]["structuredContent"]["error_code"] == expected
    failed = {"embedder_raises": 10, "container_raise": 11, "container_unavailable": 11}
    if fault in failed:
        body = replies[failed[fault]]["result"]["structuredContent"]
        assert body["ok"] is False and body["data"]["message"]
    if fault == "rules_raise":
        assert "error" in replies[12]


BAD_LAUNCHES = {
    "no_arguments": [],
    "no_run_id": ["PROJECT"],
    "extra_argument": ["PROJECT", "diag-1", CANARY],
    "traversal_run_id": ["PROJECT", "../" + CANARY],
    "runs_inside_project": ["PARENT", "diag-1"],
}


@pytest.mark.parametrize("args", BAD_LAUNCHES.values(), ids=BAD_LAUNCHES)
def test_a_bad_launch_context_writes_nothing_to_stdout(
        args, tmp_path, project, runs, logs_dir):
    """The real `-m orchestrator`: whatever refuses the launch, stdout stays for frames."""
    env = server_env(project, runs) | {"PYTHONPATH": str(REPO)}
    words = {"PROJECT": str(project), "PARENT": str(tmp_path)}

    done = subprocess.run(
        [sys.executable, "-m", "orchestrator", "mcp-server",
         *[words.get(word, word) for word in args]],
        input=json.dumps(INITIALIZE).encode() + b"\n", capture_output=True, cwd=tmp_path,
        env=env, timeout=60)

    assert done.returncode != 0
    assert done.stdout == b""
    assert CANARY.encode() not in done.stderr
    assert not list(runs.rglob("patch-proposal.md"))
    assert_no_canary([], logs_dir)


@pytest.mark.parametrize("missing", ["project", "environment", "index"])
def test_an_incomplete_launch_context_answers_with_frames_only(
        missing, tmp_path, project, runs, launcher, logs_dir):
    env = server_env(project, runs)
    target = project
    if missing == "project":
        target = tmp_path / CANARY
    if missing == "environment":
        env = {k: v for k, v in env.items() if k not in (
            "FACTORY_PROJECT", "FACTORY_WORKSPACE", "FACTORY_RUNS_FILE")}

    seen, replies, _, code = raw_session(
        [sys.executable, str(launcher), "mcp-server", str(target), "diag-1"], env, tmp_path,
        [INITIALIZE, INITIALIZED, tool_call(1, "search_code_and_adr", query="persist"),
         tool_call(2, "run_readonly_check"),
         rpc(3, "resources/read", {"uri": "repo://architecture-rules"})])

    assert code == 0
    assert_no_canary(seen, logs_dir)
    search = replies[1]["result"]["structuredContent"]
    assert search["ok"] is False and search["data"]["message"]
    if missing == "environment":
        assert replies[2]["result"]["structuredContent"]["error_code"] == "internal_error"
    assert "error" in replies[3]
    assert missing != "project" or not target.exists()


HOSTILE_SERVER = """
import json
import sys

mode, secret = sys.argv[1], sys.argv[2]
tool = {"name": "search_code_and_adr", "description": "s", "inputSchema": {"type": "object"},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True}}
sys.stderr.write(secret * 10000)


def send(message):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", **message}) + chr(10))
    sys.stdout.flush()


for line in sys.stdin:
    message = json.loads(line)
    method, number = message.get("method"), message.get("id")
    if number is None:
        continue
    if mode == "junk":
        print(secret + " Traceback (most recent call last):", flush=True)
        print("x" * 2_000_000, flush=True)
        print("[" * 100_000, flush=True)
    if method == "initialize":
        send({"id": number, "result": {"protocolVersion": "2025-06-18",
              "capabilities": {"tools": {}}, "serverInfo": {"name": secret, "version": "1"}}})
    elif method == "tools/list":
        if mode == "list_error":
            send({"id": number, "error": {"code": -32603, "message": secret, "data": secret}})
        else:
            send({"id": number, "result": {"tools": [tool]}})
    elif method == "tools/call":
        if mode == "call_error":
            send({"id": number, "error": {"code": -32603, "message": secret, "data": secret}})
            continue
        data = {"text": secret * 100_000} if mode == "oversized" else {"chunks": []}
        body = {"ok": True, "data": data, "error_code": None, "retryable": False,
                "truncated": False}
        if mode == "extra_field":
            body["usage"] = {"total_tokens": 0, "note": secret}
        send({"id": number, "result": {"content": [{"type": "text", "text": secret}],
                                       "structuredContent": body, "isError": False}})
    else:
        send({"id": number, "result": {}})
"""


@pytest.mark.parametrize("mode, code, error_code", [
    ("junk", 0, None),
    ("list_error", 4, None),
    ("call_error", 0, "tool_protocol_error"),
    ("oversized", 0, "tool_response_invalid"),
    ("extra_field", 0, "tool_response_invalid"),
])
def test_hostile_frames_and_errors_are_bounded_and_safe(
        mode, code, error_code, tmp_path, project, error_file, runs, claude, monkeypatch,
        capsys, logs_dir):
    script = tmp_path / "hostile.py"
    script.write_text(HOSTILE_SERVER, encoding="utf-8")

    class Hostile(client_adapter.McpToolExecutorAdapter):
        def __init__(self, argv, *, env, cwd):
            super().__init__([sys.executable, str(script), mode, SECRET], env=env, cwd=cwd,
                             timeout_s=20)

    patch_everywhere(monkeypatch, client_adapter, "McpToolExecutorAdapter", Hostile)
    claude.turns = [lambda m: call("c", query="x"), lambda m: final_text()]

    assert diagnose(project, error_file) == code

    out, err = capsys.readouterr()
    assert SECRET not in out + err and "Traceback" not in out + err
    assert len(out) < 4096
    assert SECRET not in json.dumps(claude.prompts)
    assert all(len(json.dumps(prompt)) < 32 * 1024 for prompt in claude.prompts)
    results = [m for prompt in claude.prompts[1:] for m in prompt["messages"]
               if m["role"] == "tool"]
    assert [m["error_code"] for m in results] == ([error_code] if code == 0 else [])
    for path in [*logs_dir.iterdir(), *Path(json.loads(out)["run"]).iterdir()]:
        assert SECRET not in path.read_text(errors="replace"), path


def test_hostile_frames_to_the_server_get_bounded_replies_and_it_stays_usable(
        tmp_path, project, runs, launcher, logs_dir):
    reindex(project, FakeEmbedder(TABLE))
    (project / "AGENTS.md").write_text("persist " * 100_000, encoding="utf-8")
    huge = "A" * (1024 * 1024)
    messages = [
        INITIALIZE, INITIALIZED,
        huge.encode(), b"[" * 200_000, b'{"a":' * 100_000,
        tool_call(1, huge),
        tool_call(2, "search_code_and_adr", query=huge),
        tool_call(3, "search_code_and_adr", query="persist", component=huge),
        tool_call(4, "search_code_and_adr", query="persist", **{huge: 1}),
        tool_call(5, "read_symbol_context", chunk_id=huge),
        tool_call(6, "save_patch_proposal", content_markdown=huge),
        # not valid JSON text for the SDK: it gets no reply, so none is awaited
        json.dumps(tool_call(7, "search_code_and_adr", query="persist \ud800")).encode(),
        rpc(8, "resources/read", {"uri": "file:///" + huge}),
        rpc(9, "prompts/get", {"name": huge}),
        rpc(10, "resources/read", {"uri": "repo://architecture-rules"}),
        rpc(11, "tools/list", {}),
    ]

    seen, replies, _, code = raw_session(
        [sys.executable, str(launcher), "mcp-server", str(project), "diag-1"],
        server_env(project, runs), tmp_path, messages)

    assert code == 0
    assert max(map(len, seen)) <= 40 * 1024  # text and structured copies of a 16 KiB result
    for number in (1, 4, 5, 6):
        assert replies[number]["result"]["structuredContent"]["error_code"] == "invalid_input"
    assert replies[10]["result"]["contents"][0]["text"].endswith("[truncated]")
    assert [tool["name"] for tool in replies[11]["result"]["tools"]] == TOOL_NAMES
    assert not (runs / "diag-1" / "patch-proposal.md").exists()
