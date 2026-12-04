"""LLM execution results and failures shared by host adapters."""
from dataclasses import dataclass


@dataclass
class AgentResult:
    output: dict
    tokens: int


class AgentError(RuntimeError):
    """`claude -p` failed or its reply isn't one JSON object (for example a usage limit)."""

    def __init__(self, message, subtype=None, api_error_status=None):
        super().__init__(message)
        self.subtype, self.api_error_status = subtype, api_error_status
