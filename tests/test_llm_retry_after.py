"""Retry-After reaches the operation runner (task 006, EC-07).

Assumed contract: `wire.exchange` sets `retry_after` on the AgentError of a non-200 answer: whole
seconds (int) from the `Retry-After` header (any letter case), None when absent or not a plain
non-negative integer. The message and the other attributes stay closed facts. The runner then
sleeps per the bounded backoff and sends the very same request again through the adapter.
"""
import json

import pytest
from fake_llm import FakeLLMAdapter
from llm_conformance import MESSAGES, TOOLS, VALID_REPLY

from application.agent import AgentError, ErrorCategory
from infrastructure.llm.adapter import LLMResponse
from infrastructure.llm.anthropic_messages import AnthropicMessagesAdapter
from infrastructure.llm.openai_chat import OpenAIChatAdapter
from infrastructure.llm.review_reply import REVIEW_REPLY_SCHEMA, ReviewReply

LEAK = "LEAKED-PROVIDER-TEXT"
FINAL = json.dumps(VALID_REPLY)
MIB = 1024 * 1024
OPENAI_OK = {"choices": [{"index": 0, "finish_reason": "stop", "message": {
    "role": "assistant", "content": FINAL, "refusal": None}}],
    "usage": {"prompt_tokens": 3, "completion_tokens": 2}}
ANTHROPIC_OK = {"type": "message", "stop_reason": "end_turn",
                "content": [{"type": "text", "text": FINAL}],
                "usage": {"input_tokens": 3, "output_tokens": 2}}
DRIVERS = [("openai", lambda t: OpenAIChatAdapter("gpt-test", t), OPENAI_OK),
           ("anthropic", lambda t: AnthropicMessagesAdapter("claude-test", t), ANTHROPIC_OK)]


class Transport:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, url, headers, body, timeout):
        self.calls.append({"url": url, "body": body, "timeout": timeout})
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        status, headers, payload = answer
        return status, headers, payload if isinstance(payload, bytes) else json.dumps(
            payload).encode()


def failure_of(make, headers, status=429):
    adapter = make(Transport((status, headers, {"error": {"message": LEAK}})))
    with pytest.raises(AgentError) as caught:
        adapter.complete(MESSAGES, REVIEW_REPLY_SCHEMA, TOOLS, 30.0)
    return caught.value


@pytest.mark.parametrize(("name", "make", "ok"), DRIVERS)
@pytest.mark.parametrize(("header", "expected"), [
    ({"Retry-After": "7"}, 7), ({"retry-after": "0"}, 0), ({"RETRY-AFTER": "120"}, 120),
    ({}, None), ({"Retry-After": "soon"}, None), ({"Retry-After": "-4"}, None),
    ({"Retry-After": "1.5"}, None), ({"Retry-After": ""}, None)])
def test_the_driver_exposes_retry_after_as_whole_seconds_or_none(name, make, ok, header, expected):
    error = failure_of(make, header)

    assert getattr(error, "retry_after", None) == expected
    assert error.category is ErrorCategory.LIMIT and error.api_error_status == 429
    assert LEAK not in str(error) and "Retry" not in str(error)


@pytest.mark.parametrize(("name", "make", "ok"), DRIVERS)
@pytest.mark.parametrize("status", [408, 500, 503])
def test_retry_after_is_kept_for_other_transient_statuses(name, make, ok, status):
    error = failure_of(make, {"Retry-After": "3"}, status)

    assert error.retry_after == 3 and error.category is ErrorCategory.UNAVAILABLE


@pytest.mark.parametrize(("name", "make", "ok"), DRIVERS)
def test_a_transport_failure_has_no_retry_after(name, make, ok):
    adapter = make(Transport(TimeoutError()))

    with pytest.raises(AgentError) as caught:
        adapter.complete(MESSAGES, REVIEW_REPLY_SCHEMA, TOOLS, 30.0)

    assert getattr(caught.value, "retry_after", None) is None


def run(adapter, sleeps):
    from infrastructure.llm.operation import run_operation

    clock_value = [1000.0]

    def sleep(seconds):
        sleeps.append(seconds)
        clock_value[0] += seconds

    return run_operation(adapter, MESSAGES, REVIEW_REPLY_SCHEMA, TOOLS,
                         dispatch=lambda name, arguments: pytest.fail("no tool expected"),
                         clock=lambda: clock_value[0], sleep=sleep, jitter=lambda: 0.25)


@pytest.mark.parametrize(("name", "make", "ok"), DRIVERS)
def test_a_429_with_retry_after_is_waited_out_and_the_same_request_is_sent_again(name, make, ok):
    transport = Transport((429, {"Retry-After": "5"}, {"error": LEAK}), (200, {}, ok))
    sleeps = []

    result = run(make(transport), sleeps)

    assert result.output == ReviewReply("ok", "approve", (), ())
    assert sleeps == [5.0]
    assert len(transport.calls) == 2  # one transport call per HTTP attempt, no hidden retries
    assert transport.calls[0]["body"] == transport.calls[1]["body"]
    assert [c["timeout"] for c in transport.calls] == [30.0, 30.0]


@pytest.mark.parametrize(("name", "make", "ok"), DRIVERS)
def test_an_invalid_retry_after_uses_the_normal_backoff(name, make, ok):
    transport = Transport((503, {"Retry-After": "tomorrow"}, {}), (200, {}, ok))
    sleeps = []

    run(make(transport), sleeps)

    assert sleeps == [1.25]


@pytest.mark.parametrize(("name", "make", "ok"), DRIVERS)
@pytest.mark.parametrize("status", [401, 403, 400])
def test_terminal_statuses_make_one_transport_call(name, make, ok, status):
    transport = Transport((status, {"Retry-After": "1"}, {}), (200, {}, ok))
    sleeps = []

    with pytest.raises(AgentError):
        run(make(transport), sleeps)

    assert len(transport.calls) == 1 and sleeps == []


@pytest.mark.parametrize(("name", "make", "ok"), DRIVERS)
def test_a_wire_answer_over_one_mib_is_terminal_and_not_retried(name, make, ok):
    transport = Transport((200, {}, b" " * (MIB + 1)), (200, {}, ok))
    sleeps = []

    with pytest.raises(AgentError) as caught:
        run(make(transport), sleeps)

    assert caught.value.category is ErrorCategory.FORMAT
    assert len(transport.calls) == 1 and sleeps == []


def test_the_fake_adapter_can_carry_retry_after_too():
    error = AgentError("limited", None, 429, ErrorCategory.LIMIT)
    error.retry_after = 4
    sleeps = []

    result = run(FakeLLMAdapter([error, LLMResponse("final", FINAL)]), sleeps)

    assert result.output == ReviewReply("ok", "approve", (), ()) and sleeps == [4.0]
