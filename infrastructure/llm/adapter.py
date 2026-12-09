"""The normalized contract between the factory and a model driver."""
from dataclasses import dataclass
from typing import Protocol

from application.agent import AgentError, ErrorCategory, Usage

COMPLETION_KINDS = ("final", "tool_calls", "refusal", "incomplete")


def malformed(message):
    return AgentError(message, category=ErrorCategory.FORMAT)


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict

    def __post_init__(self):
        if not (isinstance(self.id, str) and self.id and isinstance(self.name, str)
                and self.name and isinstance(self.arguments, dict)):
            raise malformed("malformed tool call")


@dataclass(frozen=True)
class LLMResponse:
    """One model answer. `text` is a candidate that the caller still validates; only the kind
    "final" is a success, and a refusal or truncation never becomes one."""

    completion_kind: str
    text: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    usage: Usage = Usage()

    def __post_init__(self):
        if self.completion_kind not in COMPLETION_KINDS:
            raise malformed("unknown completion kind")
        object.__setattr__(self, "tool_calls", tuple(self.tool_calls))
        if self.completion_kind == "final" and (
                not isinstance(self.text, str) or self.tool_calls):
            raise malformed("a final answer is text without tool calls")
        if self.completion_kind == "tool_calls" and not self.tool_calls:
            raise malformed("tool calls are missing")


class LLMAdapter(Protocol):
    def complete(self, messages, response_schema, tools, timeout) -> LLMResponse:
        ...
