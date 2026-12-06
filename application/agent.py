"""The AI-call port, with its result and failure types."""
from dataclasses import dataclass
from typing import Protocol


@dataclass
class AgentResult:
    output: dict
    tokens: int


class AgentError(RuntimeError):
    """`claude -p` failed or its reply isn't one JSON object (for example a usage limit)."""

    def __init__(self, message, subtype=None, api_error_status=None):
        super().__init__(message)
        self.subtype, self.api_error_status = subtype, api_error_status


class AgentPort(Protocol):
    def run_agent(self, role: str, stage: str, context: dict) -> AgentResult: ...
