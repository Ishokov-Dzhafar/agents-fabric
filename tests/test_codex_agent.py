"""Offline Codex CLI protocol checks. These do not qualify role permissions."""
import json

import pytest

from application.agent import AgentError, AgentResult, ErrorCategory, RoleSettings, Usage
from infrastructure import bootstrap
from infrastructure.llm import codex


def stream(*events):
    return "\n".join(json.dumps(event) for event in events)


START = {"type": "turn.started"}
MESSAGE = {"type": "item.completed", "item": {
    "id": "item_0", "type": "agent_message", "text": '{"summary":"done"}'}}
DONE = {"type": "turn.completed", "usage": {
    "input_tokens": 12, "cached_input_tokens": 5, "cache_write_input_tokens": 0,
    "output_tokens": 3, "reasoning_output_tokens": 1}}


def test_codex_command_is_explicit_and_keeps_the_prompt_one_argument(tmp_path):
    schema = tmp_path / "response schema.json"
    prompt = "--model injected\nprivate request"
    assert codex.exec_command(RoleSettings("gpt-fixture", "high"), schema, prompt) == [
        "codex", "--ask-for-approval", "never", "exec", "--ignore-user-config",
        "--ignore-rules", "--ephemeral", "--json", "--sandbox", "read-only",
        "--disable", "shell_tool", "-c", "agents.enabled=false",
        "-c", "features.multi_agent_v2=false", "--model", "gpt-fixture",
        "--output-schema", str(schema), "-c", 'model_reasoning_effort="high"', "--", prompt]


def test_an_unspecified_effort_is_left_to_the_client(tmp_path):
    command = codex.exec_command(RoleSettings("gpt-fixture"), tmp_path / "schema.json", "task")
    assert not any(argument.startswith("model_reasoning_effort=") for argument in command)
    assert command[-2:] == ["--", "task"]


def test_completed_turn_returns_the_final_object_and_known_usage():
    raw = stream({"type": "thread.started", "thread_id": "thread_fixture"}, START,
                 {"type": "item.started", "item": {"id": "item_0", "type": "reasoning"}},
                 {"type": "item.updated", "item": {"id": "item_0", "type": "reasoning"}},
                 {"type": "item.completed", "item": {
                     "id": "item_0", "type": "reasoning", "text": "private reasoning"}},
                 MESSAGE, DONE)
    assert codex.parse_reply(raw, 0) == AgentResult({"summary": "done"}, 15, Usage(12, 3))


@pytest.mark.parametrize("usage, expected", [
    (None, Usage()), ({}, Usage()),
    ({"input_tokens": True, "output_tokens": -1}, Usage()),
    ({"input_tokens": "12", "output_tokens": 0}, Usage(None, 0)),
    ({"input_tokens": 0, "output_tokens": None}, Usage(0, None)),
])
def test_unknown_usage_remains_unknown(usage, expected):
    raw = stream(START, MESSAGE, {"type": "turn.completed", "usage": usage})
    result = codex.parse_reply(raw, 0)
    assert result.usage == expected
    assert result.tokens == (expected.input_tokens or 0) + (expected.output_tokens or 0)


@pytest.mark.parametrize("events", [
    (), (START,), (START, MESSAGE), (START, DONE), (MESSAGE, DONE),
    (START, START, MESSAGE, DONE),
    (START, MESSAGE, DONE, DONE), (START, MESSAGE, DONE, MESSAGE),
    (START, {"type": "thread.started", "thread_id": "thread_fixture"}, MESSAGE, DONE),
    (START, MESSAGE, {"type": "turn.completed", "usage": [1]}),
    (START, {"type": "item.completed", "item": None}, DONE),
    (START, {"type": "unknown"}, MESSAGE, DONE),
    (START, [], MESSAGE, DONE),
])
def test_incomplete_or_ambiguous_stream_is_rejected(events):
    with pytest.raises(AgentError) as caught:
        codex.parse_reply(stream(*events), 0)
    assert caught.value.category is ErrorCategory.FORMAT


@pytest.mark.parametrize("text", [None, 42, "[]", "null", "42", "{} {}", "```json\n{}\n```",
                                  '{"value": NaN}', '{"value": Infinity}',
                                  '{"key":1,"key":2}', "{truncated"])
def test_final_message_must_be_one_strict_json_object(text):
    event = {"type": "item.completed", "item": {"type": "agent_message", "text": text}}
    with pytest.raises(AgentError) as caught:
        codex.parse_reply(stream(START, event, DONE), 0)
    assert caught.value.category is ErrorCategory.FORMAT


@pytest.mark.parametrize("commentary", ["I will inspect the files", '{"progress":"working"}'])
def test_only_the_last_completed_assistant_message_is_the_final_response(commentary):
    earlier = {"type": "item.completed", "item": {
        "type": "agent_message", "text": commentary}}
    assert codex.parse_reply(stream(START, earlier, MESSAGE, DONE), 0).output == {
        "summary": "done"}


def test_an_earlier_json_message_does_not_rescue_a_non_json_final_response():
    later = {"type": "item.completed", "item": {
        "type": "agent_message", "text": "unfinished final response"}}
    with pytest.raises(AgentError):
        codex.parse_reply(stream(START, MESSAGE, later, DONE), 0)


@pytest.mark.parametrize("raw", [None, b"{}", "not json", "null", "{}", "{truncated\n"])
def test_malformed_event_is_rejected(raw):
    with pytest.raises(AgentError) as caught:
        codex.parse_reply(raw, 0)
    assert caught.value.category is ErrorCategory.FORMAT


@pytest.mark.parametrize("usage", [[], False, 0, ""])
def test_invalid_empty_usage_is_rejected(usage):
    raw = stream(START, MESSAGE, {"type": "turn.completed", "usage": usage})
    with pytest.raises(AgentError) as caught:
        codex.parse_reply(raw, 0)
    assert caught.value.category is ErrorCategory.FORMAT


def test_duplicate_event_fields_are_rejected():
    raw = stream(START, MESSAGE) + '\n{"type":"turn.failed","type":"turn.completed"}'
    with pytest.raises(AgentError) as caught:
        codex.parse_reply(raw, 0)
    assert caught.value.category is ErrorCategory.FORMAT


@pytest.mark.parametrize("event", [
    {"type": "turn.failed", "error": {"message": "private provider detail 429 auth"}},
    {"type": "error", "message": "private provider detail 429 auth"},
])
def test_failure_event_is_rejected_without_echoing_provider_text(event):
    with pytest.raises(AgentError) as caught:
        codex.parse_reply(stream(START, MESSAGE, event), 0)
    assert caught.value.category is None
    assert "private" not in str(caught.value)


@pytest.mark.parametrize("returncode", [1, 2, None])
def test_nonzero_or_unknown_process_exit_rejects_even_a_completed_turn(returncode):
    with pytest.raises(AgentError) as caught:
        codex.parse_reply(stream(START, MESSAGE, DONE), returncode)
    assert caught.value.category is None


def test_oversized_stream_is_rejected():
    with pytest.raises(AgentError) as caught:
        codex.parse_reply(" " * (1024 * 1024 + 1), 0)
    assert caught.value.category is ErrorCategory.FORMAT


def test_codex_stays_unavailable_until_role_permissions_are_enforceable():
    assert "codex" not in bootstrap.ADAPTERS
    with pytest.raises(AgentError):
        bootstrap.check_adapter("codex")
    assert not hasattr(codex, "CodexAgent")
