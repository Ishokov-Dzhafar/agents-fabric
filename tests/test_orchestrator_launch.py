import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from infrastructure.llm import claude, session
from infrastructure.llm.claude import ClaudeAgent
from infrastructure.local_ports import REPO_ROOT, AgentError, parse_reply


def reply(result, **extra):
    return json.dumps({"is_error": False, "subtype": "success", "result": result,
                       "usage": {"input_tokens": 3, "output_tokens": 4}, **extra})


@pytest.fixture
def launched(tmp_path, monkeypatch):
    seen = {}

    def fake_run(cmd, cwd=None, check=True, timeout=None):
        seen.update(cmd=cmd, cwd=cwd, check=check)
        return SimpleNamespace(returncode=0, stdout=reply("{}"), stderr="")
    monkeypatch.setattr(claude, "run", fake_run)
    monkeypatch.delenv("FACTORY_MODEL", raising=False)

    def go(role, **kw):
        run_dir = tmp_path / role
        run_dir.mkdir()
        cwd = tmp_path / "ws"
        cwd.mkdir(exist_ok=True)
        ClaudeAgent().launch(role, "go", "CONTEXT", run_dir, cwd, str(tmp_path / "project"), **kw)
        return seen["cmd"], run_dir, cwd
    return go


def arg(cmd, flag):
    return cmd[cmd.index(flag) + 1]


def test_developer_launch_has_make_tests_server_and_developer_settings(launched, logs_dir):
    cmd, run_dir, cwd = launched("developer")
    assert arg(cmd, "--allowedTools") == "mcp__box__make_tests"
    assert arg(cmd, "--settings") == str(run_dir / "developer-settings.json")
    assert (run_dir / "developer-settings.json").read_text() == (
        REPO_ROOT / "config" / "developer-settings.json").read_text()
    config = json.loads((run_dir / "mcp.json").read_text())
    box = config["mcpServers"]["box"]
    assert list(config["mcpServers"]) == ["box"]
    assert box["command"] == sys.executable
    assert box["args"] == ["-P", "-m", "orchestrator.make_tests_server"]
    assert box["env"]["FACTORY_WORKSPACE"] == str(cwd)
    assert box["env"]["FACTORY_PROJECT"].endswith("project")
    assert box["env"]["FACTORY_RUNS_FILE"] == str(run_dir / "runs.json")
    assert box["env"]["PYTHONPATH"] == str(REPO_ROOT)
    assert box["env"]["FACTORY_LOGS_DIR"] == str(logs_dir.resolve())
    assert arg(cmd, "--mcp-config") == str(run_dir / "mcp.json")


@pytest.mark.parametrize("role,settings", [
    ("po", "po-settings.json"), ("qa", "qa-settings.json"),
    ("reviewer", "reviewer-settings.json")])
def test_other_roles_get_no_mcp_server_and_no_allowed_tool(launched, role, settings):
    cmd, run_dir, _ = launched(role, stage="tests")
    assert json.loads((run_dir / "mcp.json").read_text()) == {"mcpServers": {}}
    assert "--allowedTools" not in cmd
    assert arg(cmd, "--settings") == str(run_dir / settings)


def test_context_file_is_utf8_even_with_unprintable_characters(tmp_path, monkeypatch):
    monkeypatch.setattr(claude, "run", lambda *a, **kw: SimpleNamespace(stdout=""))
    ClaudeAgent().launch("po", "go", "заметка \udcff", tmp_path, tmp_path, str(tmp_path))
    assert (tmp_path / "context.md").read_bytes() == "заметка ?".encode()


def test_reviewer_is_launched_read_only(launched):
    cmd, run_dir, _ = launched("reviewer")
    assert arg(cmd, "--tools") == "Read,Glob,Grep"
    mine = json.loads(Path(arg(cmd, "--settings")).read_text())["permissions"]
    assert mine["allow"] == ["Read", "Glob", "Grep"]
    assert "Edit(./.claude/**)" in mine["deny"]


def test_po_keeps_its_write_tools(launched):
    cmd, _, _ = launched("po")
    assert arg(cmd, "--tools") == "Read,Edit,Write,Glob,Grep"


@pytest.mark.parametrize("role", ["developer", "qa"])
def test_common_flags(launched, role):
    cmd, run_dir, _ = launched(role, stage="tests" if role == "qa" else None)
    assert cmd[:3] == ["claude", "-p", "go"]
    for flag in ("--restricted", "--strict-mcp-config", "--no-session-persistence"):
        assert flag in cmd
    assert arg(cmd, "--permission-mode") == "dontAsk"
    assert arg(cmd, "--tools") == "Read,Edit,Write,Glob,Grep"
    assert arg(cmd, "--output-format") == "json"
    assert "--model" not in cmd
    assert (run_dir / "context.md").read_text() == "CONTEXT"
    assert arg(cmd, "--append-system-prompt-file") == str(run_dir / "context.md")


def test_model_from_env(launched, monkeypatch):
    monkeypatch.setenv("FACTORY_MODEL", "haiku")
    cmd, _, _ = launched("qa", stage="tests")
    assert arg(cmd, "--model") == "haiku"


def test_parse_plain_json_result():
    output, tokens = parse_reply(reply('{"questions": ["a"]}'))
    assert output == {"questions": ["a"]} and tokens == 7


def test_parse_fenced_json_result():
    output, _ = parse_reply(reply('Done.\n```json\n{"spec_path": "s.md"}\n```\n'))
    assert output == {"spec_path": "s.md"}


def test_is_error_raises_with_details():
    raw = json.dumps({"is_error": True, "subtype": "error_during_execution",
                      "api_error_status": 429, "result": "usage limit reached"})
    with pytest.raises(AgentError) as info:
        parse_reply(raw)
    assert info.value.subtype == "error_during_execution"
    assert info.value.api_error_status == 429
    assert str(info.value) == (
        "claude failed: limit - usage limit reached, choose another provider or wait for the "
        "reset (subtype=error_during_execution, api_error_status=429)")


def test_non_success_subtype_raises():
    raw = json.dumps({"is_error": False, "subtype": "error_max_turns", "result": "x"})
    with pytest.raises(AgentError) as info:
        parse_reply(raw)
    assert info.value.subtype == "error_max_turns"


@pytest.mark.parametrize("raw", ["not json", reply("I did it"), reply("[1, 2]"), reply("")])
def test_bad_output_raises_clear_error(raw):
    with pytest.raises(AgentError, match="JSON"):
        parse_reply(raw)


QA_SETTINGS = [("tests", "qa-settings.json"), ("mutation", "qa-settings.json"),
               ("acceptance", "qa-acceptance-settings.json")]


def test_po_gets_its_own_settings_file(launched):
    cmd, run_dir, _ = launched("po")
    assert arg(cmd, "--settings") == str(run_dir / "po-settings.json")
    assert (run_dir / "po-settings.json").read_text() == (
        REPO_ROOT / "config" / "po-settings.json").read_text()


@pytest.mark.parametrize("stage,name", QA_SETTINGS)
def test_qa_settings_file_depends_on_the_stage(launched, stage, name):
    cmd, run_dir, _ = launched("qa", stage=stage)
    assert arg(cmd, "--settings") == str(run_dir / name)
    assert (run_dir / name).read_text() == (REPO_ROOT / "config" / name).read_text()
    assert not (run_dir / "settings.json").exists()


@pytest.mark.parametrize("stage", [None, "selftest", "code"])
def test_qa_without_a_known_stage_is_refused_before_claude_runs(tmp_path, monkeypatch, stage):
    calls = []
    monkeypatch.setattr(claude, "run",
                        lambda *a, **kw: calls.append(a) or SimpleNamespace(stdout=""))
    with pytest.raises((KeyError, ValueError)):
        ClaudeAgent().launch("qa", "go", "CONTEXT", tmp_path, tmp_path, str(tmp_path), stage=stage)
    assert calls == []
    assert not (tmp_path / "settings.json").exists()


def test_unknown_role_gets_no_shared_settings_and_claude_does_not_run(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(claude, "run",
                        lambda *a, **kw: calls.append(a) or SimpleNamespace(stdout=""))
    with pytest.raises((KeyError, ValueError)):
        ClaudeAgent().launch("intruder", "go", "CONTEXT", tmp_path, tmp_path, str(tmp_path))
    assert calls == []
    assert not (tmp_path / "settings.json").exists()


def test_run_agent_passes_the_stage_to_the_settings_choice(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    seen = []

    def fake_run(cmd, cwd=None, check=True, timeout=None):
        seen.append(Path(arg(cmd, "--settings")).name)
        return SimpleNamespace(returncode=0, stdout=reply("{}"), stderr="")
    monkeypatch.setattr(claude, "run", fake_run)
    monkeypatch.setattr(session, "load_context", lambda *a, **kw: "CONTEXT")
    ClaudeAgent().run_agent("qa", "acceptance", {"project": str(project)})
    ClaudeAgent().run_agent("qa", "tests", {"project": str(project)})
    assert seen == ["qa-acceptance-settings.json", "qa-settings.json"]
