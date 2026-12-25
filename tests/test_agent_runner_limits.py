"""AgentRunner: stops on the step limit, the token budget and unknown usage."""

import pytest
from test_agent_runner import (
    OK,
    FakeLLM,
    FakeTools,
    attempt,
    batch,
    call,
    final,
    usage,
)

from application.agent_runner import AgentRunner
from domain.agent import (
    AgentDecision,
    AgentExecutionError,
    LLMCallResult,
    StopReason,
    TokenUsage,
)

TOOL_BATCH = AgentDecision("tool_calls", tool_calls=(call("u1", "u.py"),))
FINAL = AgentDecision("final", text="ignored")


def spent(response, input_tokens, output_tokens=0):
    """The same response with another usage."""
    return LLMCallResult(response.decision, TokenUsage(input_tokens, output_tokens),
                         response.error_code)


def steps(count):
    """Distinct tool batches, so that no request repeats."""
    return [batch(call(f"c{n}", f"{n}.py")) for n in range(1, count + 1)]


def assert_stopped(result, reason):
    assert result.stop_reason is reason
    assert result.text == ""
    assert result.pending_call is None


def test_runner_stops_at_max_steps_without_next_call():
    llm, tools = FakeLLM(*steps(3)), FakeTools(OK, OK, OK)

    result = AgentRunner(llm, tools, max_steps=2).run("goal")

    assert_stopped(result, StopReason.max_steps_reached)
    assert len(llm.requests) == 2
    assert len(tools.calls) == 2
    assert result.state.step_count == 2
    assert result.state.total_tokens == 4


def test_exactly_max_steps_is_allowed():
    llm, tools = FakeLLM(*steps(50), final()), FakeTools(*[OK] * 50)

    result = AgentRunner(llm, tools).run("goal")

    assert_stopped(result, StopReason.max_steps_reached)
    assert len(llm.requests) == 50
    assert len(tools.calls) == 50
    assert result.state.step_count == 50


def test_final_on_the_last_allowed_call_completes():
    llm, tools = FakeLLM(*steps(49), final("answer")), FakeTools(*[OK] * 49)

    result = AgentRunner(llm, tools).run("goal")

    assert result.stop_reason is StopReason.completed
    assert result.text == "answer"


@pytest.mark.parametrize(("limits", "tokens", "reason"), [
    ({}, 300_000, StopReason.completed),
    ({}, 300_001, StopReason.budget_exceeded),
    ({"max_total_tokens": 10}, 11, StopReason.budget_exceeded),
    ({"max_total_tokens": 400_000}, 300_001, StopReason.completed),
])
def test_default_budget_is_300_000_and_override_applies(limits, tokens, reason):
    llm = FakeLLM(spent(final(), tokens - 1, 1))

    result = AgentRunner(llm, FakeTools(), **limits).run("goal")

    assert result.stop_reason is reason
    assert result.state.total_tokens == tokens


def test_budget_equal_to_limit_continues():
    llm, tools = FakeLLM(*steps(1), final()), FakeTools(OK)

    result = AgentRunner(llm, tools, max_total_tokens=4).run("goal")

    assert result.stop_reason is StopReason.completed
    assert result.state.total_tokens == 4
    assert len(tools.calls) == 1


def test_budget_exceeded_after_response_blocks_tools():
    llm, tools = FakeLLM(*steps(2), final()), FakeTools(OK, OK)

    result = AgentRunner(llm, tools, max_total_tokens=3).run("goal")

    assert_stopped(result, StopReason.budget_exceeded)
    assert len(llm.requests) == 2
    assert len(tools.calls) == 1
    assert result.state.step_count == 1
    assert result.state.total_tokens == 4
    assert result.state.history == [usage(1), attempt("c1", 1, True), usage(2)]


def test_last_call_may_overshoot_budget():
    llm, tools = FakeLLM(spent(steps(1)[0], 400, 100)), FakeTools()

    result = AgentRunner(llm, tools, max_total_tokens=1).run("goal")

    assert_stopped(result, StopReason.budget_exceeded)
    assert result.state.total_tokens == 500
    assert result.state.history == [usage(1, 400, 100)]
    assert len(llm.requests) == 1
    assert tools.calls == []


@pytest.mark.parametrize("response", [
    final(),
    LLMCallResult(None, TokenUsage(1, 1), None),
    LLMCallResult(None, TokenUsage(1, 1), "llm_timeout"),
])
def test_budget_is_checked_before_decision_and_error(response):
    llm = FakeLLM(response)

    result = AgentRunner(llm, FakeTools(), max_total_tokens=1).run("goal")

    assert_stopped(result, StopReason.budget_exceeded)


@pytest.mark.parametrize(("decision", "error_code"), [
    (TOOL_BATCH, None),
    (FINAL, None),
    (None, None),
    (None, "llm_timeout"),
    (FINAL, "llm_timeout"),
])
def test_usage_none_stops_before_tools_and_next_call(decision, error_code):
    llm = FakeLLM(LLMCallResult(decision, None, error_code), final())
    tools = FakeTools(OK)

    result = AgentRunner(llm, tools).run("goal")

    assert_stopped(result, StopReason.usage_unavailable)
    assert len(llm.requests) == 1
    assert tools.calls == []


def test_usage_none_keeps_earlier_counts_and_total_none():
    llm = FakeLLM(spent(steps(1)[0], 7, 3), LLMCallResult(TOOL_BATCH, None, None), final())
    tools = FakeTools(OK)

    result = AgentRunner(llm, tools).run("goal")

    assert_stopped(result, StopReason.usage_unavailable)
    assert result.state.total_tokens is None
    assert result.state.history == [usage(1, 7, 3), attempt("c1", 1, True)]
    assert result.state.step_count == 1
    assert len(llm.requests) == 2
    assert len(tools.calls) == 1


def test_usage_none_never_substitutes_zero():
    llm = FakeLLM(LLMCallResult(FINAL, None, None))

    result = AgentRunner(llm, FakeTools()).run("goal")

    assert result.state.total_tokens is None
    assert result.state.history == []


@pytest.mark.parametrize("error_code", [None, "llm_timeout"])
def test_usage_counted_when_decision_missing(error_code):
    llm = FakeLLM(LLMCallResult(None, TokenUsage(5, 2), error_code))

    with pytest.raises(AgentExecutionError) as raised:
        AgentRunner(llm, FakeTools()).run("goal")

    assert raised.value.state.total_tokens == 7
    assert raised.value.state.history == [usage(1, 5, 2)]


@pytest.mark.parametrize("name", ["max_steps", "max_total_tokens", "max_attempts"])
@pytest.mark.parametrize("value", [0, -1, True, 1.5, "3", None])
def test_invalid_limits_rejected(name, value):
    llm = FakeLLM()

    with pytest.raises(ValueError):
        AgentRunner(llm, FakeTools(), **{name: value})

    assert llm.requests == []
