"""UT-9: the shared role tools over a thin stdio MCP transport, plus the tool-call journal.

Assumed interface (docs/plans/e5-universal-tools.md UT-9, docs/plans/e5-tools-contract.md P3, Q3):

- Entry point `python -m orchestrator.role_tools_server` (outside the layers, like
  `make_tests_server`; it needs `role_tools_server` in `entry_modules` of the import contract).
  The transport is hand-written newline-delimited JSON-RPC 2.0 on stdin/stdout, no new package.
  The factory sets the launch parameters in the environment, the model never does:
  FACTORY_TOOLS_ROLE, FACTORY_TOOLS_STAGE, FACTORY_TOOLS_ROOT (the folder the role works in),
  FACTORY_RUN_ID and FACTORY_RUNS_DIR (default `<repo>/.runs`, as in `infrastructure.bootstrap`).
  A missing or unsupported role/stage, a missing root, or a run id that is not a plain folder
  name makes the process exit non-zero before it answers anything.
- `initialize` echoes the client's protocolVersion and answers `capabilities.tools`.
  `tools/list` is exactly `toolset(role, stage, ctx)` (name, description, inputSchema=parameters)
  with `ctx = ToolContext(root, deprecations=[], make_tests=run_tests)`; the runner is passed only
  for developer/code (`orchestrator.make_tests_server.run_tests`).
- `tools/call` returns `{"content": [{"type": "text", "text": <json of the dispatch envelope>}],
  "isError": not envelope["ok"]}`. Refusals are envelopes, not JSON-RPC errors; JSON-RPC errors
  are only for malformed requests (-32700, -32600, -32601, -32602).
- Journal: `<runs dir>/<run id>/tool-journal.jsonl`, one JSON object per `tools/call`, with
  ts, run_id, role, stage, tool, arguments, ok, code, truncated, result_bytes, duration_ms.
  The record is written BEFORE dispatch (write-ahead): the five outcome keys are present and
  null. A search query is logged only as `query_chars`. See test_role_tools_mcp_hardening.py.
  `arguments` holds paths relative to the root, sizes instead of contents; never file contents,
  `content`/`old_text`/`new_text`/`reason` texts, tool results or secrets. Absolute paths are
  masked. The journal is not written to the diagnostic logs.
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from test_make_tests_server import FAKE_CONTAINER, MARKER, ROOT, make_dirs

from infrastructure.llm.role_tools import ToolContext, dispatch, toolset

CANARY = "CANARY_SECRET_UT9_7f3a91"
ENV_CANARY = "CANARY_ENV_KEY_UT9_c41d08"
BODY_CANARY = "CANARY_FILE_BODY_UT9_5be2aa"
NEW_CANARY = "CANARY_WRITTEN_TEXT_UT9_90ab12"
REASON_CANARY = "CANARY_REASON_UT9_aa77e1"
PROTOCOL = "2025-06-18"
STAGES = [("po", "spec"), ("po", "tasks"), ("qa", "tests"), ("qa", "mutation"),
          ("qa", "acceptance"), ("developer", "code"), ("reviewer", "review")]
FILES = {"app/login.py": f"def login():\n    return '{BODY_CANARY}'\n", "app/old.py": "old = 1\n",
         "tests/test_login.py": "def test_x():\n    pass\n", "tasks/t1.md": "# task\n",
         "docs/factory/x/spec.md": "# spec\n", ".env": f"TOKEN={CANARY}\n",
         "conftest.py": "fixture = 1\n"}
KEYS = {"ts", "run_id", "role", "stage", "tool", "arguments", "ok", "code", "truncated",
        "result_bytes", "duration_ms"}
OUTCOME = ("ok", "code", "truncated", "result_bytes", "duration_ms")
ABSOLUTE = re.compile(r"(?<![\w.:/-])/(?:Users|home|tmp|private|var|etc|opt|root)/[^\s\"']*")


def make_project(top):
    top.mkdir(parents=True)
    for rel, text in FILES.items():
        path = top / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return top


def snapshot(top):
    state = {}
    for folder, dirs, files in os.walk(top):
        for name in dirs + files:
            path = Path(folder, name)
            rel = str(path.relative_to(top))
            state[rel] = ("dir",) if path.is_dir() else ("file", path.read_bytes())
    return state


class Server:
    """The server as a CLI starts it: stdio JSON lines, a reader thread so a hang fails fast."""

    def __init__(self, env, cwd, argv=("-m", "orchestrator.role_tools_server")):
        self.proc = subprocess.Popen(
            [sys.executable, *argv], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, cwd=cwd)
        self.lines, self.errors, self.next_id = queue.Queue(), [], 100
        for stream, sink in ((self.proc.stdout, self.lines.put), (self.proc.stderr,
                                                                  self.errors.append)):
            threading.Thread(target=lambda s=stream, k=sink: [k(line) for line in s],
                             daemon=True).start()

    def send_raw(self, text):
        self.proc.stdin.write(text + "\n")
        self.proc.stdin.flush()

    def read(self):
        for _ in range(240):
            try:
                return json.loads(self.lines.get(timeout=0.25))
            except queue.Empty:
                if self.proc.poll() is not None and self.lines.empty():
                    raise AssertionError(f"server exited with {self.proc.returncode}") from None
        raise AssertionError("server gave no answer")

    def rpc(self, method, params=None, **extra):
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": self.next_id, "method": method, **extra}
        if params is not None:
            message["params"] = params
        self.send_raw(json.dumps(message))
        reply = self.read()
        assert reply["id"] == self.next_id
        return reply

    def initialize(self):
        reply = self.rpc("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                        "clientInfo": {"name": "t", "version": "0"}})
        self.send_raw(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        return reply

    def tools(self):
        return self.rpc("tools/list")["result"]["tools"]

    def call(self, name, arguments=None):
        params = {"name": name} if arguments is None else {"name": name, "arguments": arguments}
        result = self.rpc("tools/call", params)["result"]
        envelope = json.loads(result["content"][0]["text"])
        assert result["isError"] is (not envelope["ok"])
        return envelope

    def stop(self):
        self.proc.kill()
        self.proc.wait()
        return "".join(self.errors)


class Env:
    def __init__(self, tmp_path, logs_dir):
        self.project = make_project(tmp_path / "project")
        self.twin = make_project(tmp_path / "twin")  # the direct-dispatch copy
        self.runs = tmp_path / "runs"
        self.logs = logs_dir
        self.run_id = "run-ut9"
        self.servers = []

    @property
    def journal(self):
        return self.runs / self.run_id / "tool-journal.jsonl"

    def records(self):
        return [json.loads(line) for line in self.journal.read_text().splitlines()]

    def environ(self, role, stage, **extra):
        env = dict(os.environ, PYTHONPATH=FAKE_CONTAINER, FACTORY_TOOLS_ROLE=role,
                   FACTORY_TOOLS_STAGE=stage, FACTORY_TOOLS_ROOT=str(self.project),
                   FACTORY_RUN_ID=self.run_id, FACTORY_RUNS_DIR=str(self.runs),
                   FACTORY_LOGS_DIR=str(self.logs), ANTHROPIC_API_KEY=ENV_CANARY,
                   FACTORY_API_TOKEN=ENV_CANARY)
        env.update(extra)
        return {key: value for key, value in env.items() if value is not None}

    def start(self, role, stage, **extra):
        server = Server(self.environ(role, stage, **extra), self.project)
        self.servers.append(server)
        server.initialize()
        return server


@pytest.fixture
def env(tmp_path, logs_dir):
    state = Env(tmp_path, logs_dir)
    yield state
    for server in state.servers:
        server.stop()


def context(root, role, stage):
    runner = (lambda: json.dumps({"passed": 1})) if (role, stage) == ("developer", "code") else None
    return ToolContext(root, deprecations=[], make_tests=runner)


def everything_written(env, stderr=""):
    """All text the server could have leaked into: journal, stdout/stderr, diagnostic logs."""
    parts = [stderr]
    for folder in (env.logs, env.runs):
        for path in folder.rglob("*"):
            if path.is_file() and path.name != "deprecations.jsonl":
                parts.append(path.read_text(errors="replace"))
    return "\n".join(parts)


# --- protocol -----------------------------------------------------------------------------------

def test_initialize_answers_the_protocol_version_and_tools_capability(env):
    server = Server(env.environ("developer", "code"), env.project)
    env.servers.append(server)
    result = server.initialize()["result"]
    assert result["protocolVersion"] == PROTOCOL
    assert "tools" in result["capabilities"]
    assert result["serverInfo"]["name"]


def test_notifications_get_no_answer_and_ping_does_(env):
    server = env.start("reviewer", "review")
    server.send_raw(json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled",
                                "params": {"requestId": 1}}))
    assert server.rpc("ping")["result"] == {}


@pytest.mark.parametrize(("role", "stage"), STAGES)
def test_tools_list_is_exactly_the_stage_toolset(env, role, stage):
    server = env.start(role, stage)
    expected = toolset(role, stage, context(env.twin, role, stage))
    listed = server.tools()
    assert [tool["name"] for tool in listed] == [tool["name"] for tool in expected]
    for tool, schema in zip(listed, expected, strict=True):
        assert tool["description"] == schema["description"]
        assert tool["inputSchema"] == schema["parameters"]


def test_each_stage_lists_only_its_own_tools(env):
    names = {}
    for role, stage in STAGES:
        names[role, stage] = {tool["name"] for tool in env.start(role, stage).tools()}
    assert names["reviewer", "review"] == {"list_project_files", "read_project_file",
                                           "search_project_files"}
    assert "write_project_file" not in names["reviewer", "review"]
    assert "make_tests" in names["developer", "code"]
    assert all("make_tests" not in found for key, found in names.items()
               if key != ("developer", "code"))
    assert "write_project_file" in names["qa", "tests"]


def test_a_tool_of_another_stage_is_not_callable_and_changes_nothing(env):
    server = env.start("reviewer", "review")
    before = snapshot(env.project)
    for name, arguments in (("write_project_file", {"path": "app/x.py", "content": "x = 1\n"}),
                            ("edit_project_file", {"path": "app/old.py", "old_text": "old",
                                                   "new_text": "new"}),
                            ("deprecate_project_file", {"path": "app/old.py", "reason": "r"}),
                            ("make_tests", {})):
        assert server.call(name, arguments) == dispatch(
            "reviewer", "review", ToolContext(env.twin), name, arguments)
        assert server.call(name, arguments)["error"] == {"code": "unknown_tool"}
    assert snapshot(env.project) == before
    assert not (env.project / "app/x.py").exists()


def test_the_model_cannot_pick_the_role_through_the_arguments(env):
    server = env.start("reviewer", "review")
    reply = server.call("read_project_file", {"path": "app/login.py", "offset": 0, "length": 100,
                                              "role": "developer", "stage": "code"})
    assert reply["error"] == {"code": "invalid_arguments"}
    assert server.call("write_project_file", {"path": "a.py", "content": "",
                                              "role": "developer"})["error"] == {
        "code": "unknown_tool"}


# --- parity with the direct dispatch --------------------------------------------------------------

READ = {"path": "app/login.py", "offset": 0, "length": 200}
SCENARIOS = [
    ("developer", "code", "read_project_file", READ),
    ("developer", "code", "read_project_file", {**READ, "path": "tests/test_login.py"}),
    ("developer", "code", "read_project_file", {**READ, "path": ".env"}),
    ("developer", "code", "read_project_file", {**READ, "path": "../project/app/login.py"}),
    ("developer", "code", "read_project_file", {**READ, "path": "app/none.py"}),
    ("developer", "code", "read_project_file", {"path": "app/login.py"}),
    ("developer", "code", "read_project_file", {**READ, "extra": 1}),
    ("developer", "code", "read_project_file", "not an object"),
    ("developer", "code", "list_project_files", {"prefix": "", "offset": 0, "limit": 10}),
    ("developer", "code", "list_project_files", {"prefix": "tests", "offset": 0, "limit": 10}),
    ("developer", "code", "search_project_files",
     {"query": "def login", "prefix": "", "offset": 0, "limit": 5}),
    ("developer", "code", "write_project_file", {"path": "app/new.py", "content": "n = 1\n"}),
    ("developer", "code", "write_project_file", {"path": "tests/test_new.py", "content": "x"}),
    ("developer", "code", "write_project_file", {"path": ".env", "content": "x"}),
    ("developer", "code", "write_project_file", {"path": "app/big.py", "content": "x" * 400_000}),
    ("developer", "code", "edit_project_file",
     {"path": "app/old.py", "old_text": "old = 1", "new_text": "old = 2"}),
    ("developer", "code", "edit_project_file",
     {"path": "app/old.py", "old_text": "absent", "new_text": "x"}),
    ("developer", "code", "edit_project_file",
     {"path": "app/none.py", "old_text": "a", "new_text": "b"}),
    ("developer", "code", "deprecate_project_file", {"path": "app/old.py", "reason": "replaced"}),
    ("developer", "code", "deprecate_project_file", {"path": "app/none.py", "reason": "gone"}),
    ("developer", "code", "deprecate_project_file", {"path": "app/old.py"}),
    ("developer", "code", "bash", {"command": "ls"}),
    ("developer", "code", "make_tests", {"a": 1}),
    ("qa", "tests", "write_project_file", {"path": "tests/test_new.py", "content": "t = 1\n"}),
    ("qa", "tests", "write_project_file", {"path": "app/new.py", "content": "n = 1\n"}),
    ("qa", "tests", "read_project_file", READ),
    ("qa", "tests", "make_tests", {}),
    ("qa", "acceptance", "write_project_file", {"path": "tasks/t2.md", "content": "# t\n"}),
    ("po", "spec", "write_project_file", {"path": "docs/factory/y/spec.md", "content": "# s\n"}),
    ("po", "spec", "write_project_file", {"path": "app/new.py", "content": "n = 1\n"}),
    ("po", "tasks", "read_project_file", {**READ, "path": ".env"}),
    ("reviewer", "review", "read_project_file", READ),
    ("reviewer", "review", "search_project_files",
     {"query": "login", "prefix": "", "offset": 0, "limit": 5}),
    ("reviewer", "review", "write_project_file", {"path": "app/new.py", "content": "n = 1\n"}),
    ("po", "spec", "no_such_tool", {}),
]


@pytest.mark.parametrize(("role", "stage", "name", "arguments"), SCENARIOS)
def test_mcp_and_direct_dispatch_give_the_same_envelope_and_effects(
        env, role, stage, name, arguments):
    direct = dispatch(role, stage, context(env.twin, role, stage), name, arguments)
    server = env.start(role, stage)
    assert server.call(name, arguments) == direct
    assert snapshot(env.project) == snapshot(env.twin)


def test_a_missing_arguments_member_is_an_empty_object(env):
    server = env.start("reviewer", "review")
    ctx = context(env.twin, "reviewer", "review")
    for name in ("read_project_file", "list_project_files", "no_such_tool"):
        assert server.call(name) == dispatch("reviewer", "review", ctx, name, {})


def test_a_sequence_of_calls_keeps_parity_step_by_step(env):
    server = env.start("qa", "tests")
    steps = [("write_project_file", {"path": "tests/test_a.py", "content": "a = 1\n"}),
             ("edit_project_file", {"path": "tests/test_a.py", "old_text": "a = 1",
                                    "new_text": "a = 2"}),
             ("edit_project_file", {"path": "tests/test_a.py", "old_text": "a = 1",
                                    "new_text": "a = 3"}),
             ("read_project_file", {"path": "tests/test_a.py", "offset": 0, "length": 100}),
             ("deprecate_project_file", {"path": "tests/test_a.py", "reason": "obsolete"})]
    ctx = context(env.twin, "qa", "tests")
    for name, arguments in steps:
        assert server.call(name, arguments) == dispatch("qa", "tests", ctx, name, arguments)
        assert snapshot(env.project) == snapshot(env.twin)
    assert (env.project / "tests/test_a.py").read_text() == "a = 2\n"


def test_a_tool_error_is_flagged_but_is_not_a_protocol_error(env):
    reply = env.start("reviewer", "review").rpc(
        "tools/call", {"name": "read_project_file", "arguments": {**READ, "path": ".env"}})
    assert "error" not in reply
    assert reply["result"]["isError"] is True


# --- developer make_tests -------------------------------------------------------------------------

def test_developer_make_tests_runs_the_real_runner_with_the_factory_paths(env, tmp_path):
    project, workspace = make_dirs(tmp_path / "real")
    runs_file = tmp_path / "runs.json"
    server = env.start("developer", "code", FACTORY_TOOLS_ROOT=str(workspace),
                       FACTORY_WORKSPACE=str(workspace), FACTORY_PROJECT=str(project),
                       FACTORY_RUNS_FILE=str(runs_file))
    envelope = server.call("make_tests", {})
    assert envelope["ok"] is True
    assert envelope["data"]["passed"] == 1 and envelope["data"]["failed"] == 1
    assert envelope["data"]["runs_left"] == 4
    assert json.loads(runs_file.read_text()) == {"runs_left": 4}
    assert MARKER not in json.dumps(envelope)
    assert server.call("make_tests", {"x": 1})["error"] == {"code": "invalid_arguments"}
    assert json.loads(runs_file.read_text()) == {"runs_left": 4}  # the refused call cost no run
    assert not (workspace / "tests").exists()


def test_a_failing_runner_gives_internal_error_without_its_text(env, tmp_path):
    server = env.start("developer", "code", FACTORY_WORKSPACE=str(tmp_path / "nowhere"),
                       FACTORY_PROJECT=str(tmp_path / "nowhere"),
                       FACTORY_RUNS_FILE=str(tmp_path / "nowhere" / "runs.json"))
    assert server.call("make_tests", {}) == {
        "ok": False, "data": None, "error": {"code": "internal_error"}, "truncated": False}
    assert "nowhere" not in json.dumps(env.records())


def test_make_tests_journal_record_has_no_report(env, tmp_path):
    project, workspace = make_dirs(tmp_path / "real")
    server = env.start("developer", "code", FACTORY_TOOLS_ROOT=str(workspace),
                       FACTORY_WORKSPACE=str(workspace), FACTORY_PROJECT=str(project),
                       FACTORY_RUNS_FILE=str(tmp_path / "runs.json"))
    server.call("make_tests", {})
    [record] = env.records()
    assert record["tool"] == "make_tests"
    assert "test_bad" not in json.dumps(record) and MARKER not in json.dumps(record)


# --- journal --------------------------------------------------------------------------------------

def test_journal_is_in_the_run_folder_one_record_per_call(env):
    server = env.start("developer", "code")
    server.tools()
    server.rpc("ping")
    assert not env.journal.exists() or env.journal.read_text() == ""
    calls = [("read_project_file", READ), ("read_project_file", {**READ, "path": ".env"}),
             ("bash", {"command": "ls"}), ("make_tests", {"a": 1})]
    for name, arguments in calls:
        server.call(name, arguments)
    records = env.records()
    assert env.journal == env.runs / "run-ut9" / "tool-journal.jsonl"
    assert [record["tool"] for record in records] == [name for name, _ in calls]
    for record in records:  # write-ahead: the outcome is unknown when the record is written
        assert all(record[key] is None for key in OUTCOME)
        assert set(record) == KEYS
        assert record["run_id"] == "run-ut9"
        assert (record["role"], record["stage"]) == ("developer", "code")
        assert isinstance(record["ts"], str) and record["ts"]
    assert not (env.project / ".runs").exists() and not list(env.project.rglob("*journal*"))


def test_journal_appends_across_server_restarts(env):
    env.start("reviewer", "review").call("read_project_file", READ)
    env.start("reviewer", "review").call("read_project_file", READ)
    assert len(env.records()) == 2


def test_journal_default_location_is_the_repo_runs_folder(env, tmp_path):
    expected = ROOT / ".runs" / "ut9-default-run" / "tool-journal.jsonl"
    assert not expected.parent.exists()
    try:
        server = env.start("reviewer", "review", FACTORY_RUNS_DIR=None,
                           FACTORY_RUN_ID="ut9-default-run")
        server.call("read_project_file", READ)
        assert expected.is_file() and len(expected.read_text().splitlines()) == 1
    finally:
        for server in env.servers:
            server.stop()
        if expected.exists():
            expected.unlink()
            expected.parent.rmdir()


def test_journal_keeps_relative_paths_and_sizes_but_no_contents(env):
    server = env.start("developer", "code")
    server.call("read_project_file", READ)
    server.call("write_project_file", {"path": "app/new.py", "content": NEW_CANARY * 3})
    server.call("edit_project_file", {"path": "app/old.py", "old_text": "old = 1",
                                      "new_text": NEW_CANARY})
    server.call("deprecate_project_file", {"path": "app/old.py", "reason": REASON_CANARY})
    server.call("search_project_files", {"query": "def login", "prefix": "app", "offset": 0,
                                         "limit": 5})
    read, write, edit, deprecate, search = env.records()
    assert read["arguments"]["path"] == "app/login.py"
    assert write["arguments"]["path"] == "app/new.py"
    assert edit["arguments"]["path"] == "app/old.py"
    assert deprecate["arguments"]["path"] == "app/old.py"
    assert search["arguments"]["prefix"] == "app"
    for record in (write, edit, deprecate):
        assert not {"content", "old_text", "new_text", "reason"} & set(record["arguments"])
    text = env.journal.read_text()
    for canary in (BODY_CANARY, NEW_CANARY, REASON_CANARY, CANARY, "return 1"):
        assert canary not in text
    assert search["arguments"]["query_chars"] == 9 and "query" not in search["arguments"]
    assert "def login" not in text


def test_journal_logs_only_the_length_of_the_search_text(env):
    server = env.start("developer", "code")
    server.call("search_project_files", {"query": "q" * 200, "prefix": "", "offset": 0,
                                         "limit": 5})
    [record] = env.records()
    assert record["arguments"]["query_chars"] == 200 and "query" not in record["arguments"]
    assert "qqqqq" not in env.journal.read_text()


@pytest.mark.parametrize("path", ["/etc/passwd", "/Users/someone/secret/key.pem",
                                  "../../outside/file.py", "app/\x00x"])
def test_journal_masks_absolute_and_escaping_paths(env, path):
    server = env.start("developer", "code")
    server.call("read_project_file", {"path": path, "offset": 0, "length": 100})
    text = env.journal.read_text()
    assert path not in text and "/etc/passwd" not in text and "someone" not in text
    assert not ABSOLUTE.search(text)


def test_journal_masks_an_absolute_path_inside_the_root_of_a_valid_tool(env):
    server = env.start("developer", "code")
    inside = str(env.project / "app/login.py")
    server.call("read_project_file", {"path": inside, "offset": 0, "length": 100})
    [record] = env.records()
    assert record["tool"] == "read_project_file"
    assert record["arguments"]["path"] == "<masked>"
    text = env.journal.read_text()
    assert str(env.project) not in text and str(env.project.parent) not in text
    assert str(Path.home()) not in text and "login.py" not in text
    assert not ABSOLUTE.search(text)


def test_journal_bounds_a_huge_tool_name_and_a_non_string_one(env):
    server = env.start("reviewer", "review")
    assert server.call("n" * 50_000, {})["error"] == {"code": "unknown_tool"}
    reply = server.rpc("tools/call", {"name": 7, "arguments": {}})
    assert "error" in reply or reply["result"]["isError"] is True
    for record in env.records():
        assert len(json.dumps(record)) < 2000


def test_journal_is_json_lines_with_no_blank_or_partial_lines(env):
    server = env.start("qa", "tests")
    for index in range(5):
        server.call("write_project_file", {"path": f"tests/test_{index}.py", "content": "x\n"})
    lines = env.journal.read_text().split("\n")
    assert lines.pop() == "" and len(lines) == 5
    assert all(json.loads(line)["tool"] == "write_project_file" for line in lines)


# --- confidentiality ------------------------------------------------------------------------------

def test_canaries_stay_out_of_every_output_of_the_server(env):
    server = env.start("developer", "code")
    server.call("read_project_file", {**READ, "path": ".env"})
    server.call("read_project_file", READ)
    server.call("search_project_files", {"query": "TOKEN", "prefix": "", "offset": 0, "limit": 5})
    server.call("list_project_files", {"prefix": "", "offset": 0, "limit": 50})
    server.call("write_project_file", {"path": "app/new.py", "content": NEW_CANARY})
    server.call("deprecate_project_file", {"path": "app/old.py", "reason": REASON_CANARY})
    server.call("bogus", {"token": CANARY})
    stderr = server.stop()
    stdout = "".join(server.lines.queue)
    text = everything_written(env, stderr) + stdout
    for canary in (CANARY, ENV_CANARY, NEW_CANARY, REASON_CANARY):
        assert canary not in text
    assert str(env.project) not in text
    assert ENV_CANARY not in stdout + stderr


def test_the_secret_file_is_never_listed_or_found(env):
    server = env.start("developer", "code")
    listed = server.call("list_project_files", {"prefix": "", "offset": 0, "limit": 50})
    assert ".env" not in listed["data"]["paths"]
    found = server.call("search_project_files",
                        {"query": CANARY, "prefix": "", "offset": 0, "limit": 5})
    assert found["data"]["matches"] == []


def test_journal_lines_are_not_copied_into_the_diagnostic_logs(env, logs_dir):
    server = env.start("developer", "code")
    server.call("read_project_file", READ)
    server.call("write_project_file", {"path": "app/new.py", "content": NEW_CANARY})
    server.stop()
    for path in logs_dir.rglob("*"):
        if path.is_file():
            text = path.read_text()
            assert "tool-journal" not in text and "app/new.py" not in text
            assert NEW_CANARY not in text and BODY_CANARY not in text
            assert "read_project_file" not in text and "write_project_file" not in text
    assert env.journal.exists()


def test_a_failing_tool_call_logs_no_traceback_text_of_arguments(env, logs_dir):
    server = env.start("developer", "code")
    server.call("write_project_file", {"path": 5, "content": NEW_CANARY})
    stderr = server.stop()
    assert NEW_CANARY not in everything_written(env, stderr)


def test_the_journal_cannot_be_reached_by_the_roles_tools(env):
    server = env.start("developer", "code")
    server.call("read_project_file", READ)
    for role_root_path in (f"../runs/{env.run_id}/tool-journal.jsonl", ".runs/run-ut9/x"):
        reply = server.call("read_project_file", {"path": role_root_path, "offset": 0,
                                                  "length": 100})
        assert reply["ok"] is False


# --- robustness -----------------------------------------------------------------------------------

def test_malformed_json_gets_a_parse_error_and_the_server_lives(env):
    server = env.start("reviewer", "review")
    for line in ("{not json", "", '{"jsonrpc": "2.0", "id": 1, "method":', "\x00\x01"):
        server.send_raw(line)
        if line.strip():
            reply = server.read()
            assert reply["error"]["code"] in (-32700, -32600) and reply["id"] is None
    assert server.call("read_project_file", READ)["ok"] is True


@pytest.mark.parametrize("message", ["[]", "[1, 2]", "7", '"text"', "null", "{}",
                                     '{"jsonrpc": "2.0", "id": 5}',
                                     '{"jsonrpc": "1.0", "id": 5, "method": "ping"}',
                                     '{"jsonrpc": "2.0", "id": 5, "method": 3}'])
def test_a_request_of_the_wrong_shape_is_an_invalid_request(env, message):
    server = env.start("reviewer", "review")
    server.send_raw(message)
    reply = server.read()
    assert reply["error"]["code"] == -32600
    assert server.call("read_project_file", READ)["ok"] is True


def test_an_unknown_method_is_method_not_found_with_the_request_id(env):
    server = env.start("reviewer", "review")
    reply = server.rpc("tools/execute")
    assert reply["error"]["code"] == -32601 and "result" not in reply
    assert server.rpc("resources/subscribe")["error"]["code"] == -32601
    assert server.call("read_project_file", READ)["ok"] is True


@pytest.mark.parametrize("params", [None, [], "x", {}, {"name": None}, {"name": ["a"]},
                                    {"name": "read_project_file", "arguments": [1]}])
def test_bad_tools_call_params_do_not_crash_and_run_nothing(env, params):
    server = env.start("developer", "code")
    before = snapshot(env.project)
    reply = server.rpc("tools/call", params)
    assert "error" in reply or reply["result"]["isError"] is True
    assert snapshot(env.project) == before
    assert server.call("read_project_file", READ)["ok"] is True


def test_a_huge_argument_is_refused_like_the_direct_call(env):
    server = env.start("developer", "code")
    arguments = {"path": "app/big.py", "content": "x" * 3_000_000}
    direct = dispatch("developer", "code", context(env.twin, "developer", "code"),
                      "write_project_file", arguments)
    assert direct["error"] == {"code": "tool_limit"}
    assert server.call("write_project_file", arguments) == direct
    assert not (env.project / "app/big.py").exists()


def test_an_oversized_json_line_does_not_kill_the_server(env):
    server = env.start("developer", "code")
    server.send_raw(json.dumps({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {
        "name": "read_project_file", "arguments": {"path": "a" * 6_000_000, "offset": 0,
                                                   "length": 10}}}))
    reply = server.read()
    assert "error" in reply or reply["result"]["isError"] is True
    assert server.call("read_project_file", READ)["ok"] is True
    assert server.proc.poll() is None


def test_deeply_nested_json_does_not_kill_the_server(env):
    server = env.start("developer", "code")
    server.send_raw('{"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": '
                    + "[" * 100_000 + "]" * 100_000 + "}")
    reply = server.read()
    assert "error" in reply or reply["result"]["isError"] is True
    assert server.call("read_project_file", READ)["ok"] is True


def test_closing_stdin_ends_the_server_cleanly(env):
    server = env.start("reviewer", "review")
    server.call("read_project_file", READ)
    server.proc.stdin.close()
    assert server.proc.wait(timeout=30) == 0


def test_stdout_carries_only_protocol_lines(env):
    server = env.start("developer", "code")
    server.call("read_project_file", READ)
    server.send_raw("{broken")
    server.read()
    server.stop()
    for line in list(server.lines.queue):
        assert json.loads(line)["jsonrpc"] == "2.0"


# --- launch parameters ----------------------------------------------------------------------------

@pytest.mark.parametrize("override", [
    {"FACTORY_TOOLS_ROLE": None}, {"FACTORY_TOOLS_STAGE": None}, {"FACTORY_TOOLS_ROOT": None},
    {"FACTORY_RUN_ID": None}, {"FACTORY_TOOLS_ROLE": "ops"}, {"FACTORY_TOOLS_STAGE": "deploy"},
    {"FACTORY_TOOLS_ROLE": "developer", "FACTORY_TOOLS_STAGE": "review"},
    {"FACTORY_TOOLS_ROLE": "reviewer", "FACTORY_TOOLS_STAGE": "code"},
    {"FACTORY_TOOLS_ROLE": "", "FACTORY_TOOLS_STAGE": ""},
    {"FACTORY_TOOLS_ROOT": "/nonexistent/ut9/root"},
    {"FACTORY_RUN_ID": "../escape"}, {"FACTORY_RUN_ID": "a/b"}, {"FACTORY_RUN_ID": ".."},
    {"FACTORY_RUN_ID": ""}])
def test_a_bad_launch_exits_non_zero_before_serving(env, override):
    environ = env.environ("developer", "code")
    environ.update({key: value for key, value in override.items() if value is not None})
    for key, value in override.items():
        if value is None:
            environ.pop(key)
    proc = subprocess.run([sys.executable, "-m", "orchestrator.role_tools_server"], input="",
                          capture_output=True, text=True, env=environ, cwd=env.project,
                          timeout=60)
    assert proc.returncode != 0
    assert proc.stdout == ""
    assert "No module named" not in proc.stderr
    assert CANARY not in proc.stderr and ENV_CANARY not in proc.stderr
    assert not (env.runs.parent / "escape").exists()


def test_the_server_works_from_a_project_with_its_own_layer_folders(env):
    for name in ("domain", "application", "infrastructure"):
        (env.project / name).mkdir()
        (env.project / name / "__init__.py").write_text("raise SystemExit(99)\n")
    server = env.start("reviewer", "review", PYTHONPATH=FAKE_CONTAINER + os.pathsep + str(ROOT))
    assert server.call("list_project_files", {"prefix": "app", "offset": 0, "limit": 5})["ok"]


# --- architecture ---------------------------------------------------------------------------------

def test_the_transport_calls_the_shared_dispatch_and_has_no_permission_rules():
    source = (ROOT / "orchestrator" / "role_tools_server.py").read_text()
    for part in sorted((ROOT / "infrastructure" / "llm").glob("*mcp*.py")):
        source += part.read_text()
    assert "dispatch(" in source and "toolset(" in source
    for forbidden in ("is_protected", "is_test_path", "stage_allows", "forbidden_path", "READS",
                      "WRITES"):
        assert forbidden not in source
    assert "shell=True" not in source and "eval(" not in source
