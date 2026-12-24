"""A real SDK stdio session against the server in its own process, offline with FakeEmbedder."""

import sys
from pathlib import Path

import anyio
import pytest
from fake_embedding import FakeEmbedder
from mcp import ClientSession, StdioServerParameters, stdio_client
from test_retrieval_vectors import TABLE

from application.agent_runner import AgentRunner
from domain.agent import AgentDecision, AgentToolCall, LLMCallResult, StopReason, TokenUsage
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
