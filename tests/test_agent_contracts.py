"""The pure contracts of the agent (domain/agent.py, AM-02)."""
import ast
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from domain.agent import (
    AgentDecision,
    AgentExecutionError,
    AgentRunResult,
    AgentState,
    AgentToolCall,
    LLMCallResult,
    StopReason,
    TokenUsage,
    ToolResult,
    ToolSpec,
)

REPO = Path(__file__).resolve().parent.parent
CALL = AgentToolCall("1", "search", {"query": "x"})


@pytest.mark.parametrize("bad", [True, False, -1, 1.5, 1.0, "1", None])
def test_token_usage_rejects_bool_negative_and_non_int(bad):
    for counts in ((bad, 0), (0, bad)):
        with pytest.raises(ValueError):
            TokenUsage(*counts)
    assert TokenUsage(0, 0).input_tokens == 0


def test_decision_final_has_no_calls():
    assert AgentDecision("final", "done").tool_calls == ()
    with pytest.raises(ValueError):
        AgentDecision("final", "done", (CALL,))
    with pytest.raises(ValueError):
        AgentDecision("other")


def test_decision_tool_calls_requires_non_empty_batch():
    assert AgentDecision("tool_calls", tool_calls=(CALL,)).tool_calls == (CALL,)
    with pytest.raises(ValueError):
        AgentDecision("tool_calls")


def test_llm_result_keeps_usage_with_error_code():
    result = LLMCallResult(None, TokenUsage(3, 4), "invalid_input")
    assert (result.decision, result.usage, result.error_code) == (
        None, TokenUsage(3, 4), "invalid_input")


def test_tool_result_defaults_and_frozen():
    result = ToolResult(True)
    assert (result.data, result.error_code, result.retryable, result.truncated) == (
        None, None, False, False)
    with pytest.raises(FrozenInstanceError):
        result.ok = False


@pytest.mark.parametrize("value,field", [
    (TokenUsage(1, 2), "input_tokens"),
    (CALL, "name"),
    (AgentDecision("final"), "text"),
    (LLMCallResult(None, None, None), "usage"),
    (ToolSpec("n", "d", {}, True, False, True), "read_only"),
    (AgentRunResult(AgentState("g", [], 0, 0), "", StopReason.completed, None), "text"),
])
def test_contract_values_are_frozen(value, field):
    with pytest.raises(FrozenInstanceError):
        setattr(value, field, None)


def test_stop_reason_values_match_readme():
    assert [str(reason) for reason in StopReason] == [
        "completed", "max_steps_reached", "budget_exceeded", "loop_detected",
        "awaiting_approval", "usage_unavailable"]


def test_agent_state_total_tokens_may_be_none_with_history():
    state = AgentState("goal", [], 1, None, [{"tool": "search", "ok": False}])
    assert state.total_tokens is None and len(state.history) == 1
    first, second = AgentState("g", [], 0, 0), AgentState("g", [], 0, 0)
    first.history.append({})
    assert second.history == []


@pytest.mark.parametrize("reason", list(StopReason))
def test_run_result_pending_call_only_for_awaiting_approval(reason):
    state = AgentState("goal", [], 0, 0)
    awaiting = reason is StopReason.awaiting_approval
    good, bad = (CALL, None) if awaiting else (None, CALL)
    assert AgentRunResult(state, "", reason, good).pending_call == good
    with pytest.raises(ValueError):
        AgentRunResult(state, "", reason, bad)


def test_execution_error_carries_code_and_state():
    state = AgentState("goal", [], 0, None)
    error = AgentExecutionError("internal_error", state)
    assert isinstance(error, RuntimeError)
    assert error.code == "internal_error" and error.state is state


def test_domain_agent_imports_stdlib_only():
    tree = ast.parse((REPO / "domain" / "agent.py").read_text())
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names.append(node.module if node.level == 0 else "domain")
    assert names
    assert {name.split(".")[0] for name in names} <= sys.stdlib_module_names | {"domain"}
