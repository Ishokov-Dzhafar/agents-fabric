"""The LLM adapter can run a role independently of the host ports."""
import json
from types import SimpleNamespace


def test_llm_types_keep_existing_ports_imports():
    from orchestrator.llm import AgentError, AgentResult
    from orchestrator.ports import AgentError as PortsError
    from orchestrator.ports import AgentResult as PortsResult

    assert AgentError is PortsError
    assert AgentResult is PortsResult


def test_claude_agent_runs_a_role_without_local_ports(tmp_path, monkeypatch):
    from orchestrator.llm import AgentResult, claude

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
    from orchestrator import workspace
    from orchestrator.llm import context

    assert workspace.build_context is context.build_context
    assert workspace.load_context is context.load_context
    assert workspace.diff_block is context.diff_block
    assert context.REPO_ROOT == workspace.REPO_ROOT
