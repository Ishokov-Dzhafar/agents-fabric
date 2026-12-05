"""The LLM adapter can run a role independently of the host ports."""
import json
import logging
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest


def test_llm_types_keep_existing_ports_imports():
    from orchestrator.infrastructure.llm import AgentError, AgentResult
    from orchestrator.infrastructure.local_ports import AgentError as PortsError
    from orchestrator.infrastructure.local_ports import AgentResult as PortsResult

    assert AgentError is PortsError
    assert AgentResult is PortsResult


def test_claude_agent_runs_a_role_without_local_ports(tmp_path, monkeypatch):
    from orchestrator.infrastructure.llm import AgentResult, claude

    seen = {}

    def run(cmd, **kwargs):
        seen.update(command=cmd, **kwargs)
        return SimpleNamespace(stdout=json.dumps({
            "subtype": "success", "result": '{"summary": "done"}',
            "usage": {"input_tokens": 3, "output_tokens": 4}}))

    monkeypatch.setattr(claude, "run", run)
    result = claude.ClaudeAgent().run_agent("po", "spec", {"project": str(tmp_path)})
    assert result == AgentResult(output={"summary": "done"}, tokens=7)
    assert seen["command"][:2] == ["claude", "-p"]
    assert seen["cwd"] == tmp_path
    assert seen["timeout"] == claude.AGENT_TIMEOUT
    assert seen["check"] is False


def test_llm_context_preserves_workspace_imports():
    from orchestrator.infrastructure import workspace
    from orchestrator.infrastructure.llm import context

    assert workspace.build_context is context.build_context
    assert workspace.load_context is context.load_context
    assert workspace.diff_block is context.diff_block
    assert context.REPO_ROOT == workspace.REPO_ROOT


@pytest.mark.parametrize("message", ["```text```", '```json\n{"nested": true}\n```'])
def test_plain_json_response_preserves_markdown_inside_values(message):
    from orchestrator.infrastructure.llm.claude import parse_reply

    output = {"message": message, "nested": {"code": message}}
    raw = json.dumps({"subtype": "success", "result": json.dumps(output)})
    assert parse_reply(raw) == (output, 0)


@pytest.mark.parametrize("text", ["```json\n{}", "```json\n{} trailing```",
                                  "```json\n{} {}\n```"])
def test_reply_rejects_unclosed_or_multiple_json_objects_in_a_fence(text):
    from orchestrator.infrastructure.llm import AgentError
    from orchestrator.infrastructure.llm.claude import parse_reply

    with pytest.raises(AgentError, match="not one JSON object"):
        parse_reply(json.dumps({"subtype": "success", "result": text}))


def test_error_envelope_is_rejected_even_with_success_subtype_and_valid_result():
    from orchestrator.infrastructure.llm import AgentError
    from orchestrator.infrastructure.llm.claude import parse_reply

    raw = json.dumps({"is_error": True, "subtype": "success", "result": "{}"})
    with pytest.raises(AgentError, match="claude failed"):
        parse_reply(raw)


@pytest.mark.parametrize("check", [True, False])
@pytest.mark.parametrize("command,shown", [
    (["claude", "-p", "SECRET-PROMPT", "--tools", "Read"],
     "claude -p '<prompt>' --tools Read"),
    (["python", "-c", "print(1)"], "python -c 'print(1)'"),
])
def test_process_run_preserves_subprocess_contract_and_masks_only_prompts(
        tmp_path, monkeypatch, caplog, check, command, shown):
    from orchestrator.infrastructure import process

    calls, checked = [], []
    result = SimpleNamespace(returncode=0, stderr="", stdout="PRIVATE-REPLY",
                             check_returncode=lambda: checked.append(True))

    def run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return result

    monkeypatch.setattr(process.subprocess, "run", run)
    with caplog.at_level(logging.DEBUG, logger="orchestrator.ports"):
        assert process.run(command, cwd=tmp_path, check=check, timeout=13) is result
    assert calls == [(command, {"cwd": tmp_path, "check": False, "capture_output": True,
                               "text": True, "errors": "replace", "stdin": subprocess.DEVNULL,
                               "timeout": 13})]
    assert checked == ([True] if check else [])
    assert f"run: {shown} (cwd={tmp_path})" in caplog.messages
    assert "SECRET-PROMPT" not in caplog.text
    assert "PRIVATE-REPLY" not in caplog.text


@pytest.mark.parametrize("usable_reply", [True, False])
def test_developer_run_isolates_tests_and_only_copies_back_usable_results(
        tmp_path, monkeypatch, usable_reply):
    from orchestrator.infrastructure.llm import AgentError, AgentResult, claude

    (tmp_path / "app.py").write_text("old\n")
    (tmp_path / "AGENTS.md").write_text("PROJECT RULES")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_app.py").write_text("hidden tests\n")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git/HEAD").write_text("hidden history\n")

    def run(command, cwd, **kwargs):
        assert cwd != tmp_path
        assert not (cwd / "tests").exists()
        assert not (cwd / ".git").exists()
        context = Path(command[command.index("--append-system-prompt-file") + 1]).read_text()
        assert "PROJECT RULES" in context
        assert f'"project": "{cwd}"' in context
        assert "Do the code stage. Reply with one JSON object only" in command[2]
        settings = Path(command[command.index("--settings") + 1])
        assert settings.name == "developer-settings.json"
        assert command[command.index("--allowedTools") + 1] == "mcp__box__make_tests"
        mcp = json.loads(Path(command[command.index("--mcp-config") + 1]).read_text())
        env = mcp["mcpServers"]["box"]["env"]
        assert env["FACTORY_PROJECT"] == str(tmp_path)
        assert env["FACTORY_WORKSPACE"] == str(cwd)
        assert env["FACTORY_MAX_RUNS"] == "5"
        (cwd / "app.py").write_text("new\n")
        (cwd / "tests").mkdir()
        (cwd / "tests/test_injected.py").write_text("forbidden\n")
        raw = json.dumps({"subtype": "success", "result": '{"summary": "done"}'})
        return SimpleNamespace(stdout=raw if usable_reply else "not JSON")

    monkeypatch.setattr(claude, "run", run)
    if usable_reply:
        result = claude.ClaudeAgent().run_agent("developer", "code", {"project": str(tmp_path)})
        assert result == AgentResult(
            {"summary": "done", "violations": ["tests/test_injected.py"]}, 0)
        assert (tmp_path / "app.py").read_text() == "new\n"
    else:
        with pytest.raises(AgentError):
            claude.ClaudeAgent().run_agent("developer", "code", {"project": str(tmp_path)})
        assert (tmp_path / "app.py").read_text() == "old\n"
    assert (tmp_path / "tests/test_app.py").read_text() == "hidden tests\n"
    assert not (tmp_path / "tests/test_injected.py").exists()
