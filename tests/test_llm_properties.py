"""Generated inputs exercise the LLM adapter's public contracts without model calls."""
import copy
import json
import os
import re
from unittest.mock import patch

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from orchestrator.llm import AgentError
from orchestrator.llm.claude import ClaudeAgent, parse_reply
from orchestrator.llm.context import DIFF_LIMIT, build_context, diff_block

json_text = st.text(max_size=40)
json_values = st.recursive(
    st.none() | st.booleans() | st.integers()
    | st.floats(allow_nan=False, allow_infinity=False) | json_text,
    lambda values: st.lists(values, max_size=4) | st.dictionaries(json_text, values, max_size=4),
    max_leaves=12)
json_objects = st.dictionaries(json_text, json_values, max_size=5)


@settings(max_examples=150)
@given(json_objects, st.integers(min_value=0), st.integers(min_value=0), st.booleans())
@example({"nested": {"markdown": '```json\n{"value": true}\n```'}}, 3, 4, False)
@example({"nested": {"markdown": '```json\n{"value": true}\n```'}}, 3, 4, True)
def test_reply_round_trip_preserves_nested_json_and_token_usage(output, incoming, outgoing, fenced):
    result = json.dumps(output, ensure_ascii=True)
    if fenced:
        result = f"Answer\n```json\n{result}\n```\n"
    raw = json.dumps({"subtype": "success", "result": result,
                      "usage": {"input_tokens": incoming, "output_tokens": outgoing}})
    parsed, tokens = parse_reply(raw)
    assert parsed == output
    assert tokens == incoming + outgoing


@settings(max_examples=150)
@given(st.sampled_from([None, True, False, [], [1], "answer", 0, 1]))
def test_reply_rejects_every_non_object_json_result(output):
    raw = json.dumps({"subtype": "success", "result": json.dumps(output)})
    with pytest.raises(AgentError, match="not one JSON object"):
        parse_reply(raw)


@settings(max_examples=150)
@given(json_objects, st.text(max_size=100))
def test_context_preserves_stage_data_without_mutating_input(values, diff):
    supplied = {**values, "diff": diff}
    original = copy.deepcopy(supplied)
    prompt = build_context("GLOBAL", "PROJECT", "ROLE", "code", supplied, "TEMPLATE")
    headings = ["# Global AGENTS.md", "# Project AGENTS.md", "# Role",
                "# tasks/template.md (factory repo)", "# Stage: code", "# Stage input: diff"]
    positions = [prompt.index(heading) for heading in headings]
    assert positions == sorted(positions)
    encoded = prompt.split("# Stage: code\n\n```json\n", 1)[1].split("\n```", 1)[0]
    assert json.loads(encoded) == {key: value for key, value in supplied.items() if key != "diff"}
    assert supplied == original
    assert prompt.endswith(diff_block(diff))


@settings(max_examples=150)
@given(st.text(alphabet="`abc\n", max_size=200), st.integers(min_value=3, max_value=25))
def test_diff_fence_cannot_be_closed_by_its_contents(text, ticks):
    diff = text + "`" * ticks
    rendered = diff_block(diff)
    fence, body = rendered.split("diff\n", 1)
    assert set(fence) == {"`"}
    assert len(fence) > max(map(len, re.findall("`+", diff)), default=0)
    assert body == f"{diff}\n{fence}"


@settings(max_examples=150)
@given(st.integers(min_value=-1, max_value=2))
def test_diff_truncation_has_an_exact_limit(extra):
    diff = "x" * (DIFF_LIMIT + extra)
    rendered = diff_block(diff)
    body = rendered.split("```diff\n", 1)[1].split("\n```", 1)[0]
    assert body == diff[:DIFF_LIMIT]
    assert ("The diff is cut:" in rendered) == (extra > 0)
    if extra > 0:
        assert f"only {DIFF_LIMIT} of {len(diff)} characters" in rendered


@settings(max_examples=150)
@given(st.text(max_size=60), st.sampled_from(["json", "stream-json", "text"]),
       st.one_of(st.none(), st.sampled_from(["Read", "mcp__box__make_tests"])),
       st.sampled_from(["", "haiku", "sonnet"]), st.sampled_from(["Read", "Read,Edit,Write"]))
def test_command_preserves_arguments_and_restrictions(prompt, output, allowed, model, tools):
    with patch.dict(os.environ, {"FACTORY_MODEL": model}):
        command = ClaudeAgent().claude_command(prompt, "context.md", "settings.json", "mcp.json",
                                              allowed, output, tools)
    expected = ["claude", "-p", prompt, "--restricted", "--tools", tools,
                "--strict-mcp-config", "--mcp-config", "mcp.json", "--permission-mode", "dontAsk",
                "--settings", "settings.json", "--append-system-prompt-file", "context.md",
                "--output-format", output, "--no-session-persistence"]
    if output == "stream-json":
        expected.append("--verbose")
    if allowed:
        expected += ["--allowedTools", allowed]
    if model:
        expected += ["--model", model]
    assert command == expected
