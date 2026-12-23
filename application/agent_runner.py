"""The agent loop: ask the model, run its batch of tools, repeat until it gives a final answer."""

from dataclasses import asdict

from domain.agent import (
    AgentExecutionError,
    AgentRunResult,
    AgentState,
    AgentToolCall,
    LLMPort,
    StopReason,
    ToolExecutorPort,
    ToolResult,
)


class AgentRunner:
    def __init__(
        self,
        llm: LLMPort,
        tools: ToolExecutorPort,
        *,
        max_attempts: int = 3,
        max_steps: int = 50,
        max_total_tokens: int = 300_000,
    ) -> None:
        for limit in (max_attempts, max_steps, max_total_tokens):
            if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
                raise ValueError("limits must be positive integers")
        self._llm = llm
        self._tools = tools
        self._max_attempts = max_attempts
        self._max_steps = max_steps
        self._max_total_tokens = max_total_tokens

    def run(self, goal: str) -> AgentRunResult:
        state = AgentState(goal, [{"role": "user", "content": goal}], step_count=0, total_tokens=0)
        while state.step_count < self._max_steps:
            response = self._llm.complete(state.messages, self._tools.list_tools())
            usage = response.usage
            if usage is None:
                state.total_tokens = None
                return AgentRunResult(state, "", StopReason.usage_unavailable, None)
            state.history.append({"step": state.step_count + 1, **asdict(usage)})
            state.total_tokens += usage.input_tokens + usage.output_tokens
            if state.total_tokens > self._max_total_tokens:
                return AgentRunResult(state, "", StopReason.budget_exceeded, None)
            decision = response.decision
            if decision is None or response.error_code:
                raise AgentExecutionError(response.error_code or "no_decision", state)
            if decision.kind == "final":
                return AgentRunResult(state, decision.text, StopReason.completed, None)
            state.messages.append(
                {"role": "assistant", "tool_calls": [asdict(c) for c in decision.tool_calls]}
            )
            for call in decision.tool_calls:
                result = self._execute(call, state)
                state.messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "ok": result.ok,
                    "data": result.data,
                    "error_code": result.error_code,
                    "truncated": result.truncated,
                })
            state.step_count += 1
        return AgentRunResult(state, "", StopReason.max_steps_reached, None)

    def _execute(self, call: AgentToolCall, state: AgentState) -> ToolResult:
        """Run one call, repeating technical failures without asking the model again."""
        for attempt in range(1, self._max_attempts + 1):
            result = self._tools.execute(call.name, call.arguments)
            state.history.append({
                "tool_call_id": call.id,
                "name": call.name,
                "attempt": attempt,
                "ok": result.ok,
                "error_code": result.error_code,
            })
            if result.ok or not result.retryable:
                break
        return result
