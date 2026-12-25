"""AgentRunner: stops on a repeated request and before a destructive tool."""

import pytest
from test_agent_runner import (
    FLAKY,
    OK,
    SPEC,
    FakeLLM,
    FakeTools,
    attempt,
    batch,
    final,
    usage,
)

from application.agent_runner import AgentRunner
from domain.agent import AgentToolCall, StopReason, ToolResult, ToolSpec

DELETE = ToolSpec("delete", "Delete a file", {"type": "object"}, False, True, False)
FAILED = ToolResult(False, error_code="not_found")


class GuardTools(FakeTools):
    """FakeTools that also offers the destructive `delete`."""

    def list_tools(self):
        return [SPEC, DELETE]


def read(call_id, arguments=None):
    return AgentToolCall(call_id, "read", {"path": "a.py"} if arguments is None else arguments)


def delete(call_id, arguments=None):
    return AgentToolCall(call_id, "delete",
                         {"path": "a.py"} if arguments is None else arguments)


def assert_loop(result):
    assert result.stop_reason is StopReason.loop_detected
    assert result.text == ""
    assert result.pending_call is None


def assert_awaiting(result, pending):
    assert result.stop_reason is StopReason.awaiting_approval
    assert result.text == ""
    assert result.pending_call == pending


def test_third_identical_request_is_blocked_before_execute():
    llm = FakeLLM(*(batch(read(f"c{n}")) for n in (1, 2, 3)), final())
    tools = GuardTools(OK, OK)

    result = AgentRunner(llm, tools).run("goal")

    assert_loop(result)
    assert tools.calls == [("read", {"path": "a.py"})] * 2
    assert len(llm.requests) == 3
    assert result.state.step_count == 2
    assert result.state.total_tokens == 6
    assert result.state.history == [
        usage(1), attempt("c1", 1, True), usage(2), attempt("c2", 1, True), usage(3),
    ]


def test_third_identical_call_inside_one_batch_is_blocked():
    llm = FakeLLM(batch(read("c1"), read("c2"), read("c3"), read("c4", {"path": "b.py"})), final())
    tools = GuardTools(OK, OK)

    result = AgentRunner(llm, tools).run("goal")

    assert_loop(result)
    assert len(tools.calls) == 2
    assert result.state.step_count == 0
    assert len(llm.requests) == 1


def test_streak_spans_batches_and_stopped_batch_is_not_a_step():
    llm = FakeLLM(batch(read("c1", {"path": "b.py"}), read("c2")),
                  batch(read("c3"), read("c4")), final())
    tools = GuardTools(OK, OK, OK)

    result = AgentRunner(llm, tools).run("goal")

    assert_loop(result)
    assert len(tools.calls) == 3
    assert result.state.step_count == 1


def test_second_identical_request_runs():
    llm = FakeLLM(batch(read("c1")), batch(read("c2")), final())
    tools = GuardTools(OK, OK)

    result = AgentRunner(llm, tools).run("goal")

    assert result.stop_reason is StopReason.completed
    assert len(tools.calls) == 2
    assert result.state.step_count == 2


def test_key_order_and_new_call_ids_do_not_break_detection():
    variants = (
        {"path": "a.py", "range": {"from": 1, "to": 2}},
        {"range": {"to": 2, "from": 1}, "path": "a.py"},
        {"path": "a.py", "range": {"to": 2, "from": 1}},
    )
    llm = FakeLLM(*(batch(read(f"id{n}", args)) for n, args in enumerate(variants)), final())
    tools = GuardTools(OK, OK)

    result = AgentRunner(llm, tools).run("goal")

    assert_loop(result)
    assert len(tools.calls) == 2


@pytest.mark.parametrize("results", [(OK, OK), (FAILED, FAILED), (OK, FAILED)])
def test_successful_calls_count_toward_loop(results):
    llm = FakeLLM(*(batch(read(f"c{n}")) for n in (1, 2, 3)), final())
    tools = GuardTools(*results)

    result = AgentRunner(llm, tools).run("goal")

    assert_loop(result)
    assert len(tools.calls) == 2


@pytest.mark.parametrize("other", [
    read("x", {"path": "b.py"}),
    read("x", {"path": "a.py", "limit": 1}),
    AgentToolCall("x", "list", {"path": "a.py"}),
])
def test_different_request_resets_streak(other):
    llm = FakeLLM(batch(read("c1"), read("c2"), other, read("c3"), read("c4")), final())
    tools = GuardTools(*[OK] * 5)

    result = AgentRunner(llm, tools).run("goal")

    assert result.stop_reason is StopReason.completed
    assert len(tools.calls) == 5


def test_internal_retries_do_not_count():
    llm = FakeLLM(batch(read("c1")), batch(read("c2")), final())
    tools = GuardTools(FLAKY, FLAKY, OK, FLAKY, FLAKY, OK)

    result = AgentRunner(llm, tools).run("goal")

    assert result.stop_reason is StopReason.completed
    assert len(tools.calls) == 6


def test_destructive_tool_returns_awaiting_approval_with_pending_call():
    pending = delete("d1", {"path": "a.py", "force": True})
    llm = FakeLLM(batch(pending), final())

    result = AgentRunner(llm, GuardTools()).run("goal")

    assert_awaiting(result, pending)
    assert result.pending_call.id == "d1"
    assert result.pending_call.name == "delete"
    assert result.pending_call.arguments == {"path": "a.py", "force": True}
    assert result.state.step_count == 0
    assert result.state.total_tokens == 2


def test_destructive_tool_is_not_executed():
    llm, tools = FakeLLM(batch(delete("d1")), final()), GuardTools(OK)

    result = AgentRunner(llm, tools).run("goal")

    assert tools.calls == []
    assert len(llm.requests) == 1
    assert result.state.history == [usage(1)]


def test_destructive_flag_comes_from_tool_spec_not_model():
    pending = delete("d1", {"is_destructive": False})
    llm = FakeLLM(batch(read("c1", {"is_destructive": True})), batch(pending), final())
    tools = GuardTools(OK)

    result = AgentRunner(llm, tools).run("goal")

    assert_awaiting(result, pending)
    assert tools.calls == [("read", {"is_destructive": True})]


def test_unknown_tool_is_an_ordinary_tool_error():
    llm = FakeLLM(batch(AgentToolCall("c1", "nope", {})), final())
    tools = GuardTools(ToolResult(False, error_code="unknown_tool"))

    result = AgentRunner(llm, tools).run("goal")

    assert result.stop_reason is StopReason.completed
    assert tools.calls == [("nope", {})]


def test_loop_check_precedes_destructive_check():
    # A destructive call never runs, so the tool turns destructive only for the third request.
    llm = FakeLLM(*(batch(delete(f"d{n}")) for n in (1, 2, 3)), final())

    class TurningTools(FakeTools):
        def list_tools(self):
            flag = len(self.calls) == 2  # true only for the third LLM call
            return [ToolSpec("delete", "Delete", {"type": "object"}, False, flag, False)]

    tools = TurningTools(OK, OK)

    result = AgentRunner(llm, tools).run("goal")

    assert_loop(result)
    assert len(tools.calls) == 2


def test_batch_stops_after_pending_call():
    pending = delete("d1")
    llm = FakeLLM(batch(read("c1"), pending, read("c2", {"path": "b.py"})), final())
    tools = GuardTools(OK, OK)

    result = AgentRunner(llm, tools).run("goal")

    assert_awaiting(result, pending)
    assert tools.calls == [("read", {"path": "a.py"})]
    assert result.state.step_count == 0
    assert result.state.history == [usage(1), attempt("c1", 1, True)]
    tool_ids = [m["tool_call_id"] for m in result.state.messages if m["role"] == "tool"]
    assert tool_ids == ["c1"]
    assert len(llm.requests) == 1


def test_destructive_flags_come_from_the_current_llm_call():
    pending = delete("d2", {"path": "b.py"})
    llm = FakeLLM(batch(delete("d1")), batch(pending), final())

    class TurningTools(FakeTools):
        def list_tools(self):
            flag = len(self.calls) == 1  # safe for the first LLM call only
            return [ToolSpec("delete", "Delete", {"type": "object"}, False, flag, False)]

    tools = TurningTools(OK, OK)

    result = AgentRunner(llm, tools).run("goal")

    assert_awaiting(result, pending)
    assert tools.calls == [("delete", {"path": "a.py"})]
    assert result.state.step_count == 1


def test_one_destructive_spec_among_duplicate_names_is_enough():
    pending = delete("d1")
    llm = FakeLLM(batch(pending), final())

    class DuplicateTools(FakeTools):
        def list_tools(self):
            return [DELETE, ToolSpec("delete", "Delete", {"type": "object"}, False, False, False)]

    tools = DuplicateTools(OK)

    result = AgentRunner(llm, tools).run("goal")

    assert_awaiting(result, pending)
    assert tools.calls == []
