"""The Gemini API driver (E5 task 28): a `GeminiApiAdapter(model, transport)` LLMAdapter.

No network, no SDK and no key: the adapter gets an injected `transport` called as
`transport(url=..., headers=..., body=..., timeout=...)` that answers `(status, headers, body)`.

Provenance. The wire fixtures are SYNTHETIC; no real response was recorded. They follow the
official Gemini API docs read on 2026-12-09:
- https://ai.google.dev/api/generate-content (redirects to
  https://aistudio.google.com/api-reference/generate-content): `POST
  /v1beta/models/{model}:generateContent`; request `contents`, `systemInstruction`, `tools`
  (`functionDeclarations[]` with `name`, `description`, `parameters` or `parametersJsonSchema`; the
  Tool object also has `codeExecution`, `googleSearch`, `urlContext`, ...), `generationConfig`
  (`candidateCount`, `responseMimeType`, `responseJsonSchema`, `thinkingConfig`); `Content.role`
  is "user" or "model"; Part has `text`, `functionCall` {`name`, `id` (optional), `args`},
  `functionResponse` {`name`, `response`, `id` (optional)}, `thought`, `thoughtSignature`;
  response `candidates[]` with `finishReason` (STOP, MAX_TOKENS, SAFETY, RECITATION, LANGUAGE,
  OTHER, BLOCKLIST, PROHIBITED_CONTENT, SPII, MALFORMED_FUNCTION_CALL, IMAGE_SAFETY,
  IMAGE_PROHIBITED_CONTENT, UNEXPECTED_TOOL_CALL, TOO_MANY_TOOL_CALLS, MISSING_THOUGHT_SIGNATURE,
  MALFORMED_RESPONSE, ...), `promptFeedback.blockReason` (SAFETY, OTHER, BLOCKLIST,
  PROHIBITED_CONTENT, IMAGE_SAFETY), `usageMetadata` (`promptTokenCount`,
  `cachedContentTokenCount`, `candidatesTokenCount`, `toolUsePromptTokenCount`,
  `thoughtsTokenCount`, `totalTokenCount`).
- https://ai.google.dev/gemini-api/docs/structured-output (-> aistudio.google.com/docs/...):
  supported schema keywords are type, title, description, properties, required,
  additionalProperties, enum, format, minimum, maximum, items, prefixItems, minItems, maxItems;
  minLength, maxLength, minProperties, maxProperties, uniqueItems, contains are silently
  STRIPPED by the service.
- https://ai.google.dev/gemini-api/docs/rate-limits: limits are per project; 429 RESOURCE_EXHAUSTED.

Conservative readings where the docs are unclear (each pinned below, listed in the QA report):
1. Schema: `generationConfig.responseJsonSchema` (the documented field), the schema unchanged; a
   schema that uses a keyword outside the supported list is refused (FORMAT) before any request,
   because the service would drop it silently.
2. Tools: `parametersJsonSchema` (keeps `additionalProperties`), strict-compatible schemas only
   (as the OpenAI driver), no `toolConfig`, nothing but `functionDeclarations`.
3. A functionResponse is sent in a content with role "user" (the page says role is "user" or
   "model"; one passage mentions "function"). Its `response` object is {"result": <content str>}.
4. The usage of a call is promptTokenCount in and candidatesTokenCount + thoughtsTokenCount out
   (thoughts are billed as output and are not part of candidatesTokenCount; cached tokens are a
   subset of the prompt count and are NOT added). An unreadable count is unknown, never 0.
5. A functionCall may have no `id`: the adapter issues "gemini-call-<n>", n counting from 1 over
   the life of the adapter, never sends such an id to Google, and echoes a real id unchanged. A
   `thoughtSignature` of a functionCall part is kept by the adapter per call id and put back on
   that part when the history is replayed (Gemini 3 needs it for function calling); it never
   appears in an LLMResponse.
6. Gemini has no stop reason for tool calls: STOP with functionCall parts is "tool_calls", whatever
   text is beside them. Text beside calls is never a final reply.
Assumed normalized input messages are those of tests/test_anthropic_messages.py.
"""
import json

import pytest
from llm_conformance import MESSAGES, TOOLS, VALID_REPLY, run_conformance

from application.agent import AgentError, ErrorCategory, Usage
from infrastructure.llm.adapter import LLMResponse
from infrastructure.llm.gemini_api import GeminiApiAdapter
from infrastructure.llm.review_reply import REVIEW_REPLY_SCHEMA

SECRET = "AIzaSy-SECRET-sentinel"
LEAK = "LEAKED-provider-body-text"
MODEL = "gemini-test-model"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
FINAL_TEXT = json.dumps(VALID_REPLY)
OK_HEADERS = {"content-type": "application/json"}
MAX_WIRE = 1024 * 1024
USAGE = {"promptTokenCount": 120, "candidatesTokenCount": 30, "totalTokenCount": 150}


def text(value, **extra):
    return {"text": value, **extra}


def function_call(name="read_project_file", args=None, **extra):
    call = {"name": name, "args": {"path": "a.py"} if args is None else args}
    sibling = {key: extra.pop(key) for key in ("thoughtSignature",) if key in extra}
    call.update(extra)
    return {"functionCall": call, **sibling}


def candidate(finish, parts, **extra):
    body = {"content": {"role": "model", "parts": parts}, "index": 0}
    if finish is not None:
        body["finishReason"] = finish
    body.update(extra)
    return body


def reply(*candidates, usage=None, **extra):
    body = {"candidates": list(candidates), "modelVersion": MODEL, "responseId": "synthetic-1",
            "usageMetadata": USAGE if usage is None else usage}
    body.update(extra)
    return body


def single(finish, parts, usage=None):
    return reply(candidate(finish, parts), usage=usage)


SCENARIOS = {
    "final": single("STOP", [text(FINAL_TEXT)]),
    "tool_call": single("STOP", [function_call()]),
    "refusal": {"promptFeedback": {"blockReason": "SAFETY"},
                "usageMetadata": {"promptTokenCount": 120}},
    "refusal_with_valid_payload": single("SAFETY", [text(FINAL_TEXT)]),
    "truncated": single("MAX_TOKENS", [text('{"summary": "o')]),
    "unknown_completion": single("BRAND_NEW_REASON", [text(FINAL_TEXT)]),
    "no_payload": single("STOP", []),
    # Gemini has no stop reason that tells the two apart, so incompatible outputs are two
    # candidates, one of each kind.
    "final_and_tool_calls": reply(candidate("STOP", [text(FINAL_TEXT)]),
                                  candidate("STOP", [function_call()], index=1)),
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


def adapter_for(*answers, model=MODEL):
    transport = Transport(*answers)
    return GeminiApiAdapter(model=model, transport=transport), transport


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


def test_conformance_suite_passes_with_gemini_wire_fixtures():
    run_conformance(lambda scenario: adapter_for(ok(SCENARIOS[scenario]))[0])


# --- the endpoint and the model name ---------------------------------------------------------

def test_request_goes_to_the_generate_content_endpoint_of_the_model_with_the_timeout():
    call, _ = sent(timeout=12.5)

    assert call["url"] == URL
    assert call["timeout"] == 12.5
    assert isinstance(call["body"], bytes)


@pytest.mark.parametrize("model", ["gemini-3.8-flash", "gemini-2.5-flash-lite", "gemma-3-27b-it",
                                   "a", "x" * 64])
def test_a_safe_model_name_is_put_in_the_path(model):
    adapter, transport = adapter_for(ok(SCENARIOS["final"]), model=model)

    complete(adapter)

    assert transport.calls[0]["url"] == (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent")


@pytest.mark.parametrize("model", [
    "", "Gemini-Flash", "gemini flash", "gemini/flash", "models/gemini-flash", "gemini:flash",
    "gemini?key=1", "gemini#x", "gemini%2Fx", "..", "a..b", ".hidden", "-lead", "gemini_flash",
    "gemini\n", "gemini-é", "x" * 65, None, 7, "gemini@evil.example"])
def test_an_unsafe_model_name_is_refused_when_the_adapter_is_built_without_echoing_it(model):
    with pytest.raises(AgentError) as denied:
        GeminiApiAdapter(model=model, transport=Transport(ok(SCENARIOS["final"])))

    assert denied.value.category is ErrorCategory.POLICY
    assert "evil" not in str(denied.value) and "flash" not in str(denied.value)


def test_request_headers_are_json_only_and_the_key_is_nowhere(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    call, _ = sent()

    assert {k.lower(): v for k, v in call["headers"].items()} == {
        "content-type": "application/json"}
    assert SECRET not in json.dumps(call["headers"]) and SECRET.encode() not in call["body"]
    assert SECRET not in call["url"] and "key=" not in call["url"] and "?" not in call["url"]


# --- request body ----------------------------------------------------------------------------

def test_body_has_exactly_the_documented_top_level_fields_and_no_model_or_builtin_tool():
    _, body = sent()

    assert set(body) == {"contents", "systemInstruction", "generationConfig", "tools"}


def test_system_messages_become_the_system_instruction_and_the_rest_are_contents():
    _, body = sent()

    assert body["systemInstruction"] == {"parts": [{"text": "You review."}]}
    assert body["contents"] == [{"role": "user", "parts": [{"text": "Go."}]}]


def test_several_system_messages_are_joined_and_none_means_no_system_instruction():
    _, body = sent(messages=[{"role": "system", "content": "A"}, {"role": "system",
                                                                  "content": "B"}] + MESSAGES[1:])
    assert body["systemInstruction"] == {"parts": [{"text": "A\n\nB"}]}

    _, body = sent(messages=MESSAGES[1:])
    assert "systemInstruction" not in body


def test_generation_config_asks_for_one_json_candidate_under_the_response_schema_unchanged():
    _, body = sent()
    config = body["generationConfig"]

    assert config["responseMimeType"] == "application/json"
    assert config["responseJsonSchema"] == REVIEW_REPLY_SCHEMA
    assert config["candidateCount"] == 1
    assert type(config["maxOutputTokens"]) is int and config["maxOutputTokens"] > 0
    assert "responseSchema" not in config and "thinkingConfig" not in config


def test_the_response_schema_is_not_mutated_by_the_conversion():
    before = json.dumps(REVIEW_REPLY_SCHEMA, sort_keys=True)
    sent()

    assert json.dumps(REVIEW_REPLY_SCHEMA, sort_keys=True) == before


@pytest.mark.parametrize("keyword", [
    {"pattern": "^a"}, {"minLength": 1}, {"maxLength": 9}, {"uniqueItems": True},
    {"oneOf": [{"type": "string"}]}, {"anyOf": [{"type": "string"}]}, {"$ref": "#/x"},
    {"allOf": []}, {"not": {}}, {"default": "x"}, {"minProperties": 1}])
def test_a_schema_with_a_keyword_the_service_would_strip_or_lacks_is_refused_before_any_call(
        keyword):
    schema = {"type": "object", "additionalProperties": False, "required": ["summary"],
              "properties": {"summary": {"type": "string", **keyword}}}
    adapter, transport = adapter_for(ok(SCENARIOS["final"]))

    with pytest.raises(AgentError) as error:
        complete(adapter, schema=schema)

    assert error.value.category is ErrorCategory.FORMAT
    assert transport.calls == [] and "pattern" not in str(error.value)


def test_tools_are_function_declarations_only_with_json_schema_parameters():
    _, body = sent()

    assert body["tools"] == [{"functionDeclarations": [{
        "name": "read_project_file", "description": "Read a file.",
        "parametersJsonSchema": TOOLS[0]["parameters"]}]}]
    assert "toolConfig" not in body


def test_several_tools_share_one_declarations_list_and_no_builtin_tool_key_ever_appears():
    other = {"name": "list_project_files", "description": "List.", "parameters": {
        "type": "object", "properties": {"prefix": {"type": "string"}},
        "required": ["prefix"], "additionalProperties": False}}
    _, body = sent(tools=TOOLS + [other])

    assert [d["name"] for d in body["tools"][0]["functionDeclarations"]] == [
        "read_project_file", "list_project_files"]
    for entry in body["tools"]:
        assert set(entry) == {"functionDeclarations"}
    dumped = json.dumps(body)
    for banned in ("codeExecution", "googleSearch", "urlContext", "googleMaps", "computerUse",
                   "fileSearch", "mcpServers", "googleSearchRetrieval"):
        assert banned not in dumped


@pytest.mark.parametrize("tools", [None, []])
def test_no_tools_means_no_tools_key(tools):
    _, body = sent(tools=tools)

    assert "tools" not in body and "toolConfig" not in body


@pytest.mark.parametrize("parameters", [
    {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
    {"type": "object", "properties": {"path": {"type": "string"}}, "required": [],
     "additionalProperties": False},
    {"type": "object", "properties": {"a": {"type": "string"}, "b": {"type": "string"}},
     "required": ["a"], "additionalProperties": False},
    {"type": "string"}])
def test_a_tool_schema_that_is_not_strict_compatible_is_refused_before_any_call(parameters):
    adapter, transport = adapter_for(ok(SCENARIOS["final"]))
    tools = [{"name": "t", "description": "d", "parameters": parameters}]

    with pytest.raises(AgentError) as error:
        complete(adapter, tools=tools)

    assert error.value.category is ErrorCategory.FORMAT and transport.calls == []


def test_tool_round_replays_calls_and_returns_results_in_one_user_content():
    calls = [function_call("read_project_file", {"path": "a.py"}, thoughtSignature="sig-A"),
             function_call("read_project_file", {"path": "b.py"})]
    adapter, transport = adapter_for(ok(single("STOP", calls)), ok(SCENARIOS["final"]))
    first = complete(adapter)
    history = MESSAGES + [
        {"role": "assistant", "content": "Looking.",
         "tool_calls": [{"id": c.id, "name": c.name, "arguments": c.arguments}
                        for c in first.tool_calls]},
        {"role": "tool", "tool_call_id": first.tool_calls[0].id, "content": '{"ok": true}'},
        {"role": "tool", "tool_call_id": first.tool_calls[1].id, "content": '{"ok": false}'}]

    complete(adapter, messages=history)
    body = json.loads(transport.calls[1]["body"])

    assert body["contents"] == [
        {"role": "user", "parts": [{"text": "Go."}]},
        {"role": "model", "parts": [
            {"text": "Looking."},
            {"functionCall": {"name": "read_project_file", "args": {"path": "a.py"}},
             "thoughtSignature": "sig-A"},
            {"functionCall": {"name": "read_project_file", "args": {"path": "b.py"}}}]},
        {"role": "user", "parts": [
            {"functionResponse": {"name": "read_project_file",
                                  "response": {"result": '{"ok": true}'}}},
            {"functionResponse": {"name": "read_project_file",
                                  "response": {"result": '{"ok": false}'}}}]}]


def test_a_real_function_call_id_is_echoed_in_the_call_and_in_its_response():
    history = MESSAGES + [
        {"role": "assistant", "content": None,
         "tool_calls": [{"id": "fc_9", "name": "list_project_files",
                         "arguments": {"prefix": "a", "offset": 0, "limit": 5}}]},
        {"role": "tool", "tool_call_id": "fc_9", "content": "{}"}]
    _, body = sent(messages=history)

    assert body["contents"][1:] == [
        {"role": "model", "parts": [{"functionCall": {
            "id": "fc_9", "name": "list_project_files",
            "args": {"prefix": "a", "offset": 0, "limit": 5}}}]},
        {"role": "user", "parts": [{"functionResponse": {
            "id": "fc_9", "name": "list_project_files", "response": {"result": "{}"}}}]}]


def test_an_assistant_text_reply_is_a_model_content():
    _, body = sent(messages=MESSAGES + [{"role": "assistant", "content": "Done."},
                                        {"role": "user", "content": "Again."}])

    assert body["contents"][1:] == [{"role": "model", "parts": [{"text": "Done."}]},
                                    {"role": "user", "parts": [{"text": "Again."}]}]


def test_a_tool_result_without_a_matching_call_is_a_format_error_before_any_call():
    adapter, transport = adapter_for(ok(SCENARIOS["final"]))

    with pytest.raises(AgentError) as error:
        complete(adapter, messages=MESSAGES + [
            {"role": "tool", "tool_call_id": "nobody", "content": "x"}])

    assert error.value.category is ErrorCategory.FORMAT and transport.calls == []


def test_an_unknown_message_role_is_a_format_error():
    with pytest.raises(AgentError) as error:
        sent(messages=MESSAGES + [{"role": "function", "content": "x"}])

    assert error.value.category is ErrorCategory.FORMAT


# --- the Gemini normalization table ----------------------------------------------------------

def test_stop_with_an_object_text_is_final():
    response = respond(SCENARIOS["final"])

    assert (response.completion_kind, json.loads(response.text)) == ("final", VALID_REPLY)
    assert response.tool_calls == ()


def test_text_parts_are_joined_and_thought_parts_are_never_part_of_the_reply():
    half = len(FINAL_TEXT) // 2
    response = respond(single("STOP", [text("let me think", thought=True),
                                       text(FINAL_TEXT[:half]), text(FINAL_TEXT[half:])]))

    assert (response.completion_kind, response.text) == ("final", FINAL_TEXT)


def test_only_thought_text_is_no_payload_and_incomplete():
    assert respond(single("STOP", [text(FINAL_TEXT, thought=True)])).completion_kind == (
        "incomplete")


def test_function_call_parts_become_tool_calls_with_synthesized_ids_in_order():
    response = respond(single("STOP", [function_call("read_project_file", {"path": "a.py"}),
                                       function_call("list_project_files",
                                                     {"prefix": "", "offset": 0, "limit": 10})]))

    assert response.completion_kind == "tool_calls"
    assert [(c.id, c.name, c.arguments) for c in response.tool_calls] == [
        ("gemini-call-1", "read_project_file", {"path": "a.py"}),
        ("gemini-call-2", "list_project_files", {"prefix": "", "offset": 0, "limit": 10})]


def test_synthesized_ids_are_unique_over_the_life_of_the_adapter_and_repeatable_for_a_new_one():
    answers = [ok(single("STOP", [function_call(), function_call()]))] * 2
    adapter, _ = adapter_for(*answers)
    first, second = complete(adapter), complete(adapter)

    assert [c.id for c in first.tool_calls + second.tool_calls] == [
        "gemini-call-1", "gemini-call-2", "gemini-call-3", "gemini-call-4"]
    again, _ = adapter_for(*answers)
    assert [c.id for c in complete(again).tool_calls] == ["gemini-call-1", "gemini-call-2"]


def test_a_real_id_is_kept_and_a_missing_args_object_means_no_arguments():
    response = respond(single("STOP", [{"functionCall": {"id": "fc_7", "name": "t"}}]))

    assert [(c.id, c.name, c.arguments) for c in response.tool_calls] == [("fc_7", "t", {})]


@pytest.mark.parametrize("parts", [
    [text("Let me look at the file."), function_call()],
    [text(FINAL_TEXT), function_call()],  # even a valid ReviewReply beside a call is not final
    [function_call(), text(FINAL_TEXT)]])
def test_text_beside_a_function_call_is_not_a_final_reply(parts):
    response = respond(single("STOP", parts))

    assert response.completion_kind == "tool_calls"
    assert [call.name for call in response.tool_calls] == ["read_project_file"]


def test_the_thought_signature_never_reaches_the_response():
    response = respond(single("STOP", [function_call(thoughtSignature="sig-SECRET")]))

    assert "sig-SECRET" not in repr(response)


@pytest.mark.parametrize("call", [
    {"name": "", "args": {}}, {"args": {}}, {"name": "t", "args": "{}"},
    {"name": "t", "args": [1]}, {"name": 5, "args": {}}, {"id": "", "name": "t", "args": {}},
    {"id": 5, "name": "t", "args": {}}])
def test_a_malformed_function_call_is_a_format_error(call):
    with pytest.raises(AgentError) as error:
        respond(single("STOP", [{"functionCall": call}]))

    assert error.value.category is ErrorCategory.FORMAT


@pytest.mark.parametrize("part", [{"executableCode": {"language": "PYTHON", "code": "x"}},
                                  {"codeExecutionResult": {"outcome": "OUTCOME_OK"}},
                                  {"functionCall": "x"}, "text", 7])
def test_a_builtin_tool_part_or_a_malformed_part_is_a_format_error(part):
    with pytest.raises(AgentError) as error:
        respond(single("STOP", [part]))

    assert error.value.category is ErrorCategory.FORMAT


@pytest.mark.parametrize("block", [{"blockReason": "SAFETY"}, {"blockReason": "OTHER"},
                                   {"blockReason": "BLOCKLIST"},
                                   {"blockReason": "PROHIBITED_CONTENT"},
                                   {"blockReason": "IMAGE_SAFETY"}])
def test_a_blocked_prompt_is_a_refusal_with_or_without_candidates(block):
    bare = respond({"promptFeedback": block, "usageMetadata": {"promptTokenCount": 9}})
    with_text = respond(reply(candidate("STOP", [text(FINAL_TEXT)]), promptFeedback=block))

    for response in (bare, with_text):
        assert response.completion_kind == "refusal"
        assert response.text is None and response.tool_calls == ()
    assert bare.usage == Usage(9, None)


def test_an_unspecified_block_reason_does_not_block():
    response = respond(reply(candidate("STOP", [text(FINAL_TEXT)]),
                             promptFeedback={"blockReason": "BLOCK_REASON_UNSPECIFIED"}))

    assert response.completion_kind == "final"


@pytest.mark.parametrize("finish", ["SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT",
                                    "SPII", "IMAGE_SAFETY", "IMAGE_PROHIBITED_CONTENT"])
@pytest.mark.parametrize("parts", [[], [text(FINAL_TEXT)], [text("{{{ not json")],
                                   [text("x"), function_call()]])
def test_a_filtered_candidate_is_a_refusal_before_its_content_is_read(finish, parts):
    response = respond(single(finish, parts))

    assert response.completion_kind == "refusal"
    assert response.text is None and response.tool_calls == ()


def test_a_filtered_candidate_without_any_content_is_still_a_refusal():
    assert respond(reply({"finishReason": "SAFETY", "index": 0})).completion_kind == "refusal"


@pytest.mark.parametrize("parts", [[text(FINAL_TEXT)], [function_call()], []])
def test_max_tokens_is_incomplete_even_with_a_valid_payload_or_a_call(parts):
    response = respond(single("MAX_TOKENS", parts))

    assert response.completion_kind == "incomplete" and response.tool_calls == ()


@pytest.mark.parametrize("finish", [
    "FINISH_REASON_UNSPECIFIED", "LANGUAGE", "OTHER", "MALFORMED_FUNCTION_CALL",
    "UNEXPECTED_TOOL_CALL", "TOO_MANY_TOOL_CALLS", "MISSING_THOUGHT_SIGNATURE",
    "MALFORMED_RESPONSE", "BRAND_NEW_REASON", "stop", "", 7, None])
def test_other_unknown_and_missing_finish_reasons_are_incomplete_never_final(finish):
    for parts in ([text(FINAL_TEXT)], [function_call()]):
        response = respond(single(finish, parts))

        assert response.completion_kind == "incomplete" and response.tool_calls == ()


def test_stop_without_content_is_incomplete():
    assert respond(SCENARIOS["no_payload"]).completion_kind == "incomplete"
    assert respond(reply({"finishReason": "STOP", "index": 0})).completion_kind == "incomplete"


@pytest.mark.parametrize("candidates", [
    [], [candidate("STOP", [text(FINAL_TEXT)]), candidate("STOP", [text(FINAL_TEXT)], index=1)],
    "x", [1], [None]])
def test_not_exactly_one_candidate_is_a_format_error(candidates):
    with pytest.raises(AgentError) as error:
        respond({"candidates": candidates, "usageMetadata": USAGE})

    assert error.value.category is ErrorCategory.FORMAT


def test_two_candidates_are_rejected_even_when_the_first_one_is_a_refusal():
    with pytest.raises(AgentError):
        respond(reply(candidate("SAFETY", []), candidate("STOP", [text(FINAL_TEXT)], index=1)))


def test_the_final_and_tool_calls_scenario_is_a_protocol_error():
    with pytest.raises(AgentError):
        respond(SCENARIOS["final_and_tool_calls"])


# --- malformed envelope ----------------------------------------------------------------------

@pytest.mark.parametrize("body", [
    b"", b"not json", b"[]", b'"x"', b"null", b"\xff\xfe", b"{}",
    json.dumps({"usageMetadata": USAGE}).encode(),
    json.dumps({"candidates": [{"finishReason": "STOP", "content": "text"}]}).encode(),
    json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts": "x"}}]}).encode(),
    json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts": [1]}}]}).encode(),
    json.dumps({"promptFeedback": "blocked"}).encode(),
    json.dumps({"error": {"code": 400, "message": LEAK, "status": "INVALID_ARGUMENT"}}).encode(),
])
def test_a_malformed_envelope_is_a_format_error_without_the_body(body):
    adapter, _ = adapter_for((200, OK_HEADERS, body))

    with pytest.raises(AgentError) as error:
        complete(adapter)

    assert error.value.category is ErrorCategory.FORMAT
    assert LEAK not in str(error.value) and repr(body[:8]) not in str(error.value)


# --- usage -----------------------------------------------------------------------------------

def test_usage_is_prompt_in_and_candidates_plus_thoughts_out():
    usage = {"promptTokenCount": 100, "cachedContentTokenCount": 40, "candidatesTokenCount": 20,
             "thoughtsTokenCount": 7, "toolUsePromptTokenCount": 3, "totalTokenCount": 127}

    assert respond(single("STOP", [text(FINAL_TEXT)], usage)).usage == Usage(100, 27)


def test_cached_tokens_are_a_part_of_the_prompt_count_and_not_added_again():
    usage = {"promptTokenCount": 10, "cachedContentTokenCount": 300, "candidatesTokenCount": 5}

    assert respond(single("STOP", [text(FINAL_TEXT)], usage)).usage == Usage(10, 5)


def test_a_model_without_thinking_has_no_thoughts_and_its_output_is_the_candidates():
    usage = {"promptTokenCount": 8, "candidatesTokenCount": 2}

    assert respond(single("STOP", [text(FINAL_TEXT)], usage)).usage == Usage(8, 2)


@pytest.mark.parametrize("usage, expected", [
    ({}, Usage(None, None)),
    ({"candidatesTokenCount": 4}, Usage(None, 4)),
    ({"promptTokenCount": 4}, Usage(4, None)),
    ({"promptTokenCount": 4, "thoughtsTokenCount": 9}, Usage(4, None)),  # output unknown
    ({"promptTokenCount": "12", "candidatesTokenCount": -1}, Usage(None, None)),
    ({"promptTokenCount": True, "candidatesTokenCount": 1.5}, Usage(None, None)),
    ({"promptTokenCount": 3, "candidatesTokenCount": 2, "thoughtsTokenCount": "x"},
     Usage(3, None)),
    ({"promptTokenCount": 0, "candidatesTokenCount": 0}, Usage(0, 0)),
])
def test_missing_or_invalid_usage_is_unknown_not_zero(usage, expected):
    assert respond(single("STOP", [text(FINAL_TEXT)], usage)).usage == expected


@pytest.mark.parametrize("usage", [None, "x", [1]])
def test_a_response_without_a_usable_usage_object_has_unknown_usage(usage):
    payload = single("STOP", [text(FINAL_TEXT)])
    if usage is None:
        del payload["usageMetadata"]
    else:
        payload["usageMetadata"] = usage

    assert respond(payload).usage == Usage(None, None)


# --- HTTP errors, timeouts, no secret, no retries --------------------------------------------

def failing(status, headers=None):
    body = json.dumps({"error": {"code": status, "message": LEAK,
                                 "status": "RESOURCE_EXHAUSTED"}}).encode()
    adapter, transport = adapter_for((status, headers or OK_HEADERS, body))
    with pytest.raises(AgentError) as error:
        complete(adapter)
    return error.value, transport


@pytest.mark.parametrize("status, category", [
    (401, ErrorCategory.AUTH), (403, ErrorCategory.AUTH),
    (408, ErrorCategory.UNAVAILABLE), (429, ErrorCategory.LIMIT),
    (500, ErrorCategory.UNAVAILABLE), (502, ErrorCategory.UNAVAILABLE),
    (503, ErrorCategory.UNAVAILABLE), (504, ErrorCategory.UNAVAILABLE),
    (400, ErrorCategory.FORMAT), (413, ErrorCategory.FORMAT),
])
def test_http_errors_map_to_the_existing_categories(status, category):
    error, _ = failing(status)

    assert error.category is category
    assert error.api_error_status == status


def test_a_free_tier_quota_error_is_a_limit_by_its_status_with_the_retry_after_hint():
    error, _ = failing(429, {"Retry-After": "7"})

    assert error.category is ErrorCategory.LIMIT and error.retry_after == 7


@pytest.mark.parametrize("status", [301, 404, 409, 418])
def test_other_statuses_are_terminal(status):
    error, _ = failing(status)

    assert error.category not in (ErrorCategory.LIMIT, ErrorCategory.UNAVAILABLE)
    assert error.api_error_status == status


@pytest.mark.parametrize("status", [400, 401, 403, 404, 408, 429, 500, 503])
def test_errors_never_carry_the_provider_body_or_a_secret(status, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    error, _ = failing(status, {"x-goog-request-id": LEAK, "retry-after": "5"})

    assert LEAK not in str(error) and LEAK not in repr(error) and SECRET not in str(error)
    assert "RESOURCE_EXHAUSTED" not in str(error)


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
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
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
