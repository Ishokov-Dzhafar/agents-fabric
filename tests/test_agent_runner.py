"""AgentRunner: the model/tool loop and technical retries, against scripted fake ports."""

from copy import deepcopy

import pytest

from application.agent_runner import AgentRunner
from domain.agent import (
    AgentDecision,
    AgentExecutionError,
    AgentToolCall,
    LLMCallResult,
    StopReason,
    TokenUsage,
    ToolResult,
    ToolSpec,
)

SPEC = ToolSpec("read", "Read a file", {"type": "object"}, True, False, True)


class FakeLLM:
    def __init__(self, *script):
        self.script = list(script)
        self.requests = []

    def complete(self, messages, tools):
        self.requests.append((deepcopy(messages), list(tools)))
        assert self.script, "the FakeLLM script is exhausted"
        return self.script.pop(0)


class FakeTools:
    """Answers each `execute` with the next scripted ToolResult and records the call."""

    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def list_tools(self):
        return [SPEC]

    def execute(self, tool_name, arguments):
        self.calls.append((tool_name, arguments))
        assert self.results, "the FakeTools script is exhausted"
        return self.results.pop(0)


def reply(decision, error_code=None):
    return LLMCallResult(decision, TokenUsage(1, 1), error_code)


def final(text="done"):
    return reply(AgentDecision("final", text=text))


def call(call_id, path="a.py"):
    return AgentToolCall(call_id, "read", {"path": path})


def batch(*calls):
    return reply(AgentDecision("tool_calls", tool_calls=calls))


def attempt(call_id, number, ok, error_code=None):
    return {"tool_call_id": call_id, "name": "read", "attempt": number, "ok": ok,
            "error_code": error_code}


def usage(step, input_tokens=1, output_tokens=1):
    return {"step": step, "input_tokens": input_tokens, "output_tokens": output_tokens}


def tool_message(call_id, ok, data=None, error_code=None, truncated=False):
    return {"role": "tool", "tool_call_id": call_id, "ok": ok, "data": data,
            "error_code": error_code, "truncated": truncated}


FLAKY = ToolResult(False, error_code="timeout", retryable=True)
OK = ToolResult(True, data="text")


def test_completed_without_tools_returns_final_text():
    llm, tools = FakeLLM(final("answer")), FakeTools()

    result = AgentRunner(llm, tools).run("goal")

    assert result.text == "answer"
    assert result.stop_reason is StopReason.completed
    assert result.pending_call is None
    assert result.state.goal == "goal"
    assert result.state.step_count == 0
    assert result.state.total_tokens == 2
    assert result.state.history == [usage(1)]
    assert llm.requests == [([{"role": "user", "content": "goal"}], [SPEC])]
    assert tools.calls == []


def test_tool_then_final_completes_in_two_llm_calls():
    llm = FakeLLM(batch(call("c1")), final())
    tools = FakeTools(ToolResult(True, data="text", truncated=True))

    result = AgentRunner(llm, tools).run("goal")

    assert result.stop_reason is StopReason.completed
    assert result.state.step_count == 1
    assert tools.calls == [("read", {"path": "a.py"})]
    assert len(llm.requests) == 2
    assert llm.requests[1][0] == [
        {"role": "user", "content": "goal"},
        {"role": "assistant",
         "tool_calls": [{"id": "c1", "name": "read", "arguments": {"path": "a.py"}}]},
        tool_message("c1", True, data="text", truncated=True),
    ]


def test_batch_of_three_reads_is_one_step():
    calls = (call("c1", "a.py"), call("c2", "b.py"), call("c3", "c.py"))
    llm = FakeLLM(batch(*calls), final())
    tools = FakeTools(*(ToolResult(True, data=name) for name in "abc"))

    result = AgentRunner(llm, tools).run("goal")

    assert result.state.step_count == 1
    assert [arguments["path"] for _, arguments in tools.calls] == ["a.py", "b.py", "c.py"]
    messages = llm.requests[1][0]
    assert [c["id"] for c in messages[1]["tool_calls"]] == ["c1", "c2", "c3"]
    assert messages[2:] == [tool_message(f"c{n}", True, data=data)
                            for n, data in enumerate("abc", start=1)]


def test_retryable_failure_retries_up_to_three_attempts_same_step():
    llm = FakeLLM(batch(call("c1")), final())
    tools = FakeTools(FLAKY, FLAKY, OK)

    result = AgentRunner(llm, tools).run("goal")

    assert tools.calls == [("read", {"path": "a.py"})] * 3
    assert result.state.step_count == 1
    assert llm.requests[1][0][2:] == [tool_message("c1", True, data="text")]


def test_retry_makes_no_extra_llm_call():
    llm = FakeLLM(batch(call("c1")), final())

    AgentRunner(llm, FakeTools(FLAKY, OK)).run("goal")

    assert len(llm.requests) == 2


def test_nonretryable_failure_is_not_retried():
    llm = FakeLLM(batch(call("c1")), final())
    tools = FakeTools(ToolResult(False, error_code="not_found"))

    result = AgentRunner(llm, tools).run("goal")

    assert len(tools.calls) == 1
    assert result.stop_reason is StopReason.completed
    assert llm.requests[1][0][2:] == [tool_message("c1", False, error_code="not_found")]


def test_all_attempts_recorded_in_history():
    llm = FakeLLM(batch(call("c1", "a.py"), call("c2", "b.py")), batch(call("c3", "c.py")),
                  final())
    tools = FakeTools(FLAKY, OK, ToolResult(False, error_code="not_found"), OK)

    result = AgentRunner(llm, tools).run("goal")

    assert result.state.step_count == 2
    assert result.state.history == [
        usage(1),
        attempt("c1", 1, False, "timeout"),
        attempt("c1", 2, True),
        attempt("c2", 1, False, "not_found"),
        usage(2),
        attempt("c3", 1, True),
        usage(3),
    ]


def test_red_test_report_is_success_not_retried():
    report = {"passed": 1, "failed": ["test_x"]}
    llm = FakeLLM(batch(call("c1")), final())
    tools = FakeTools(ToolResult(True, data=report, retryable=True))

    AgentRunner(llm, tools).run("goal")

    assert len(tools.calls) == 1
    assert llm.requests[1][0][2:] == [tool_message("c1", True, data=report)]


@pytest.mark.parametrize(("response", "code"), [
    (reply(None), "no_decision"),
    (reply(None, "llm_timeout"), "llm_timeout"),
    (reply(AgentDecision("final", text="ignored"), "llm_timeout"), "llm_timeout"),
])
def test_none_decision_raises_agent_execution_error_with_state(response, code):
    llm, tools = FakeLLM(batch(call("c1")), response), FakeTools(OK)

    with pytest.raises(AgentExecutionError) as raised:
        AgentRunner(llm, tools).run("goal")

    assert raised.value.code == code
    assert raised.value.state.goal == "goal"
    assert raised.value.state.step_count == 1
    assert raised.value.state.history == [usage(1), attempt("c1", 1, True), usage(2)]
    assert len(tools.calls) == 1


def test_exhausted_retries_hide_raw_error():
    llm = FakeLLM(batch(call("c1")), final())
    tools = FakeTools(FLAKY, FLAKY, FLAKY)

    result = AgentRunner(llm, tools).run("goal")

    assert len(tools.calls) == 3
    attempts = [attempt("c1", n, False, "timeout") for n in (1, 2, 3)]
    assert result.state.history == [usage(1), *attempts, usage(2)]
    # Exactly these keys: no exception, traceback or retry flag reaches the model.
    assert llm.requests[1][0][2:] == [tool_message("c1", False, error_code="timeout")]


@pytest.mark.parametrize("limit", [1, 5])
def test_custom_max_attempts_is_honoured(limit):
    llm = FakeLLM(batch(call("c1")), final())
    tools = FakeTools(*[FLAKY] * limit)

    AgentRunner(llm, tools, max_attempts=limit).run("goal")

    assert len(tools.calls) == limit


def test_messages_of_both_batches_accumulate():
    llm = FakeLLM(batch(call("c1", "a.py")), batch(call("c2", "b.py")), final())
    tools = FakeTools(ToolResult(True, data="a"), ToolResult(True, data="b"))

    AgentRunner(llm, tools).run("goal")

    messages = llm.requests[2][0]
    assert [m["role"] for m in messages] == ["user", "assistant", "tool", "assistant", "tool"]
    assert messages[:3] == llm.requests[1][0]
    assert messages[3]["tool_calls"] == [
        {"id": "c2", "name": "read", "arguments": {"path": "b.py"}},
    ]
    assert messages[4] == tool_message("c2", True, data="b")
