"""An AgentPort for tests: no `claude` calls."""
from pathlib import Path

from orchestrator.application.agent import AgentResult


class FakeAgent:
    """The "agent" writes `files` into the project and replies `output`, or raises `error`."""

    def __init__(self, output=None, files=None, error=None):
        self.output, self.files, self.error, self.calls = output, files or {}, error, []

    def run_agent(self, role, stage, context):
        self.calls.append((role, stage, context))
        if self.error:
            raise self.error
        for rel, text in self.files.items():
            path = Path(context["project"]) / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        return AgentResult(output=dict(self.output), tokens=7)
