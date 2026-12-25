"""The agent loop: ask the model, run its batch of tools, repeat until it gives a final answer."""

import json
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

_LOOP_THRESHOLD = 3  # this many identical requests in a row stop the run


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
        previous_request, repeats = None, 0
        while state.step_count < self._max_steps:
            specs = self._tools.list_tools()
            response = self._llm.complete(state.messages, specs)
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
            destructive = {spec.name for spec in specs if spec.is_destructive}
            for call in decision.tool_calls:
                request = (call.name, json.dumps(
                    call.arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                ))
                repeats = repeats + 1 if request == previous_request else 1
                previous_request = request
                if repeats == _LOOP_THRESHOLD:
                    return AgentRunResult(state, "", StopReason.loop_detected, None)
                if call.name in destructive:
                    return AgentRunResult(state, "", StopReason.awaiting_approval, call)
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
