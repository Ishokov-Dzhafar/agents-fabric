"""The AI-call port: LocalPorts gets its agent from outside."""
import subprocess

from fake_agent import FakeAgent

from orchestrator.application import agent
from orchestrator.infrastructure import llm
from orchestrator.infrastructure import local_ports as ports
from orchestrator.infrastructure.llm import claude


def test_old_import_paths_give_the_application_types():
    for module in (llm, ports, claude):
        assert module.AgentResult is agent.AgentResult
        assert module.AgentError is agent.AgentError


def test_ports_include_the_agent_port():
    assert agent.AgentPort in ports.Ports.__mro__


def test_local_ports_use_claude_by_default(monkeypatch):
    monkeypatch.setattr(claude.ClaudeAgent, "run_agent", lambda self, *args: args)
    assert ports.LocalPorts().run_agent("po", "spec", {}) == ("po", "spec", {})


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
