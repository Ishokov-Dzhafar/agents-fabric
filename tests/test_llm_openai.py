"""The OpenAI Chat Completions driver (structured outputs task 004, EC-04 and EC-05).

Wire fixtures are SYNTHETIC: built by hand from the public Chat Completions response shape
(spec section "Два provider drivers"), never recorded from the live API.
"""
import ast
import copy
import json
import logging
import sys
from pathlib import Path

import pytest
from llm_conformance import EXPECTED, MESSAGES, TOOLS, VALID_REPLY, run_conformance, run_scenario

from application.agent import AgentError, ErrorCategory, Usage
from infrastructure.llm.openai_chat import OpenAIChatAdapter
from infrastructure.llm.review_reply import REVIEW_REPLY_SCHEMA

SECRET = "sk-test-SECRET-0123456789"
LEAK = "LEAKED-PROVIDER-TEXT"
MIB = 1024 * 1024
URL = "https://api.openai.com/v1/chat/completions"
FINAL_TEXT = json.dumps(VALID_REPLY)
USAGE = {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}


def message(content=None, refusal=None, tool_calls=None):
    return {"role": "assistant", "content": content, "refusal": refusal,
            **({"tool_calls": tool_calls} if tool_calls is not None else {})}


def wire_call(call_id="call_1", name="read_project_file", arguments='{"path": "a.py"}'):
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}


def envelope(msg, finish, usage=USAGE, choices=None):
    body = {"id": "chatcmpl-synthetic", "object": "chat.completion", "model": "gpt-test",
            "choices": choices if choices is not None else [
                {"index": 0, "message": msg, "finish_reason": finish}]}
    if usage is not None:
        body["usage"] = usage
    return body


# Scenario -> synthetic OpenAI wire body (names are the keys of llm_conformance.EXPECTED).
FIXTURES = {
    "final": envelope(message(FINAL_TEXT), "stop"),
    "tool_call": envelope(message(tool_calls=[wire_call()]), "tool_calls"),
    "refusal": envelope(message(refusal="I cannot help with that."), "stop"),
    "refusal_with_valid_payload": envelope(
        message(FINAL_TEXT, refusal="I cannot help with that."), "stop"),
    "truncated": envelope(message('{"summary": "cut'), "length"),
    "unknown_completion": envelope(message(FINAL_TEXT), "brand_new_reason"),
    "no_payload": envelope(message(None), "stop"),
    "final_and_tool_calls": envelope(
        message(FINAL_TEXT, tool_calls=[wire_call()]), "tool_calls"),
}


class Transport:
    """Records every call and answers with a canned (status, headers, body bytes)."""

    def __init__(self, status=200, body=None, headers=None, raises=None):
        self.status, self.headers, self.raises = status, headers or {}, raises
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.calls = []

    def __call__(self, **request):
        self.calls.append(request)
        if self.raises:
            raise self.raises
        return self.status, self.headers, self.body


def adapter_for(body, **kwargs):
    transport = Transport(body=body, **kwargs)
    return OpenAIChatAdapter(model="gpt-test", transport=transport), transport


def complete(adapter, messages=MESSAGES, schema=REVIEW_REPLY_SCHEMA, tools=TOOLS, timeout=30.0):
    return adapter.complete(messages, schema, tools, timeout)


def sent_body(transport):
    return json.loads(transport.calls[0]["body"])


# ---- the shared conformance suite -------------------------------------------------------


def make_adapter(scenario):
    return adapter_for(FIXTURES[scenario])[0]


def test_openai_driver_passes_the_shared_conformance_suite():
    run_conformance(make_adapter)


@pytest.mark.parametrize("scenario", list(EXPECTED))
def test_each_conformance_scenario_passes_on_its_own(scenario):
    run_scenario(make_adapter, scenario)


def test_fixtures_cover_every_conformance_scenario():
    assert set(FIXTURES) == set(EXPECTED)


# ---- the request ------------------------------------------------------------------------


def test_request_goes_to_chat_completions_with_json_body_and_the_given_timeout():
    adapter, transport = adapter_for(FIXTURES["final"])

    complete(adapter, timeout=12.5)

    (request,) = transport.calls
    assert request["url"] == URL
    assert request["timeout"] == 12.5
    assert isinstance(request["body"], bytes)
    assert {k.lower(): v for k, v in request["headers"].items()}["content-type"] == (
        "application/json")


def test_body_asks_for_one_choice_of_the_chosen_model_without_streaming():
    adapter, transport = adapter_for(FIXTURES["final"])

    complete(adapter)

    body = sent_body(transport)
    assert body["model"] == "gpt-test"
    assert body["n"] == 1
    assert body.get("stream", False) is False


def test_body_caps_output_with_a_positive_max_completion_tokens():
    adapter, transport = adapter_for(FIXTURES["final"])

    complete(adapter)

    body = sent_body(transport)
    assert type(body["max_completion_tokens"]) is int and body["max_completion_tokens"] > 0
    assert "max_tokens" not in body


def test_response_format_is_json_schema_strict_with_the_given_schema():
    adapter, transport = adapter_for(FIXTURES["final"])

    complete(adapter)

    response_format = sent_body(transport)["response_format"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True
    assert response_format["json_schema"]["schema"] == REVIEW_REPLY_SCHEMA
    name = response_format["json_schema"]["name"]
    assert isinstance(name, str) and 1 <= len(name) <= 64
    assert all(c.isalnum() or c in "_-" for c in name)


def test_tools_become_strict_function_tools():
    adapter, transport = adapter_for(FIXTURES["final"])

    complete(adapter)

    assert sent_body(transport)["tools"] == [{"type": "function", "function": {
        "name": "read_project_file", "description": "Read a file.", "strict": True,
        "parameters": TOOLS[0]["parameters"]}}]


def test_no_tools_means_no_tools_key():
    adapter, transport = adapter_for(FIXTURES["final"])

    complete(adapter, tools=[])

    assert "tools" not in sent_body(transport)


@pytest.mark.parametrize("parameters", [
    {"type": "object", "properties": {"path": {"type": "string"}, "line": {"type": "integer"}},
     "required": ["path"], "additionalProperties": False},   # a field that is not required
    {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
    {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"],
     "additionalProperties": True},
])
def test_a_tool_schema_that_is_not_strict_compatible_is_refused_before_any_request(parameters):
    adapter, transport = adapter_for(FIXTURES["final"])
    tool = {"name": "read_project_file", "description": "Read.", "parameters": parameters}

    with pytest.raises(AgentError):
        complete(adapter, tools=[tool])

    assert transport.calls == []


def test_plain_messages_are_passed_through_in_order():
    adapter, transport = adapter_for(FIXTURES["final"])

    complete(adapter)

    assert sent_body(transport)["messages"] == MESSAGES


def tool_round_messages():
    return [
        *MESSAGES,
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call_1", "name": "read_project_file", "arguments": {"path": "a.py"}},
            {"id": "call_2", "name": "read_project_file", "arguments": {"path": "b.py"}}]},
        {"role": "tool", "tool_call_id": "call_1", "content": '{"ok": true}'},
        {"role": "tool", "tool_call_id": "call_2", "content": '{"ok": false}'},
    ]


def test_tool_round_maps_to_assistant_tool_calls_then_role_tool_results_by_id():
    adapter, transport = adapter_for(FIXTURES["final"])

    complete(adapter, messages=tool_round_messages())

    wire = sent_body(transport)["messages"]
    assert wire[:2] == MESSAGES
    assistant = wire[2]
    assert assistant["role"] == "assistant"
    assert [(c["id"], c["type"], c["function"]["name"]) for c in assistant["tool_calls"]] == [
        ("call_1", "function", "read_project_file"), ("call_2", "function", "read_project_file")]
    assert [json.loads(c["function"]["arguments"]) for c in assistant["tool_calls"]] == [
        {"path": "a.py"}, {"path": "b.py"}]
    assert all(isinstance(c["function"]["arguments"], str) for c in assistant["tool_calls"])
    assert wire[3:] == [{"role": "tool", "tool_call_id": "call_1", "content": '{"ok": true}'},
                        {"role": "tool", "tool_call_id": "call_2", "content": '{"ok": false}'}]


def test_a_tool_result_without_a_matching_assistant_call_id_is_refused_before_any_request():
    adapter, transport = adapter_for(FIXTURES["final"])
    messages = tool_round_messages()
    messages[-1] = {"role": "tool", "tool_call_id": "call_999", "content": "{}"}

    with pytest.raises(AgentError) as error:
        complete(adapter, messages=messages)

    assert error.value.category is ErrorCategory.FORMAT
    assert transport.calls == []


def test_the_callers_messages_and_tools_are_not_mutated():
    adapter, _ = adapter_for(FIXTURES["final"])
    messages, tools = tool_round_messages(), copy.deepcopy(TOOLS)
    before = copy.deepcopy((messages, tools))

    complete(adapter, messages=messages, tools=tools)

    assert (messages, tools) == before


# ---- no secrets, no hidden retries --------------------------------------------------------


def test_the_adapter_hands_the_transport_no_key_and_no_authorization(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    adapter, transport = adapter_for(FIXTURES["tool_call"])

    complete(adapter, messages=tool_round_messages())

    (request,) = transport.calls
    names = {key.lower() for key in request["headers"]}
    assert not names & {"authorization", "api-key", "x-api-key", "openai-organization"}
    assert SECRET not in json.dumps(request["headers"]) + request["body"].decode()


@pytest.mark.parametrize("status", [401, 429, 500])
def test_errors_and_logs_never_carry_the_key_or_the_provider_text(monkeypatch, caplog, status):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    body = {"error": {"message": f"{LEAK} {SECRET}", "type": "x", "code": "y"}}
    adapter, _ = adapter_for(body, status=status)

    with caplog.at_level(logging.DEBUG), pytest.raises(AgentError) as error:
        complete(adapter)

    shown = f"{error.value} {error.value!r} {error.value.args} {error.value.subtype}"
    assert SECRET not in shown + caplog.text and LEAK not in shown + caplog.text


@pytest.mark.parametrize("status", [429, 500, 503, 408])
def test_a_failed_request_is_made_exactly_once_so_there_are_no_hidden_retries(status):
    adapter, transport = adapter_for({"error": {}}, status=status,
                                     headers={"Retry-After": "1"})

    with pytest.raises(AgentError):
        complete(adapter)

    assert len(transport.calls) == 1


def test_a_successful_complete_makes_exactly_one_request():
    adapter, transport = adapter_for(FIXTURES["final"])

    complete(adapter)

    assert len(transport.calls) == 1


def test_the_module_uses_only_the_standard_library_and_project_packages():
    source = Path("infrastructure/llm/openai_chat.py").read_text()
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names.add(node.module.split(".")[0])
    # "mutmut" is the import mutmut injects into the copy it mutates
    allowed = set(sys.stdlib_module_names) | {"application", "domain", "infrastructure", "mutmut"}
    assert names <= allowed


# ---- normalization table ------------------------------------------------------------------


def test_stop_with_an_object_is_final_with_the_text_unchanged():
    response = complete(adapter_for(FIXTURES["final"])[0])

    assert (response.completion_kind, response.text, response.tool_calls) == (
        "final", FINAL_TEXT, ())


def test_tool_calls_are_normalized_with_arguments_parsed_as_json():
    body = envelope(message(tool_calls=[
        wire_call("call_1", "read_project_file", '{"path": "a.py"}'),
        wire_call("call_2", "list_project_files", "{}")]), "tool_calls")

    response = complete(adapter_for(body)[0])

    assert response.completion_kind == "tool_calls"
    assert [(c.id, c.name, c.arguments) for c in response.tool_calls] == [
        ("call_1", "read_project_file", {"path": "a.py"}), ("call_2", "list_project_files", {})]


@pytest.mark.parametrize("arguments", ["{not json", "", "[1, 2]", '"text"', "null", "7"])
def test_tool_arguments_that_are_not_a_json_object_are_a_format_error(arguments):
    body = envelope(message(tool_calls=[wire_call(arguments=arguments)]), "tool_calls")

    with pytest.raises(AgentError) as error:
        complete(adapter_for(body)[0])

    assert error.value.category is ErrorCategory.FORMAT


@pytest.mark.parametrize("call", [
    {"type": "function", "function": {"name": "read_project_file", "arguments": "{}"}},
    {"id": "", "type": "function", "function": {"name": "read_project_file", "arguments": "{}"}},
    {"id": "c", "type": "function", "function": {"arguments": "{}"}},
    {"id": "c", "type": "function"},
])
def test_a_malformed_tool_call_is_a_format_error(call):
    body = envelope(message(tool_calls=[call]), "tool_calls")

    with pytest.raises(AgentError) as error:
        complete(adapter_for(body)[0])

    assert error.value.category is ErrorCategory.FORMAT


def test_finish_tool_calls_without_any_tool_call_is_a_format_error():
    with pytest.raises(AgentError) as error:
        complete(adapter_for(envelope(message(), "tool_calls"))[0])

    assert error.value.category is ErrorCategory.FORMAT


def test_stop_with_tool_calls_and_content_is_a_protocol_error():
    body = envelope(message(FINAL_TEXT, tool_calls=[wire_call()]), "stop")

    with pytest.raises(AgentError) as error:
        complete(adapter_for(body)[0])

    assert error.value.category is ErrorCategory.FORMAT


def test_a_refusal_wins_over_a_valid_payload_and_over_tool_calls():
    for msg in (message(FINAL_TEXT, refusal="No."),
                message(tool_calls=[wire_call()], refusal="No.")):
        response = complete(adapter_for(envelope(msg, "tool_calls"))[0])

        assert (response.completion_kind, response.tool_calls) == ("refusal", ())


def test_a_refusal_is_read_before_a_candidate_so_a_broken_payload_cannot_hide_it():
    body = envelope(message(content=["not", "a", "string"], refusal="No."), "stop")

    assert complete(adapter_for(body)[0]).completion_kind == "refusal"


def test_a_refusal_does_not_carry_the_refusal_text_as_a_candidate():
    response = complete(adapter_for(FIXTURES["refusal"])[0])

    assert response.completion_kind == "refusal" and response.text is None


@pytest.mark.parametrize("refusal", [None, ""])
def test_an_empty_or_null_refusal_is_not_a_refusal(refusal):
    body = envelope(message(FINAL_TEXT, refusal=refusal), "stop")

    assert complete(adapter_for(body)[0]).completion_kind == "final"


def test_length_is_incomplete_and_its_partial_text_is_never_a_final_candidate():
    response = complete(adapter_for(FIXTURES["truncated"])[0])

    assert response.completion_kind == "incomplete"
    assert response.tool_calls == ()


def test_length_with_tool_calls_is_still_incomplete():
    body = envelope(message(tool_calls=[wire_call()]), "length")

    assert complete(adapter_for(body)[0]).completion_kind == "incomplete"


def test_content_filter_is_a_terminal_refusal_outcome():
    body = envelope(message(FINAL_TEXT), "content_filter")

    response = complete(adapter_for(body)[0])

    assert (response.completion_kind, response.tool_calls) == ("refusal", ())


@pytest.mark.parametrize("finish", ["function_call", None, "brand_new_reason", "", 5])
def test_deprecated_null_and_unknown_finish_reasons_are_incomplete_never_success(finish):
    body = envelope(message(FINAL_TEXT), finish)

    assert complete(adapter_for(body)[0]).completion_kind == "incomplete"


def test_a_missing_finish_reason_is_incomplete():
    body = envelope(message(FINAL_TEXT), "stop")
    del body["choices"][0]["finish_reason"]

    assert complete(adapter_for(body)[0]).completion_kind == "incomplete"


def test_stop_without_payload_and_without_refusal_is_incomplete():
    assert complete(adapter_for(FIXTURES["no_payload"])[0]).completion_kind == "incomplete"


# ---- envelope and one choice ---------------------------------------------------------------


def test_more_than_one_choice_is_rejected_even_if_the_first_is_valid():
    first = {"index": 0, "message": message(FINAL_TEXT), "finish_reason": "stop"}
    body = envelope(None, None, choices=[first, {**first, "index": 1}])

    with pytest.raises(AgentError) as error:
        complete(adapter_for(body)[0])

    assert error.value.category is ErrorCategory.FORMAT


@pytest.mark.parametrize("choices", [[], None, {}, "x", [None], [{}], [{"finish_reason": "stop"}],
                                     [{"message": "text", "finish_reason": "stop"}]])
def test_a_missing_or_malformed_choices_envelope_is_a_format_error(choices):
    body = envelope(None, None, choices=choices)
    if choices is None:
        del body["choices"]

    with pytest.raises(AgentError) as error:
        complete(adapter_for(body)[0])

    assert error.value.category is ErrorCategory.FORMAT


@pytest.mark.parametrize("raw", [b"", b"not json", b"[]", b'"x"', b"null", b"\xff\xfe",
                                 b'{"choices": '])
def test_a_body_that_is_not_a_json_object_is_a_format_error(raw):
    with pytest.raises(AgentError) as error:
        complete(adapter_for(raw)[0])

    assert error.value.category is ErrorCategory.FORMAT


def test_a_malformed_envelope_error_does_not_echo_the_body():
    raw = f'{{"choices": "{LEAK}"}}'.encode()

    with pytest.raises(AgentError) as error:
        complete(adapter_for(raw)[0])

    assert LEAK not in f"{error.value} {error.value!r}"


# ---- usage ---------------------------------------------------------------------------------


def test_usage_is_taken_from_prompt_and_completion_tokens():
    assert complete(adapter_for(FIXTURES["final"])[0]).usage == Usage(11, 7)


def test_missing_usage_is_unknown_not_zero():
    body = envelope(message(FINAL_TEXT), "stop", usage=None)

    assert complete(adapter_for(body)[0]).usage == Usage(None, None)


def test_partly_missing_usage_keeps_the_known_half():
    body = envelope(message(FINAL_TEXT), "stop", usage={"prompt_tokens": 5})

    assert complete(adapter_for(body)[0]).usage == Usage(5, None)


@pytest.mark.parametrize("value", [-1, "7", 7.5, True, None])
def test_a_count_that_is_not_a_non_negative_int_is_unknown(value):
    body = envelope(message(FINAL_TEXT), "stop",
                    usage={"prompt_tokens": value, "completion_tokens": 3})

    assert complete(adapter_for(body)[0]).usage == Usage(None, 3)


def test_a_zero_count_stays_zero():
    body = envelope(message(FINAL_TEXT), "stop",
                    usage={"prompt_tokens": 0, "completion_tokens": 0})

    assert complete(adapter_for(body)[0]).usage == Usage(0, 0)


def test_usage_that_is_not_an_object_is_unknown():
    body = envelope(message(FINAL_TEXT), "stop", usage="many")

    assert complete(adapter_for(body)[0]).usage == Usage(None, None)


# ---- HTTP errors ---------------------------------------------------------------------------

STATUS_CATEGORY = [
    (401, ErrorCategory.AUTH), (403, ErrorCategory.AUTH),
    (408, ErrorCategory.UNAVAILABLE), (429, ErrorCategory.LIMIT),
    (500, ErrorCategory.UNAVAILABLE), (502, ErrorCategory.UNAVAILABLE),
    (503, ErrorCategory.UNAVAILABLE), (504, ErrorCategory.UNAVAILABLE),
    (402, ErrorCategory.PAYMENT_REQUIRED),
    (400, ErrorCategory.FORMAT), (404, ErrorCategory.FORMAT), (409, ErrorCategory.FORMAT),
    (413, ErrorCategory.FORMAT), (422, ErrorCategory.FORMAT),
]


@pytest.mark.parametrize(("status", "category"), STATUS_CATEGORY)
def test_http_status_maps_to_an_existing_error_category(status, category):
    body = {"error": {"message": LEAK, "type": "t", "code": "c"}}

    with pytest.raises(AgentError) as error:
        complete(adapter_for(body, status=status)[0])

    assert error.value.category is category
    assert error.value.api_error_status == status


@pytest.mark.parametrize("status", [400, 401, 429, 500])
def test_an_http_error_never_carries_the_response_body_or_its_message(status):
    body = {"error": {"message": LEAK, "type": LEAK, "code": LEAK, "param": LEAK}}

    with pytest.raises(AgentError) as error:
        complete(adapter_for(body, status=status)[0])

    text = f"{error.value} {error.value!r} {error.value.args} {error.value.subtype}"
    assert LEAK not in text and error.value.__cause__ is None


@pytest.mark.parametrize("raises", [TimeoutError("x " + LEAK), ConnectionError(LEAK),
                                    OSError(LEAK)])
def test_a_timeout_or_connection_failure_is_unavailable_without_the_original_text(raises):
    adapter, transport = adapter_for({}, raises=raises)

    with pytest.raises(AgentError) as error:
        complete(adapter)

    assert error.value.category is ErrorCategory.UNAVAILABLE
    assert LEAK not in f"{error.value} {error.value!r}" and error.value.__cause__ is None
    assert len(transport.calls) == 1


# ---- the 1 MiB wire limit ------------------------------------------------------------------


def padded(total):
    raw = json.dumps(FIXTURES["final"]).encode()
    return raw + b" " * (total - len(raw))


def test_a_wire_response_over_one_mib_is_rejected_before_parsing(monkeypatch):
    raw = padded(MIB + 1)

    def forbidden(*args, **kwargs):
        raise AssertionError("parsed an oversized response")

    adapter, _ = adapter_for(raw)
    monkeypatch.setattr(json, "loads", forbidden)

    with pytest.raises(AgentError) as error:
        complete(adapter)

    assert error.value.category is ErrorCategory.FORMAT


def test_a_wire_response_of_exactly_one_mib_is_accepted():
    assert complete(adapter_for(padded(MIB))[0]).completion_kind == "final"


def test_the_size_limit_applies_to_error_bodies_too():
    adapter, _ = adapter_for(b"x" * (MIB + 1), status=500)

    with pytest.raises(AgentError) as error:
        complete(adapter)

    assert error.value.category in (ErrorCategory.UNAVAILABLE, ErrorCategory.FORMAT)
