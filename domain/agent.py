"""Pure contracts of the agent: values exchanged with the model and tools, and their ports."""

from dataclasses import dataclass, field
from enum import StrEnum, auto
from typing import Literal, Protocol


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int
    output_tokens: int

    def __post_init__(self):
        for count in (self.input_tokens, self.output_tokens):
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                raise ValueError("token counts must be non-negative integers")


@dataclass(frozen=True)
class AgentToolCall:
    id: str
    name: str
    arguments: dict[str, object]


@dataclass(frozen=True)
class AgentDecision:
    kind: Literal["final", "tool_calls"]
    text: str = ""
    tool_calls: tuple[AgentToolCall, ...] = ()

    def __post_init__(self):
        if self.kind not in ("final", "tool_calls"):
            raise ValueError("unknown decision kind")
        if (self.kind == "tool_calls") != bool(self.tool_calls):
            raise ValueError("only a tool_calls decision has calls, and at least one")


@dataclass(frozen=True)
class LLMCallResult:
    decision: AgentDecision | None
    usage: TokenUsage | None
    error_code: str | None


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict
    read_only: bool
    is_destructive: bool
    idempotent: bool


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    data: object = None
    error_code: str | None = None
    retryable: bool = False
    truncated: bool = False


class LLMPort(Protocol):
    def complete(self, messages: list[dict], tools: list[ToolSpec]) -> LLMCallResult: ...


class ToolExecutorPort(Protocol):
    def list_tools(self) -> list[ToolSpec]: ...
    def execute(self, tool_name: str, arguments: dict) -> ToolResult: ...


class StopReason(StrEnum):
    completed = auto()
    max_steps_reached = auto()
    budget_exceeded = auto()
    loop_detected = auto()
    awaiting_approval = auto()
    usage_unavailable = auto()


@dataclass
class AgentState:
    goal: str
    messages: list[dict]
    step_count: int
    total_tokens: int | None  # None when the full spend is unknown
    history: list[dict] = field(default_factory=list)  # tool attempts, outcomes and known usage


@dataclass(frozen=True)
class AgentRunResult:
    state: AgentState
    text: str
    stop_reason: StopReason
    pending_call: AgentToolCall | None

    def __post_init__(self):
        if (self.stop_reason is StopReason.awaiting_approval) != (self.pending_call is not None):
            raise ValueError("pending_call is set exactly when awaiting approval")


class AgentExecutionError(RuntimeError):
    def __init__(self, code: str, state: AgentState):
        super().__init__(code)
        self.code = code
        self.state = state
