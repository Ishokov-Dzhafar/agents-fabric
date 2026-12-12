"""UT-10 (track A): the Claude launch of every role goes through the shared `box` MCP server.

Assumed interface (checked through `ClaudeAgent().launch`, `claude.run` patched):

- argv: `claude -p <prompt> --restricted --tools "" --strict-mcp-config --mcp-config
  <run_dir>/mcp.json --disable-slash-commands --permission-mode dontAsk --settings
  <run_dir>/role-settings.json --append-system-prompt-file ... --output-format ...
  --no-session-persistence [--model M] --allowedTools mcp__box__<tool>,...`; never `--bare`.
  `--allowedTools` names exactly the tools of `role_tools.toolset(role, stage, ctx)`.
- mcp.json: one server `box`, `sys.executable -P -m orchestrator.role_tools_server`; the role,
  stage, root, run id and runs dir are in its env; only the Developer's env has the make_tests
  paths. FACTORY_RUN_ID is the process's own when valid, else a fresh valid id.
- `run(..., env=...)` carries DISABLE_TELEMETRY=1 on top of the process environment.
  (`infrastructure.process.run` takes no env today: the implementer must add it.)
"""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from infrastructure.llm import claude, role_tools
from infrastructure.llm.claude import ClaudeAgent
from infrastructure.llm.role_tools import ToolContext
from infrastructure.paths import REPO_ROOT

RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
PAIRS = [("po", "spec"), ("po", "tasks"), ("qa", "tests"), ("qa", "mutation"),
         ("qa", "acceptance"), ("developer", "code"), ("reviewer", "review")]
NATIVE = {"Read", "Edit", "Write", "Glob", "Grep", "Bash", "WebFetch"}
BASE_ENV = {"FACTORY_TOOLS_ROLE", "FACTORY_TOOLS_STAGE", "FACTORY_TOOLS_ROOT", "FACTORY_RUN_ID",
            "FACTORY_RUNS_DIR", "PYTHONPATH", "FACTORY_LOGS_DIR"}  # the server logs to files
MAKE_TESTS_ENV = {"FACTORY_WORKSPACE", "FACTORY_PROJECT", "FACTORY_RUNS_FILE",
                  "FACTORY_MAX_RUNS"}


def reply(result="{}"):
    return json.dumps({"is_error": False, "subtype": "success", "result": result,
                       "usage": {"input_tokens": 3, "output_tokens": 4}})


@pytest.fixture
def launched(tmp_path, monkeypatch):
    seen = {}

    def fake_run(cmd, cwd=None, check=True, timeout=None, env=None):
        seen.update(cmd=cmd, cwd=cwd, check=check, timeout=timeout, env=env)
        return SimpleNamespace(returncode=0, stdout=reply(), stderr="")
    monkeypatch.setattr(claude, "run", fake_run)
    monkeypatch.delenv("FACTORY_MODEL", raising=False)
    monkeypatch.delenv("FACTORY_RUN_ID", raising=False)
    monkeypatch.delenv("FACTORY_RUNS_DIR", raising=False)
    (tmp_path / "project").mkdir()

    def go(role, stage, **kw):
        run_dir = tmp_path / f"run-{role}-{stage}"
        run_dir.mkdir(exist_ok=True)
        project = tmp_path / "project"
        cwd = tmp_path / "ws" if role == "developer" else project
        cwd.mkdir(exist_ok=True)
        ClaudeAgent().launch(role, "go", "CONTEXT", run_dir, cwd, str(project), stage=stage, **kw)
        return SimpleNamespace(cmd=seen["cmd"], run_dir=run_dir, cwd=cwd, project=project,
                               seen=dict(seen))
    return go


def arg(cmd, flag):
    return cmd[cmd.index(flag) + 1]


def box(launch):
    return json.loads((launch.run_dir / "mcp.json").read_text())["mcpServers"]["box"]


def expected_tools(role, stage, root):
    developer = (role, stage) == ("developer", "code")
    context = ToolContext(root=root, deprecations=[],
                          make_tests=(lambda: "{}") if developer else None)
    return {f"mcp__box__{tool['name']}" for tool in role_tools.toolset(role, stage, context)}


@pytest.mark.parametrize("role,stage", PAIRS)
def test_native_tools_are_closed_and_the_shared_ones_are_allowed(launched, role, stage):
    launch = launched(role, stage)
    cmd = launch.cmd
    assert cmd[:3] == ["claude", "-p", "go"]
    assert arg(cmd, "--tools") == ""
    assert "--bare" not in cmd
    for flag in ("--restricted", "--strict-mcp-config", "--disable-slash-commands",
                 "--no-session-persistence", "--allowedTools"):
        assert cmd.count(flag) == 1, flag
    assert arg(cmd, "--permission-mode") == "dontAsk"
    assert arg(cmd, "--mcp-config") == str(launch.run_dir / "mcp.json")
    assert arg(cmd, "--settings") == str(launch.run_dir / "role-settings.json")
    assert arg(cmd, "--append-system-prompt-file") == str(launch.run_dir / "context.md")
    assert arg(cmd, "--output-format") == "json"
    allowed = arg(cmd, "--allowedTools").split(",")
    assert len(allowed) == len(set(allowed))
    assert set(allowed) == expected_tools(role, stage, launch.cwd)
    assert not NATIVE & set(allowed) and not NATIVE & set(arg(cmd, "--tools").split(","))


def test_only_the_developer_has_make_tests(launched):
    for role, stage in PAIRS:
        allowed = arg(launched(role, stage).cmd, "--allowedTools").split(",")
        assert ("mcp__box__make_tests" in allowed) == (role == "developer"), role


def test_writing_roles_may_deprecate_and_the_reviewer_may_not(launched):
    for role, stage in PAIRS:
        allowed = arg(launched(role, stage).cmd, "--allowedTools").split(",")
        assert ("mcp__box__deprecate_project_file" in allowed) == (role != "reviewer"), role
        assert ("mcp__box__write_project_file" in allowed) == (role != "reviewer"), role
        assert "mcp__box__read_project_file" in allowed, role


def test_the_model_and_the_stream_format_are_passed_on(launched, monkeypatch):
    monkeypatch.setenv("FACTORY_MODEL", "haiku")
    cmd = launched("po", "spec", output_format="stream-json").cmd
    assert arg(cmd, "--model") == "haiku"
    assert arg(cmd, "--output-format") == "stream-json"
    assert "--verbose" in cmd
    monkeypatch.delenv("FACTORY_MODEL")
    assert "--model" not in launched("qa", "tests").cmd


def test_role_settings_are_copied_into_the_run_folder(launched):
    launch = launched("qa", "tests")
    assert (launch.run_dir / "role-settings.json").read_text() == (
        REPO_ROOT / "config" / "role-settings.json").read_text()
    assert sorted(p.name for p in launch.run_dir.glob("*settings*")) == ["role-settings.json"]
    assert (launch.run_dir / "context.md").read_text() == "CONTEXT"


@pytest.mark.parametrize("role,stage", PAIRS)
def test_one_shared_box_server(launched, role, stage):
    launch = launched(role, stage)
    config = json.loads((launch.run_dir / "mcp.json").read_text())
    assert list(config) == ["mcpServers"] and list(config["mcpServers"]) == ["box"]
    server = box(launch)
    assert server["command"] == sys.executable
    assert server["args"] == ["-P", "-m", "orchestrator.role_tools_server"]  # -P: UT-9 design note
    env = server["env"]
    assert env["FACTORY_TOOLS_ROLE"] == role and env["FACTORY_TOOLS_STAGE"] == stage
    assert env["FACTORY_TOOLS_ROOT"] == str(launch.cwd)
    assert env["PYTHONPATH"] == str(REPO_ROOT)
    assert RUN_ID.fullmatch(env["FACTORY_RUN_ID"])
    assert Path(env["FACTORY_RUNS_DIR"]).is_absolute()


def test_only_the_developer_env_has_the_make_tests_variables(launched, logs_dir):
    for role, stage in PAIRS:
        env = box(launched(role, stage))["env"]
        assert set(env) == (BASE_ENV | MAKE_TESTS_ENV if role == "developer" else BASE_ENV), role
    launch = launched("developer", "code")
    env = box(launch)["env"]
    assert env["FACTORY_TOOLS_ROOT"] == env["FACTORY_WORKSPACE"] == str(launch.cwd)
    assert env["FACTORY_PROJECT"] == str(launch.project)
    assert env["FACTORY_RUNS_FILE"] == str(launch.run_dir / "runs.json")
    assert env["FACTORY_MAX_RUNS"] == "5"
    assert env["FACTORY_LOGS_DIR"] == str(logs_dir.resolve())


def test_the_run_id_of_the_process_is_kept_when_valid(launched, monkeypatch):
    monkeypatch.setenv("FACTORY_RUN_ID", "a1b2c3d4")
    assert box(launched("po", "spec"))["env"]["FACTORY_RUN_ID"] == "a1b2c3d4"


@pytest.mark.parametrize("bad", ["", "../x", "a/b", "-x", ".x", "a b", "x" * 129, "abc\n",
                                 "id;rm", "äbc"])
def test_a_bad_run_id_is_replaced_by_a_fresh_valid_one(launched, monkeypatch, bad):
    monkeypatch.setenv("FACTORY_RUN_ID", bad)
    value = box(launched("qa", "tests"))["env"]["FACTORY_RUN_ID"]
    assert RUN_ID.fullmatch(value) and value != bad


def test_a_missing_run_id_is_generated(launched):
    assert RUN_ID.fullmatch(box(launched("reviewer", "review"))["env"]["FACTORY_RUN_ID"])


def test_the_runs_dir_is_the_absolute_environment_value_or_the_repo_default(
        launched, monkeypatch, tmp_path):
    assert box(launched("po", "spec"))["env"]["FACTORY_RUNS_DIR"] == str(REPO_ROOT / ".runs")
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    assert box(launched("po", "tasks"))["env"]["FACTORY_RUNS_DIR"] == str(tmp_path / "runs")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FACTORY_RUNS_DIR", "relative-runs")
    assert Path(box(launched("qa", "mutation"))["env"]["FACTORY_RUNS_DIR"]).is_absolute()


def test_telemetry_is_off_and_the_rest_of_the_environment_is_inherited(launched, monkeypatch):
    monkeypatch.setenv("FACTORY_TEST_MARKER", "kept")
    env = launched("po", "spec").seen["env"]
    assert env is not None and env["DISABLE_TELEMETRY"] == "1"
    assert env["FACTORY_TEST_MARKER"] == "kept" and "PATH" in env


def test_timeout_and_cwd_stay(launched):
    launch = launched("developer", "code")
    assert launch.seen["timeout"] == claude.AGENT_TIMEOUT
    assert launch.seen["cwd"] == launch.cwd and launch.seen["check"] is False


def test_a_developer_run_still_returns_its_reply_and_the_violations(tmp_path, monkeypatch):
    (tmp_path / "app.py").write_text("old\n")
    (tmp_path / "AGENTS.md").write_text("PROJECT RULES")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_app.py").write_text("hidden tests\n")
    seen = {}

    def run(cmd, cwd=None, check=True, timeout=None, env=None):
        seen["env"] = env
        assert not (cwd / "tests").exists()
        config = json.loads(Path(arg(cmd, "--mcp-config")).read_text())
        assert config["mcpServers"]["box"]["env"]["FACTORY_TOOLS_ROOT"] == str(cwd)
        assert "mcp__box__make_tests" in arg(cmd, "--allowedTools").split(",")
        (cwd / "app.py").write_text("new\n")
        (cwd / "tests").mkdir()
        (cwd / "tests/test_injected.py").write_text("forbidden\n")
        return SimpleNamespace(stdout=reply('{"summary": "done"}'))

    monkeypatch.setattr(claude, "run", run)
    result = ClaudeAgent().run_agent("developer", "code", {"project": str(tmp_path)})
    assert result.output == {"summary": "done", "violations": ["tests/test_injected.py"]}
    assert (result.tokens, result.usage.input_tokens, result.usage.output_tokens) == (7, 3, 4)
    assert (tmp_path / "app.py").read_text() == "new\n"
    assert not (tmp_path / "tests/test_injected.py").exists()
    assert (tmp_path / "tests/test_app.py").read_text() == "hidden tests\n"
    assert seen["env"]["DISABLE_TELEMETRY"] == "1"


# ---- review fixes: the allowlist pinned literally, and no file before the role is known ----

def _names(*tools):
    return {f"mcp__box__{tool}" for tool in tools}


ALLOWLIST = {
    ("reviewer", "review"): _names("list_project_files", "read_project_file",
                                   "search_project_files"),
    ("po", "spec"): _names("list_project_files", "read_project_file", "search_project_files",
                           "write_project_file", "edit_project_file", "deprecate_project_file"),
    ("po", "tasks"): _names("list_project_files", "read_project_file", "search_project_files",
                            "write_project_file", "edit_project_file", "deprecate_project_file"),
    ("qa", "tests"): _names("list_project_files", "read_project_file", "search_project_files",
                            "write_project_file", "edit_project_file", "deprecate_project_file"),
    ("qa", "mutation"): _names("list_project_files", "read_project_file", "search_project_files",
                               "write_project_file", "edit_project_file",
                               "deprecate_project_file"),
    ("qa", "acceptance"): _names("list_project_files", "read_project_file",
                                 "search_project_files", "write_project_file",
                                 "edit_project_file", "deprecate_project_file"),
    ("developer", "code"): _names("list_project_files", "read_project_file",
                                  "search_project_files", "write_project_file",
                                  "edit_project_file", "deprecate_project_file", "make_tests"),
}


def test_the_literal_table_covers_every_pair():
    assert set(ALLOWLIST) == set(PAIRS)


@pytest.mark.parametrize("role,stage", PAIRS)
def test_allowed_tools_are_exactly_the_pinned_names(launched, role, stage):
    allowed = arg(launched(role, stage).cmd, "--allowedTools").split(",")
    assert len(allowed) == len(set(allowed))
    assert set(allowed) == ALLOWLIST[(role, stage)]


@pytest.mark.parametrize("role,stage", [("reviewer", "unknown"), ("nobody", "code"),
                                        ("po", "code"), ("developer", "spec"), ("", ""),
                                        ("reviewer", None), ("qa", "review")])
def test_an_unknown_role_or_stage_is_refused_before_any_file_is_written(
        tmp_path, monkeypatch, role, stage):
    from application.agent import AgentError

    def no_run(*args, **kwargs):
        raise AssertionError("claude must not start")
    monkeypatch.setattr(claude, "run", no_run)
    run_dir, cwd = tmp_path / "run", tmp_path / "ws"
    run_dir.mkdir()
    cwd.mkdir()
    with pytest.raises(AgentError):
        ClaudeAgent().launch(role, "go", "CONTEXT", run_dir, cwd, str(tmp_path), stage=stage)
    assert list(run_dir.iterdir()) == []
