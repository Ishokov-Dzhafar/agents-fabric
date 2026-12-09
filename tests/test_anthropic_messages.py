"""The Anthropic Messages driver (structured outputs task 005, EC-04 and EC-05 for Claude).

No network, no SDK and no key: the adapter gets an injected `transport` that is called as
`transport(url=..., headers=..., body=..., timeout=...)` and answers `(status, headers, body)`.
The wire fixtures below are SYNTHETIC. Provenance: they follow the public Anthropic Messages API
reference (response object with `content` blocks, `stop_reason`, `usage`; request with `system`,
`messages`, `tools[].input_schema`, `strict`, `output_config.format`; `tool_result` blocks with
`tool_use_id`) and the stop-reasons guide; no real response was recorded.

Assumed normalized input messages (the tool loop does not exist yet): `{"role": "system"|"user",
"content": str}`, an assistant message `{"role": "assistant", "content": str | None,
"tool_calls": [{"id", "name", "arguments"}]}` and a tool message
`{"role": "tool", "tool_call_id": str, "content": str}`.
"""
import json

import pytest
from llm_conformance import MESSAGES, TOOLS, VALID_REPLY, run_conformance

from application.agent import AgentError, ErrorCategory, Usage
from infrastructure.llm.adapter import LLMResponse
from infrastructure.llm.anthropic_messages import AnthropicMessagesAdapter
from infrastructure.llm.review_reply import REVIEW_REPLY_SCHEMA

SECRET = "sk-ant-api03-SECRET-sentinel"
LEAK = "LEAKED-provider-body-text"
FINAL_TEXT = json.dumps(VALID_REPLY)
OK_HEADERS = {"content-type": "application/json"}
MAX_WIRE = 1024 * 1024


def message(stop_reason, content, usage=None, **extra):
    body = {"id": "msg_01SyntheticFixture", "type": "message", "role": "assistant",
            "model": "claude-test-model", "content": content, "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": usage if usage is not None else {"input_tokens": 120, "output_tokens": 30}}
    body.update(extra)
    return body


def text(value):
    return {"type": "text", "text": value}


def tool_use(call_id="toolu_01A", name="read_project_file", arguments=None):
    return {"type": "tool_use", "id": call_id, "name": name,
            "input": {"path": "a.py"} if arguments is None else arguments}


SCENARIOS = {
    "final": message("end_turn", [text(FINAL_TEXT)]),
    "tool_call": message("tool_use", [tool_use()]),
    "refusal": message("refusal", []),
    "refusal_with_valid_payload": message("refusal", [text(FINAL_TEXT)]),
    "truncated": message("max_tokens", [text('{"summary": "o')]),
    "unknown_completion": message("brand_new_reason", [text(FINAL_TEXT)]),
    "no_payload": message("end_turn", []),
    "final_and_tool_calls": message("end_turn", [text(FINAL_TEXT), tool_use()]),
}


class Transport:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append({"url": url, "headers": headers, "body": body, "timeout": timeout})
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, BaseException):
            raise answer
        return answer


def ok(payload):
    return (200, OK_HEADERS, json.dumps(payload).encode())


def adapter_for(*answers):
    transport = Transport(*answers)
    return AnthropicMessagesAdapter(model="claude-test-model", transport=transport), transport


def complete(adapter, messages=MESSAGES, schema=REVIEW_REPLY_SCHEMA, tools=TOOLS, timeout=30.0):
    return adapter.complete(messages, schema, tools, timeout)


def respond(payload, **call):
    adapter, _ = adapter_for(ok(payload))
    return complete(adapter, **call)


def sent(messages=MESSAGES, tools=TOOLS, schema=REVIEW_REPLY_SCHEMA, timeout=30.0):
    adapter, transport = adapter_for(ok(SCENARIOS["final"]))
    complete(adapter, messages, schema, tools, timeout)
    (call,) = transport.calls
    return call, json.loads(call["body"])


def test_conformance_suite_passes_with_anthropic_wire_fixtures():
    run_conformance(lambda scenario: adapter_for(ok(SCENARIOS[scenario]))[0])


# --- request ---------------------------------------------------------------------------------

def test_request_goes_to_the_messages_endpoint_with_the_timeout():
    call, _ = sent(timeout=12.5)

    assert call["url"] == "https://api.anthropic.com/v1/messages"
    assert call["timeout"] == 12.5
    assert isinstance(call["body"], bytes)


def test_request_headers_carry_version_and_json_but_no_secret(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    call, _ = sent()
    headers = {key.lower(): value for key, value in call["headers"].items()}

    assert headers["anthropic-version"] == "2023-06-01"
    assert headers["content-type"] == "application/json"
    assert "x-api-key" not in headers and "authorization" not in headers
    assert SECRET not in json.dumps(call["headers"]) and SECRET.encode() not in call["body"]


def test_body_has_model_and_a_positive_max_tokens():
    _, body = sent()

    assert body["model"] == "claude-test-model"
    assert type(body["max_tokens"]) is int and body["max_tokens"] > 0


def test_system_messages_become_the_system_prompt_and_the_rest_are_messages():
    _, body = sent()

    assert body["system"] == "You review."
    assert body["messages"] == [{"role": "user", "content": "Go."}]


def test_the_response_schema_goes_to_output_config_format_unchanged():
    _, body = sent()

    assert body["output_config"] == {"format": {"type": "json_schema",
                                                "schema": REVIEW_REPLY_SCHEMA}}



def test_tools_use_input_schema_and_strict_without_server_tools_or_thinking():
    _, body = sent()

    assert body["tools"] == [{"name": "read_project_file", "description": "Read a file.",
                              "input_schema": TOOLS[0]["parameters"], "strict": True}]
    assert "thinking" not in body
    assert all("type" not in tool for tool in body["tools"])


@pytest.mark.parametrize("tools", [None, []])
def test_no_tools_means_no_tools_key(tools):
    _, body = sent(tools=tools)

    assert "tools" not in body


def test_tool_round_returns_results_in_a_user_message_after_the_assistant_content():
    history = MESSAGES + [
        {"role": "assistant", "content": "Looking.",
         "tool_calls": [{"id": "toolu_01A", "name": "read_project_file",
                         "arguments": {"path": "a.py"}},
                        {"id": "toolu_02B", "name": "read_project_file",
                         "arguments": {"path": "b.py"}}]},
        {"role": "tool", "tool_call_id": "toolu_01A", "content": '{"ok": true}'},
        {"role": "tool", "tool_call_id": "toolu_02B", "content": '{"ok": false}'},
    ]
    _, body = sent(messages=history)

    assert body["messages"] == [
        {"role": "user", "content": "Go."},
        {"role": "assistant", "content": [
            {"type": "text", "text": "Looking."},
            {"type": "tool_use", "id": "toolu_01A", "name": "read_project_file",
             "input": {"path": "a.py"}},
            {"type": "tool_use", "id": "toolu_02B", "name": "read_project_file",
             "input": {"path": "b.py"}}]},
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "toolu_01A", "content": '{"ok": true}'},
            {"type": "tool_result", "tool_use_id": "toolu_02B", "content": '{"ok": false}'}]},
    ]


def test_assistant_tool_calls_without_text_have_only_tool_use_blocks():
    history = MESSAGES + [
        {"role": "assistant", "content": None,
         "tool_calls": [{"id": "toolu_01A", "name": "list_project_files",
                         "arguments": {"prefix": "a", "offset": 0, "limit": 5}}]},
        {"role": "tool", "tool_call_id": "toolu_01A", "content": "{}"}]
    _, body = sent(messages=history)

    assert body["messages"][1] == {"role": "assistant", "content": [
        {"type": "tool_use", "id": "toolu_01A", "name": "list_project_files",
         "input": {"prefix": "a", "offset": 0, "limit": 5}}]}
    assert body["messages"][2]["role"] == "user"


def test_an_unknown_message_role_is_a_format_error():
    with pytest.raises(AgentError) as error:
        sent(messages=MESSAGES + [{"role": "function", "content": "x"}])

    assert error.value.category is ErrorCategory.FORMAT


# --- the Anthropic table ---------------------------------------------------------------------

def test_end_turn_with_an_object_text_is_final():
    response = respond(SCENARIOS["final"])

    assert (response.completion_kind, json.loads(response.text)) == ("final", VALID_REPLY)
    assert response.tool_calls == ()


def test_tool_use_blocks_become_tool_calls_with_id_name_and_input_in_order():
    payload = message("tool_use", [tool_use("toolu_01A", "read_project_file", {"path": "a.py"}),
                                   tool_use("toolu_02B", "list_project_files",
                                            {"prefix": "", "offset": 0, "limit": 10})])
    response = respond(payload)

    assert response.completion_kind == "tool_calls"
    assert [(c.id, c.name, c.arguments) for c in response.tool_calls] == [
        ("toolu_01A", "read_project_file", {"path": "a.py"}),
        ("toolu_02B", "list_project_files", {"prefix": "", "offset": 0, "limit": 10})]


@pytest.mark.parametrize("content", [
    [text("Let me look at the file.")],
    [text(FINAL_TEXT)],  # even a valid ReviewReply beside a tool_use is not final
])
def test_text_beside_tool_use_is_not_a_final_reply(content):
    response = respond(message("tool_use", content + [tool_use()]))

    assert response.completion_kind == "tool_calls"
    assert [call.id for call in response.tool_calls] == ["toolu_01A"]


def test_tool_use_stop_without_a_tool_use_block_is_a_format_error():
    with pytest.raises(AgentError) as error:
        respond(message("tool_use", [text("no call here")]))

    assert error.value.category is ErrorCategory.FORMAT


def test_end_turn_with_a_final_text_and_a_tool_use_block_is_a_protocol_error():
    with pytest.raises(AgentError):
        respond(SCENARIOS["final_and_tool_calls"])


@pytest.mark.parametrize("content", [[], [text(FINAL_TEXT)], [text("{{{ not json")],
                                     [text("x"), tool_use()]])
def test_refusal_wins_before_the_candidate_is_read(content):
    response = respond(message("refusal", content))

    assert response.completion_kind == "refusal"
    assert response.text is None and response.tool_calls == ()


@pytest.mark.parametrize("reason", ["max_tokens", "model_context_window_exceeded"])
def test_length_and_context_overflow_are_incomplete(reason):
    response = respond(message(reason, [text(FINAL_TEXT)]))

    assert response.completion_kind == "incomplete"
    assert response.tool_calls == ()


@pytest.mark.parametrize("reason", ["pause_turn", "stop_sequence", None, "", "refusal2", 7])
def test_unsupported_null_and_unknown_stop_reasons_are_incomplete_never_final(reason):
    response = respond(message(reason, [text(FINAL_TEXT)]))

    assert response.completion_kind == "incomplete"


def test_end_turn_without_content_is_incomplete():
    assert respond(SCENARIOS["no_payload"]).completion_kind == "incomplete"


# --- malformed envelope ----------------------------------------------------------------------

@pytest.mark.parametrize("body", [
    b"", b"not json", b"[]", b'"x"', b"null", b"\xff\xfe",
    json.dumps({"type": "message"}).encode(),
    json.dumps({"type": "message", "stop_reason": "end_turn", "content": "text"}).encode(),
    json.dumps({"type": "message", "stop_reason": "end_turn", "content": [1]}).encode(),
    json.dumps({"type": "error", "error": {"type": "api_error", "message": LEAK}}).encode(),
])
def test_a_malformed_envelope_is_a_format_error_without_the_body(body):
    adapter, _ = adapter_for((200, OK_HEADERS, body))

    with pytest.raises(AgentError) as error:
        complete(adapter)

    assert error.value.category is ErrorCategory.FORMAT
    assert LEAK not in str(error.value) and repr(body[:8]) not in str(error.value)


@pytest.mark.parametrize("block", [
    {"type": "tool_use", "id": "", "name": "read_project_file", "input": {}},
    {"type": "tool_use", "id": "toolu_01A", "name": "", "input": {}},
    {"type": "tool_use", "id": "toolu_01A", "name": "read_project_file", "input": "{}"},
    {"type": "tool_use", "id": "toolu_01A", "name": "read_project_file"},
    {"type": "tool_use", "name": "read_project_file", "input": {}},
])
def test_a_malformed_tool_use_block_is_a_format_error(block):
    with pytest.raises(AgentError) as error:
        respond(message("tool_use", [block]))

    assert error.value.category is ErrorCategory.FORMAT


# --- usage -----------------------------------------------------------------------------------

def test_usage_comes_from_input_and_output_tokens():
    response = respond(message("end_turn", [text(FINAL_TEXT)],
                               {"input_tokens": 120, "output_tokens": 30}))

    assert response.usage == Usage(120, 30)


def test_cache_tokens_are_counted_once_in_the_input_total():
    usage = {"input_tokens": 10, "cache_creation_input_tokens": 200,
             "cache_read_input_tokens": 300, "output_tokens": 5,
             "cache_creation": {"ephemeral_5m_input_tokens": 150,
                                "ephemeral_1h_input_tokens": 50}}
    response = respond(message("end_turn", [text(FINAL_TEXT)], usage))

    assert response.usage == Usage(510, 5)


@pytest.mark.parametrize("usage, expected", [
    ({}, Usage(None, None)),
    ({"output_tokens": 4}, Usage(None, 4)),
    ({"input_tokens": 4}, Usage(4, None)),
    ({"input_tokens": "12", "output_tokens": -1}, Usage(None, None)),
    ({"input_tokens": True, "output_tokens": 1.5}, Usage(None, None)),
    ({"input_tokens": 0, "output_tokens": 0}, Usage(0, 0)),
])
def test_missing_or_invalid_usage_is_unknown_not_zero(usage, expected):
    response = respond(message("end_turn", [text(FINAL_TEXT)], usage))

    assert response.usage == expected


def test_a_response_without_a_usage_object_has_unknown_usage():
    payload = message("end_turn", [text(FINAL_TEXT)])
    del payload["usage"]

    assert respond(payload).usage == Usage(None, None)


# --- HTTP errors, timeouts, no secret, no retries --------------------------------------------

def failing(status, headers=None):
    body = json.dumps({"type": "error", "error": {"type": "x", "message": LEAK}}).encode()
    adapter, transport = adapter_for((status, headers or OK_HEADERS, body))
    with pytest.raises(AgentError) as error:
        complete(adapter)
    return error.value, transport


@pytest.mark.parametrize("status, category", [
    (401, ErrorCategory.AUTH), (403, ErrorCategory.AUTH),
    (408, ErrorCategory.UNAVAILABLE), (429, ErrorCategory.LIMIT),
    (500, ErrorCategory.UNAVAILABLE), (502, ErrorCategory.UNAVAILABLE),
    (503, ErrorCategory.UNAVAILABLE), (529, ErrorCategory.UNAVAILABLE),
    (400, ErrorCategory.FORMAT), (413, ErrorCategory.FORMAT),
])
def test_http_errors_map_to_the_existing_categories(status, category):
    error, _ = failing(status)

    assert error.category is category
    assert error.api_error_status == status


@pytest.mark.parametrize("status", [301, 404, 409, 418])
def test_other_statuses_are_terminal(status):
    error, _ = failing(status)

    assert error.category not in (ErrorCategory.LIMIT, ErrorCategory.UNAVAILABLE)
    assert error.api_error_status == status


@pytest.mark.parametrize("status", [400, 401, 403, 404, 408, 429, 500, 529])
def test_errors_never_carry_the_provider_body_or_a_secret(status, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    error, _ = failing(status, {"request-id": LEAK, "retry-after": "5"})

    assert LEAK not in str(error) and LEAK not in repr(error) and SECRET not in str(error)


@pytest.mark.parametrize("raised", [TimeoutError(LEAK), ConnectionError(LEAK), OSError(LEAK)])
def test_transport_failures_are_unavailable_errors_without_their_text(raised):
    adapter, transport = adapter_for(raised)

    with pytest.raises(AgentError) as error:
        complete(adapter)

    assert error.value.category is ErrorCategory.UNAVAILABLE
    assert LEAK not in str(error.value) and len(transport.calls) == 1


@pytest.mark.parametrize("answer", [ok(SCENARIOS["final"]), (500, OK_HEADERS, b"{}"),
                                    (429, {"retry-after": "1"}, b"{}"), TimeoutError()])
def test_there_is_exactly_one_transport_call_and_no_hidden_retry(answer):
    adapter, transport = adapter_for(answer)

    try:
        complete(adapter)
    except AgentError:
        pass

    assert len(transport.calls) == 1


def test_the_adapter_never_exposes_a_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    adapter, _ = adapter_for(ok(SCENARIOS["final"]))

    assert SECRET not in repr(adapter) and SECRET not in repr(vars(adapter))


# --- wire size -------------------------------------------------------------------------------

def padded(payload, size):
    raw = json.dumps(payload).encode()
    return raw + b" " * (size - len(raw))


def test_a_wire_response_over_one_mib_is_rejected_before_parsing():
    adapter, _ = adapter_for((200, OK_HEADERS, padded(SCENARIOS["final"], MAX_WIRE + 1)))

    with pytest.raises(AgentError) as error:
        complete(adapter)

    assert error.value.category is ErrorCategory.FORMAT


def test_a_wire_response_of_exactly_one_mib_is_accepted():
    adapter, _ = adapter_for((200, OK_HEADERS, padded(SCENARIOS["final"], MAX_WIRE)))

    assert isinstance(complete(adapter), LLMResponse)


def test_an_oversized_error_body_is_still_a_mapped_error():
    adapter, _ = adapter_for((503, OK_HEADERS, b"x" * (MAX_WIRE + 1)))

    with pytest.raises(AgentError) as error:
        complete(adapter)

    assert error.value.category is ErrorCategory.UNAVAILABLE
