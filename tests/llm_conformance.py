"""Conformance scenarios for any LLMAdapter driver (tasks 003, 004, 005).

A driver's test passes `make_adapter(scenario)`: it returns an adapter whose next provider answer
is the wire fixture of `scenario` (names in EXPECTED), so the suite never needs the network.
`run_conformance` checks the normalized result of each scenario against the spec's table.
"""
import json

import pytest

from application.agent import AgentError
from infrastructure.llm.adapter import COMPLETION_KINDS, LLMResponse
from infrastructure.llm.review_reply import REVIEW_REPLY_SCHEMA

VALID_REPLY = {"summary": "ok", "verdict": "approve", "blocking": [], "non_blocking": []}
MESSAGES = [{"role": "system", "content": "You review."}, {"role": "user", "content": "Go."}]
TOOLS = [{"name": "read_project_file", "description": "Read a file.",
          "parameters": {"type": "object", "properties": {"path": {"type": "string"}},
                         "required": ["path"], "additionalProperties": False}}]

# Scenario -> completion_kind of the normalized response, or None for a protocol error.
EXPECTED = {
    "final": "final",
    "tool_call": "tool_calls",
    "refusal": "refusal",
    "refusal_with_valid_payload": "refusal",  # a refusal beats a valid payload
    "truncated": "incomplete",                # length limit
    "unknown_completion": "incomplete",       # an unknown stop reason is never a success
    "no_payload": "incomplete",               # no payload and no explicit refusal
    "final_and_tool_calls": None,             # incompatible outputs: protocol error
}


def assert_response_contract(response):
    """What every normalized response guarantees, whatever the provider."""
    assert isinstance(response, LLMResponse)
    assert response.completion_kind in COMPLETION_KINDS
    if response.completion_kind == "final":
        assert isinstance(response.text, str) and not response.tool_calls
        json.loads(response.text)  # a candidate, validated later by review_reply
    if response.completion_kind == "tool_calls":
        assert response.tool_calls
        for call in response.tool_calls:
            assert isinstance(call.id, str) and call.id
            assert isinstance(call.name, str) and call.name
            assert isinstance(call.arguments, dict)
    for count in (response.usage.input_tokens, response.usage.output_tokens):
        assert count is None or (type(count) is int and count >= 0)  # unknown is None, not 0


def run_scenario(make_adapter, scenario):
    adapter = make_adapter(scenario)
    expected = EXPECTED[scenario]
    call = {"messages": MESSAGES, "response_schema": REVIEW_REPLY_SCHEMA, "tools": TOOLS,
            "timeout": 30.0}
    if expected is None:
        with pytest.raises(AgentError):
            adapter.complete(**call)
        return None
    response = adapter.complete(**call)
    assert_response_contract(response)
    assert response.completion_kind == expected
    if scenario == "tool_call":
        assert [call.name for call in response.tool_calls] == ["read_project_file"]
    if scenario == "final":
        assert json.loads(response.text) == VALID_REPLY
    return response


def run_conformance(make_adapter):
    for scenario in EXPECTED:
        run_scenario(make_adapter, scenario)
