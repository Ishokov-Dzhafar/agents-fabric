"""The AI-call port: LocalPorts gets its agent from outside."""
import subprocess

from fake_agent import FakeAgent

from application import agent
from infrastructure import llm
from infrastructure import local_ports as ports
from infrastructure.llm import claude


def test_old_import_paths_give_the_application_types():
    for module in (llm, ports, claude):
        assert module.AgentResult is agent.AgentResult
        assert module.AgentError is agent.AgentError


def test_ports_include_the_agent_port():
    assert agent.AgentPort in ports.Ports.__mro__


def test_local_ports_use_claude_by_default(tmp_path, monkeypatch):
    monkeypatch.setattr(claude.ClaudeAgent, "run_agent", lambda self, *args: args)
    context = {"project": str(tmp_path)}
    assert ports.LocalPorts().run_agent("po", "spec", context) == ("po", "spec", context)


def test_local_ports_with_a_fake_agent_never_launch_claude(tmp_path, monkeypatch):
    def launched(*args, **kwargs):
        raise AssertionError("claude was launched")

    monkeypatch.setattr(claude, "run", launched)
    monkeypatch.setattr(claude.ClaudeAgent, "launch", launched)
    project = tmp_path / "project"
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    fake = FakeAgent({"summary": "done"}, {"spec.md": "x\n"})
    local = ports.LocalPorts(fake)
    context = {"project": str(project)}

    assert local.run_agent("po", "spec", context) == agent.AgentResult({"summary": "done"}, 7)
    assert fake.calls == [("po", "spec", context)]
    assert local.changed_paths(str(project)) == ["spec.md"]
    assert not hasattr(local, "launch") and not hasattr(local, "claude_command")


def test_agent_error_without_a_category_keeps_the_old_behaviour():
    error = agent.AgentError("boom", "error_during_execution", 429)

    assert (str(error), error.subtype, error.api_error_status) == (
        "boom", "error_during_execution", 429)
    assert error.category is None


def test_agent_error_carries_a_neutral_category():
    error = agent.AgentError("slow down", category=agent.ErrorCategory.LIMIT)

    assert error.category == "limit"
    assert sorted(c.value for c in agent.ErrorCategory) == [
        "auth", "format", "limit", "payment_required", "policy", "unavailable"]


def test_agent_result_without_usage_has_unknown_usage():
    result = agent.AgentResult({"summary": "done"}, 7)

    assert result.usage == agent.Usage(input_tokens=None, output_tokens=None)
    assert result.usage != agent.Usage(input_tokens=0, output_tokens=0)


def test_agent_result_carries_known_usage_next_to_the_total():
    result = agent.AgentResult({}, 7, agent.Usage(input_tokens=3, output_tokens=4))

    assert (result.tokens, result.usage.input_tokens, result.usage.output_tokens) == (7, 3, 4)


def test_usage_can_be_partly_known():
    usage = agent.Usage(input_tokens=5)

    assert (usage.input_tokens, usage.output_tokens) == (5, None)
