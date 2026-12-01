import json
import sys
from types import SimpleNamespace

import pytest

from orchestrator import ports
from orchestrator.ports import REPO_ROOT, AgentError, LocalPorts, parse_reply


def reply(result, **extra):
    return json.dumps({"is_error": False, "subtype": "success", "result": result,
                       "usage": {"input_tokens": 3, "output_tokens": 4}, **extra})


@pytest.fixture
def launched(tmp_path, monkeypatch):
    seen = {}

    def fake_run(cmd, cwd=None, check=True, timeout=None):
        seen.update(cmd=cmd, cwd=cwd, check=check)
        return SimpleNamespace(returncode=0, stdout=reply("{}"), stderr="")
    monkeypatch.setattr(ports, "run", fake_run)
    monkeypatch.delenv("FACTORY_MODEL", raising=False)

    def go(role, **kw):
        run_dir = tmp_path / role
        run_dir.mkdir()
        cwd = tmp_path / "ws"
        cwd.mkdir(exist_ok=True)
        LocalPorts().launch(role, "go", "CONTEXT", run_dir, cwd, str(tmp_path / "project"), **kw)
        return seen["cmd"], run_dir, cwd
    return go


def arg(cmd, flag):
    return cmd[cmd.index(flag) + 1]


def test_developer_launch_has_make_tests_server_and_developer_settings(launched):
    cmd, run_dir, cwd = launched("developer")
    assert arg(cmd, "--allowedTools") == "mcp__box__make_tests"
    assert arg(cmd, "--settings") == str(run_dir / "developer-settings.json")
    assert (run_dir / "developer-settings.json").read_text() == (
        REPO_ROOT / "config" / "developer-settings.json").read_text()
    config = json.loads((run_dir / "mcp.json").read_text())
    box = config["mcpServers"]["box"]
    assert list(config["mcpServers"]) == ["box"]
    assert box["command"] == sys.executable
    assert box["args"] == ["-m", "orchestrator.make_tests_server"]
    assert box["env"]["FACTORY_WORKSPACE"] == str(cwd)
    assert box["env"]["FACTORY_PROJECT"].endswith("project")
    assert box["env"]["FACTORY_RUNS_FILE"] == str(run_dir / "runs.json")
    assert box["env"]["PYTHONPATH"] == str(REPO_ROOT)
    assert arg(cmd, "--mcp-config") == str(run_dir / "mcp.json")


@pytest.mark.parametrize("role", ["po", "qa", "reviewer"])
def test_other_roles_get_no_mcp_server_and_no_allowed_tool(launched, role):
    cmd, run_dir, _ = launched(role)
    assert json.loads((run_dir / "mcp.json").read_text()) == {"mcpServers": {}}
    assert "--allowedTools" not in cmd
    assert arg(cmd, "--settings") == str(run_dir / "settings.json")


@pytest.mark.parametrize("role", ["developer", "qa"])
def test_common_flags(launched, role):
    cmd, run_dir, _ = launched(role)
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
    cmd, _, _ = launched("qa")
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
    assert "usage limit reached" in str(info.value)


def test_non_success_subtype_raises():
    raw = json.dumps({"is_error": False, "subtype": "error_max_turns", "result": "x"})
    with pytest.raises(AgentError) as info:
        parse_reply(raw)
    assert info.value.subtype == "error_max_turns"


@pytest.mark.parametrize("raw", ["not json", reply("I did it"), reply("[1, 2]"), reply("")])
def test_bad_output_raises_clear_error(raw):
    with pytest.raises(AgentError, match="JSON"):
        parse_reply(raw)
