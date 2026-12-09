"""The normalized LLM contract: LLMAdapter, LLMResponse, ToolCall (structured outputs task 003)."""
import json
from dataclasses import FrozenInstanceError

import pytest
from fake_llm import FakeLLMAdapter
from llm_conformance import EXPECTED, VALID_REPLY, run_conformance

from application.agent import AgentError, ErrorCategory, Usage
from infrastructure.llm import adapter
from infrastructure.llm.adapter import LLMAdapter, LLMResponse, ToolCall

FINAL_TEXT = json.dumps(VALID_REPLY)
CALL = ToolCall(id="call_1", name="read_project_file", arguments={"path": "a.py"})


def test_completion_kinds_are_closed():
    assert tuple(adapter.COMPLETION_KINDS) == ("final", "tool_calls", "refusal", "incomplete")


@pytest.mark.parametrize("kind", ["stop", "length", "end_turn", "unknown", "FINAL", "", None, 1])
def test_a_completion_kind_outside_the_closed_set_is_refused(kind):
    with pytest.raises(AgentError) as error:
        LLMResponse(completion_kind=kind, text=FINAL_TEXT)
    assert error.value.category is ErrorCategory.FORMAT


def test_final_response_carries_the_candidate_text():
    response = LLMResponse("final", text=FINAL_TEXT)

    assert (response.completion_kind, response.text, response.tool_calls) == (
        "final", FINAL_TEXT, ())


def test_tool_calls_response_carries_id_name_and_arguments_in_order():
    second = ToolCall("call_2", "list_project_files", {})
    response = LLMResponse("tool_calls", tool_calls=[CALL, second])

    assert response.tool_calls == (CALL, second)
    assert (CALL.id, CALL.name, CALL.arguments) == ("call_1", "read_project_file",
                                                    {"path": "a.py"})


def test_response_and_tool_call_are_frozen():
    with pytest.raises(FrozenInstanceError):
        LLMResponse("final", text=FINAL_TEXT).text = "x"
    with pytest.raises(FrozenInstanceError):
        CALL.name = "x"


@pytest.mark.parametrize("args", [("", "read", {}), ("c", "", {}), (None, "read", {}),
                                  ("c", "read", None), ("c", "read", [])])
def test_a_malformed_tool_call_is_refused(args):
    with pytest.raises(AgentError) as error:
        ToolCall(*args)
    assert error.value.category is ErrorCategory.FORMAT


def test_final_together_with_tool_calls_is_a_protocol_error():
    with pytest.raises(AgentError) as error:
        LLMResponse("final", text=FINAL_TEXT, tool_calls=[CALL])
    assert error.value.category is ErrorCategory.FORMAT


def test_final_without_a_payload_is_refused():
    with pytest.raises(AgentError):
        LLMResponse("final", text=None)


def test_tool_calls_kind_without_calls_is_refused():
    with pytest.raises(AgentError):
        LLMResponse("tool_calls", tool_calls=[])


@pytest.mark.parametrize("kind", ["refusal", "incomplete"])
def test_a_valid_payload_next_to_a_refusal_or_truncation_does_not_make_a_final(kind):
    response = LLMResponse(kind, text=FINAL_TEXT)

    assert response.completion_kind == kind != "final"


def test_usage_defaults_to_unknown_not_zero():
    usage = LLMResponse("final", text=FINAL_TEXT).usage

    assert usage == Usage(input_tokens=None, output_tokens=None)
    assert usage != Usage(input_tokens=0, output_tokens=0)


def test_known_usage_is_kept_and_may_be_partial():
    response = LLMResponse("final", text=FINAL_TEXT, usage=Usage(input_tokens=3))

    assert (response.usage.input_tokens, response.usage.output_tokens) == (3, None)


def test_llm_adapter_is_a_protocol_with_complete():
    assert getattr(LLMAdapter, "_is_protocol", False)
    assert callable(LLMAdapter.complete)


def test_fake_adapter_records_requests_and_replays_its_script():
    final = LLMResponse("final", text=FINAL_TEXT)
    fake = FakeLLMAdapter([LLMResponse("tool_calls", tool_calls=[CALL]), final])
    schema = {"type": "object"}
    tools = [{"name": "t"}]

    first = fake.complete([{"role": "user", "content": "a"}], schema, tools, 12.5)
    second = fake.complete([{"role": "user", "content": "b"}], schema, [], 7.0)

    assert (first.completion_kind, second) == ("tool_calls", final)
    assert [r["timeout"] for r in fake.requests] == [12.5, 7.0]
    assert fake.requests[0]["response_schema"] is schema and fake.requests[0]["tools"] == tools


def test_fake_adapter_raises_a_scripted_error_and_fails_when_the_script_is_exhausted():
    fake = FakeLLMAdapter([AgentError("down", category=ErrorCategory.UNAVAILABLE)])

    with pytest.raises(AgentError, match="down"):
        fake.complete([], {}, [], 1.0)
    with pytest.raises(AssertionError):
        fake.complete([], {}, [], 1.0)
    assert len(fake.requests) == 2


def wire_fixture(scenario):
    """What a driver's normalizer would return for each scenario; here scripted directly."""
    usage = Usage(input_tokens=5, output_tokens=2)
    if scenario == "final_and_tool_calls":
        return AgentError("protocol", category=ErrorCategory.FORMAT)
    return {
        "final": LLMResponse("final", text=FINAL_TEXT, usage=usage),
        "tool_call": LLMResponse("tool_calls", tool_calls=[CALL]),
        "refusal": LLMResponse("refusal"),
        "refusal_with_valid_payload": LLMResponse("refusal", text=FINAL_TEXT),
        "truncated": LLMResponse("incomplete", text=FINAL_TEXT[:10]),
        "unknown_completion": LLMResponse("incomplete"),
        "no_payload": LLMResponse("incomplete"),
    }[scenario]


def test_the_conformance_suite_covers_the_spec_scenarios_and_runs_against_the_fake():
    assert set(EXPECTED) == {"final", "tool_call", "refusal", "refusal_with_valid_payload",
                             "truncated", "unknown_completion", "no_payload",
                             "final_and_tool_calls"}

    run_conformance(lambda scenario: FakeLLMAdapter([wire_fixture(scenario)]))
