"""AM-16: `python -m orchestrator diagnose`, its input, budget and exit codes. Offline only.

Assumed CLI:

    diagnose [--max-total-tokens N] <project> (--error-file <path> | --diff-file <path>)
    mcp-server <project> <run-id>      # hidden; env FACTORY_PROJECT, _WORKSPACE, _RUNS_FILE, ...

stdout of `diagnose` is one JSON object: stop_reason, steps, total_tokens (int or "unknown"),
run (the absolute run folder) and, at awaiting_approval, pending_call {name, arguments}.
Exit 0 completed/awaiting_approval, 1 limits and loop, 2 usage, 3 usage_unavailable, 4 technical.

Seams (no new ones in production): `ClaudeStepAdapter`, `McpToolExecutorAdapter`, `AgentRunner`
and `UsageJournal` are replaced by subclasses or fakes, both in their own modules and in
`orchestrator.__main__`, so either import style works.
"""

import json
import os
import signal
from pathlib import Path

import pytest
from fake_claude_process import FakeClock, FakeProcess, calls_text, final_text, result_event

from application import agent_runner
from domain.agent import ToolResult, ToolSpec
from infrastructure.agent import claude_step, usage_journal
from infrastructure.mcp import client_adapter
from orchestrator import __main__ as cli

MAX_INPUT = 64 * 1024
SECRET = "sk-test-SECRET-server-text"
STEP_TOKENS = 14  # result_event's default modelUsage: 10 in, 4 out
SEARCH = ToolSpec("search_code_and_adr", "Search", {"type": "object"}, True, False, True)


def patch_everywhere(monkeypatch, module, name, replacement):
    monkeypatch.setattr(module, name, replacement)
    monkeypatch.setattr(cli, name, replacement, raising=False)


def answer(text, **event):
    return FakeProcess(result_event(text, **event))


def call(call_id, name="search_code_and_adr", **arguments):
    return calls_text({"id": call_id, "name": name, "arguments": arguments})


class Claude:
    """A process factory in place of `claude`: one turn per launch, the last one repeats.

    A turn is callable(messages) -> FakeProcess or the reply text.
    """

    def __init__(self, monkeypatch):
        self.turns = [lambda messages: final_text()]
        self.prompts = []
        self.journals = []
        self.runners = []
        claude = self

        class Adapter(claude_step.ClaudeStepAdapter):
            def __init__(self, *args, **kwargs):
                kwargs["process_factory"] = claude.spawn
                super().__init__(**kwargs)

        class Journal(usage_journal.UsageJournal):
            def __init__(self, path):
                claude.journals.append(Path(path))
                super().__init__(path)

        class Runner(agent_runner.AgentRunner):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                claude.runners.append(self)

        patch_everywhere(monkeypatch, claude_step, "ClaudeStepAdapter", Adapter)
        patch_everywhere(monkeypatch, usage_journal, "UsageJournal", Journal)
        patch_everywhere(monkeypatch, agent_runner, "AgentRunner", Runner)

    def spawn(self, argv, *, cwd, env):
        prompt = json.loads(argv[argv.index("-p") + 1])
        self.prompts.append(prompt)
        turn = self.turns[min(len(self.prompts), len(self.turns)) - 1]
        reply = turn(prompt["messages"])
        process = reply if isinstance(reply, FakeProcess) else answer(reply)
        process.clock, process.log = FakeClock(), []
        return process


class Tools:
    """In place of the MCP adapter; `fail` maps enter/list/execute to (call number, error)."""

    def __init__(self, monkeypatch):
        self.fail = {}
        self.counts = {}
        self.created = []
        self.closed = 0
        tools = self

        class Adapter:
            def __init__(self, argv, **kwargs):
                tools.created.append((argv, kwargs))

            def __enter__(self):
                tools.step("enter")
                return self

            def __exit__(self, *exc_info):
                tools.closed += 1

            def list_tools(self):
                tools.step("list")
                return [SEARCH]

            def execute(self, name, arguments):
                tools.step("execute")
                return ToolResult(True, {"chunks": []})

        patch_everywhere(monkeypatch, client_adapter, "McpToolExecutorAdapter", Adapter)

    def step(self, name):
        self.counts[name] = self.counts.get(name, 0) + 1
        number, error = self.fail.get(name, (0, None))
        if self.counts[name] == number:
            raise error


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.delenv("FACTORY_RUN_ID", raising=False)
    return tmp_path / "runs"


@pytest.fixture
def project(tmp_path, runs):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "a.py").write_text("def parse_config(path):\n    pass\n", encoding="utf-8")
    return folder


@pytest.fixture
def error_file(tmp_path):
    path = tmp_path / "ci.log"
    path.write_text("AssertionError in parse_config\n", encoding="utf-8")
    return path


@pytest.fixture
def claude(monkeypatch):
    return Claude(monkeypatch)


@pytest.fixture
def tools(monkeypatch):
    return Tools(monkeypatch)


def diagnose(project, error_file, *options):
    return cli.main(["diagnose", *options, str(project), "--error-file", str(error_file)])


def summary_of(capsys, runs):
    out, err = capsys.readouterr()
    assert "Traceback" not in out + err and SECRET not in out + err
    summary = json.loads(out)
    run = Path(summary["run"])
    assert run.parent == runs and run.is_dir()
    return summary


# ---- usage errors --------------------------------------------------------------------------

BAD_ARGUMENTS = [
    [],
    ["P"],
    ["P", "--error-file"],
    ["--error-file", "F"],
    ["P", "F"],
    ["P", "--log-file", "F"],
    ["P", "--error-file", "F", "--diff-file", "F"],
    ["P", "--error-file", "F", "--error-file", "F"],
    ["P", "--error-file", "F", "extra"],
    ["--max-total-tokens"],
    ["--max-total-tokens", "0", "P", "--error-file", "F"],
    ["--max-total-tokens", "-1", "P", "--error-file", "F"],
    ["--max-total-tokens", "1.5", "P", "--error-file", "F"],
    ["--max-total-tokens", "many", "P", "--error-file", "F"],
    ["--max-total-tokens", "5", "--max-total-tokens", "6", "P", "--error-file", "F"],
    ["--provider", "codex", "P", "--error-file", "F"],
    ["", "--error-file", "F"],
    ["MISSING", "--error-file", "F"],
    ["F", "--error-file", "F"],
    ["--max-total-tokens", "9" * 5000, "P", "--error-file", "F"],
    ["p" * 300, "--error-file", "F"],
    ["P", "--error-file", "f" * 300],
    ["LOCKED", "--error-file", "F"],  # a project under an unreadable directory
]


def assert_refused(code, capsys, runs, claude, tools):
    out, err = capsys.readouterr()
    assert code == 2
    assert out == "" and "diagnose" in err and cli.USAGE in err and "Traceback" not in err
    assert not runs.exists()
    assert claude.prompts == [] and tools.created == []
    assert "FACTORY_RUN_ID" not in os.environ


@pytest.mark.parametrize("args", BAD_ARGUMENTS)
def test_diagnose_usage_errors_exit_2_before_run(
        args, tmp_path, project, error_file, runs, claude, tools, capsys):
    locked = tmp_path / "locked"
    (locked / "project").mkdir(parents=True)
    words = {"P": str(project), "F": str(error_file), "MISSING": str(tmp_path / "missing"),
             "LOCKED": str(locked / "project")}
    locked.chmod(0)
    try:
        code = cli.main(["diagnose", *[words.get(word, word) for word in args]])
    finally:
        locked.chmod(0o700)
    assert_refused(code, capsys, runs, claude, tools)


@pytest.mark.parametrize("flag", ["--error-file", "--diff-file"])
@pytest.mark.parametrize(
    "kind", ["missing", "folder", "fifo", "empty", "blank", "not_utf8", "too_large"])
def test_diagnose_bad_input_file_exits_2_before_run(
        flag, kind, tmp_path, project, runs, claude, tools, capsys):
    path = tmp_path / "input"
    if kind == "folder":
        path.mkdir()
    elif kind == "fifo":
        os.mkfifo(path)
    elif kind != "missing":
        path.write_bytes({"empty": b"", "blank": b" \n\t\n", "not_utf8": b"\xff\xfe bad",
                          "too_large": b"x" * (MAX_INPUT + 1)}[kind])

    def hung(*_):
        raise AssertionError("reading the input file hangs")

    old = signal.signal(signal.SIGALRM, hung)
    signal.alarm(10)
    try:
        code = cli.main(["diagnose", str(project), flag, str(path)])
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
    assert_refused(code, capsys, runs, claude, tools)


@pytest.mark.parametrize("flag", ["--error-file", "--diff-file"])
def test_input_of_exactly_the_limit_reaches_the_model_as_data(
        flag, tmp_path, project, runs, claude, tools, capsys):
    text = "-" + "x" * (MAX_INPUT - len("-TAIL-MARK")) + "TAIL-MARK"
    path = tmp_path / "input"
    path.write_text(text, encoding="utf-8")
    assert cli.main(["diagnose", str(project), flag, str(path)]) == 0
    [prompt] = claude.prompts
    [message] = prompt["messages"]
    assert message["role"] == "user" and text in message["content"]
    assert summary_of(capsys, runs)["stop_reason"] == "completed"


def test_usage_names_the_command_and_its_exit_codes():
    for word in ("diagnose", "--max-total-tokens", "--error-file", "--diff-file"):
        assert word in cli.USAGE
    text = cli.USAGE.lower()
    assert "exit" in text
    assert all(code in text for code in "01234")


# ---- limits --------------------------------------------------------------------------------

def test_default_budget_is_300000(project, error_file, runs, claude, tools):
    assert diagnose(project, error_file) == 0
    [runner] = claude.runners
    assert runner._max_total_tokens == 300_000
    assert runner._max_steps == 50


@pytest.mark.parametrize("limit", [123, 5_000_000])
def test_max_total_tokens_override_reaches_runner(
        limit, project, error_file, runs, claude, tools):
    assert diagnose(project, error_file, "--max-total-tokens", str(limit)) == 0
    [runner] = claude.runners
    assert runner._max_total_tokens == limit


# ---- exit codes ----------------------------------------------------------------------------

def test_completed_exits_zero_with_a_summary(project, error_file, runs, claude, tools, capsys):
    assert diagnose(project, error_file) == 0
    summary = summary_of(capsys, runs)
    assert (summary["stop_reason"], summary["steps"], summary["total_tokens"]) == (
        "completed", 0, STEP_TOKENS)
    assert "pending_call" not in summary
    assert tools.closed == 1


def test_awaiting_approval_exits_zero(project, error_file, runs, claude, monkeypatch, capsys):
    save = ToolSpec("save_patch_proposal", "Save", {"type": "object"}, False, True, False)
    executed = []

    class Adapter:
        def __init__(self, argv, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            pass

        def list_tools(self):
            return [save]

        def execute(self, name, arguments):
            executed.append(name)

    patch_everywhere(monkeypatch, client_adapter, "McpToolExecutorAdapter", Adapter)
    text = "# Fix \x1b[31m\n"
    claude.turns = [lambda messages: call("c1", "save_patch_proposal", content_markdown=text)]
    assert diagnose(project, error_file) == 0
    out = capsys.readouterr().out
    assert "\x1b" not in out  # model text cannot drive the terminal
    summary = json.loads(out)
    assert summary["stop_reason"] == "awaiting_approval"
    assert summary["pending_call"]["name"] == "save_patch_proposal"
    assert summary["pending_call"]["arguments"] == {"content_markdown": text}
    assert executed == [] and len(claude.prompts) == 1
    assert not (Path(summary["run"]) / "patch-proposal.md").exists()


@pytest.mark.parametrize("reason, steps, turns, options", [
    ("budget_exceeded", 0, [lambda m: final_text()], ["--max-total-tokens", "5"]),
    ("loop_detected", 2, [lambda m: call("c", query="same")], []),
    ("max_steps_reached", 50, [lambda m: call("c", query=str(len(m)))], []),
])
def test_budget_loop_and_max_steps_exit_1(
        reason, steps, turns, options, project, error_file, runs, claude, tools, capsys):
    claude.turns = turns
    assert diagnose(project, error_file, *options) == 1
    summary = summary_of(capsys, runs)
    assert (summary["stop_reason"], summary["steps"]) == (reason, steps)
    assert summary["total_tokens"] == STEP_TOKENS * len(claude.prompts)


def test_usage_unavailable_exits_3_without_second_model_call(
        project, error_file, runs, claude, tools, capsys):
    claude.turns = [lambda m: answer(call("c1", query="x"), model_usage=None)]
    assert diagnose(project, error_file) == 3
    summary = summary_of(capsys, runs)
    assert (summary["stop_reason"], summary["total_tokens"]) == ("usage_unavailable", "unknown")
    assert len(claude.prompts) == 1
    assert "execute" not in tools.counts and tools.closed == 1


def test_a_failed_model_call_exits_4_with_the_known_spend(
        project, error_file, runs, claude, tools, capsys):
    claude.turns = [lambda m: answer(SECRET, subtype="error_during_execution", is_error=True)]
    assert diagnose(project, error_file) == 4
    summary = summary_of(capsys, runs)
    assert (summary["stop_reason"], summary["steps"], summary["total_tokens"]) == (
        "cli_error", 0, STEP_TOKENS)
    assert len(claude.prompts) == 1 and tools.closed == 1


@pytest.mark.parametrize("where, number, error, reason", [
    ("enter", 1, client_adapter.McpToolError("tool_session_failed"), "tool_session_failed"),
    ("list", 1, client_adapter.McpToolError("tool_metadata_invalid"), "tool_metadata_invalid"),
    ("list", 2, client_adapter.McpToolError("tool_timeout"), "tool_timeout"),
    ("execute", 1, RuntimeError(SECRET), "internal_error"),
    ("list", 2, ValueError(SECRET), "internal_error"),
])
def test_tool_failures_exit_4_with_a_summary(
        where, number, error, reason, project, error_file, runs, claude, tools, capsys, logs_dir):
    tools.fail[where] = (number, error)
    claude.turns = [lambda m: call("c1", query="x"), lambda m: final_text()]
    assert diagnose(project, error_file) == 4
    summary = summary_of(capsys, runs)
    assert summary["stop_reason"] == reason
    spent = STEP_TOKENS * len(claude.prompts)
    assert summary["total_tokens"] in (spent, "unknown")
    assert summary["steps"] in (0, 1, "unknown")
    assert tools.closed == (0 if where == "enter" else 1)
    assert all(SECRET not in path.read_text() for path in logs_dir.iterdir())
    assert "FACTORY_RUN_ID" not in os.environ


@pytest.mark.parametrize("outer", [None, "outer-run"])
def test_factory_run_id_is_restored(
        outer, project, error_file, runs, claude, tools, monkeypatch):
    if outer:
        monkeypatch.setenv("FACTORY_RUN_ID", outer)
    assert diagnose(project, error_file) == 0
    assert os.environ.get("FACTORY_RUN_ID") == outer


# ---- the run folder ------------------------------------------------------------------------

def test_run_artifacts_live_inside_runs_dir_run_id(
        project, error_file, runs, claude, tools, capsys):
    source = sorted(project.rglob("*"))
    seen = []
    for _ in range(2):
        claude.prompts.clear()
        claude.turns = [lambda m: call("c1", query="x"), lambda m: final_text()]
        assert diagnose(project, error_file) == 0
        run = Path(summary_of(capsys, runs)["run"])
        rows = [json.loads(line) for line in (run / "usage.jsonl").read_text().splitlines()]
        assert [row["invocation_id"] for row in rows] == [1, 2]
        assert run.stat().st_mode & 0o777 == 0o700
        seen.append(run)
    assert seen[0] != seen[1]
    assert claude.journals == [run / "usage.jsonl" for run in seen]  # one writer per run
    assert sorted(project.rglob("*")) == source


@pytest.mark.parametrize("layout", ["inside", "is_the_project", "link_into_the_project"])
def test_runs_dir_inside_the_project_is_refused_before_any_call(
        layout, tmp_path, project, error_file, claude, tools, monkeypatch, capsys):
    if layout == "inside":
        runs = project / ".runs"
    elif layout == "is_the_project":
        runs = project
    else:
        (project / "store").mkdir()
        runs = tmp_path / "link"
        runs.symlink_to(project / "store")
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(runs))
    before = sorted(project.rglob("*"))
    assert diagnose(project, error_file) == 2
    out, err = capsys.readouterr()
    assert out == "" and "FACTORY_RUNS_DIR" in err and "Traceback" not in err
    assert claude.prompts == [] and tools.created == []
    assert sorted(project.rglob("*")) == before


# ---- the project's provider policy ---------------------------------------------------------

POLICY = "[tool.factory.llm]\n"
GATEWAY = "https://gateway.example/anthropic"


@pytest.mark.parametrize("pyproject, override", [
    (POLICY + 'providers = ["codex"]\n', None),
    (POLICY + "providers = []\n", None),
    (POLICY, None),
    (POLICY + 'providers = "claude"\n', None),
    ('[tool.factory]\nllm = "claude"\n', None),
    ("[tool.factory.llm\n", None),
    (b"\xff\xfe", None),
    (None, None),  # pyproject.toml is a folder
    (POLICY + 'providers = ["claude"]\n', GATEWAY),
    (POLICY + 'providers = ["claude"]\nendpoints = ["https://other.example"]\n', GATEWAY),
])
def test_a_project_policy_that_forbids_claude_is_refused_before_any_call(
        pyproject, override, project, error_file, runs, claude, tools, monkeypatch, capsys):
    path = project / "pyproject.toml"
    if pyproject is None:
        path.mkdir()
    else:
        path.write_bytes(pyproject.encode() if isinstance(pyproject, str) else pyproject)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    if override:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", override)
    assert diagnose(project, error_file) == 2
    out, err = capsys.readouterr()
    assert out == "" and "policy" in err and "Traceback" not in err
    assert not runs.exists()
    assert claude.prompts == [] and claude.journals == [] and tools.created == []
    assert "FACTORY_RUN_ID" not in os.environ


@pytest.mark.parametrize("pyproject, override", [
    ('[project]\nname = "target"\n', None),
    ('[project]\nname = "target"\n', GATEWAY),  # no declared policy: endpoints are not checked
    (POLICY + 'providers = ["claude"]\n', None),
    (POLICY + 'providers = ["codex", "claude"]\n', None),
    (POLICY + f'providers = ["claude"]\nendpoints = ["{GATEWAY}"]\n', GATEWAY),
])
def test_a_project_policy_that_allows_claude_runs(
        pyproject, override, project, error_file, runs, claude, tools, monkeypatch, capsys):
    (project / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    if override:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", override)
    assert diagnose(project, error_file) == 0
    assert summary_of(capsys, runs)["stop_reason"] == "completed"
    assert len(claude.prompts) == 1
