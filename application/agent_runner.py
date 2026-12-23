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
    def __init__(self, llm: LLMPort, tools: ToolExecutorPort, *, max_attempts: int = 3) -> None:
        self._llm = llm
        self._tools = tools
        self._max_attempts = max_attempts

    def run(self, goal: str) -> AgentRunResult:
        state = AgentState(goal, [{"role": "user", "content": goal}], step_count=0, total_tokens=0)
        while True:
            response = self._llm.complete(state.messages, self._tools.list_tools())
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
