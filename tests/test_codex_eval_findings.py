"""Three fixes from the real Codex evals.

- `scripts/eval_fixture.AGENTS_MD` allows pytest for tests (the fixture tests use it).
- The `length` property of `read_project_file` says its range, built from review_tools constants,
  in role_tools, the MCP tools/list and the API reviewer's schemas. The error envelope stays
  `{code}` only (contract), so it carries no hint.
- `codex.TOOLS_NOTE` is the first line of the prompt after `--`, before the context; it counts
  toward MAX_PROMPT_BYTES; nothing else in argv changes.
"""
import importlib.util
from pathlib import Path

import pytest
import test_ut11_codex_agent as ut11

from application.agent import AgentError, ErrorCategory
from infrastructure.llm import api_roles, codex, review_tools
from infrastructure.llm.role_tools import ToolContext, dispatch, toolset
from infrastructure.llm.role_tools_mcp import RoleToolsServer

ROOT = Path(__file__).resolve().parent.parent
catalog, spy, launched = ut11.catalog, ut11.spy, ut11.launched
NOTE = ("Files change only through the box tools; "
        "the read-only sandbox note does not apply to them.")
READ = "read_project_file"
READ_STAGES = [("po", "spec"), ("qa", "tests"), ("qa", "acceptance"), ("developer", "code"),
               ("reviewer", "review")]


def fixture_module():
    spec = importlib.util.spec_from_file_location("eval_fixture",
                                                  ROOT / "scripts" / "eval_fixture.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---- (1) fixture rule ----

def test_the_fixture_rules_allow_pytest_for_tests():
    text = fixture_module().AGENTS_MD
    assert "- Python standard library only; pytest is allowed for tests.\n" in text
    assert "- Python standard library only.\n" not in text


# ---- (2) read range in the schema ----

def length_description(schemas):
    schema = next(item for item in schemas if item["name"] == READ)
    return schema["parameters"]["properties"]["length"].get("description", "")


def states_range(text):
    return str(review_tools.MIN_READ_LENGTH) in text and str(review_tools.MAX_READ_LENGTH) in text


def test_the_range_comes_from_the_constants(monkeypatch, tmp_path):
    monkeypatch.setattr(review_tools, "MIN_READ_LENGTH", 7)
    monkeypatch.setattr(review_tools, "MAX_READ_LENGTH", 4321)
    text = length_description(toolset("qa", "tests", ToolContext(root=tmp_path)))
    assert "7" in text and "4321" in text


@pytest.mark.parametrize(("role", "stage"), READ_STAGES)
def test_every_role_tools_read_schema_states_the_length_range(tmp_path, role, stage):
    context = ToolContext(root=tmp_path)
    assert states_range(length_description(toolset(role, stage, context)))


@pytest.mark.parametrize(("role", "stage"), READ_STAGES)
def test_the_mcp_tools_list_states_the_length_range(tmp_path, role, stage):
    tools = RoleToolsServer(role, stage, tmp_path).tools
    tool = next(item for item in tools if item["name"] == READ)
    assert states_range(tool["inputSchema"]["properties"]["length"].get("description", ""))


def test_the_api_reviewer_schema_states_the_length_range(tmp_path):
    tools = api_roles.toolset("reviewer", "review", tmp_path, ["a.py"])
    assert states_range(length_description(tools.tool_schemas))


def test_the_error_envelope_stays_code_only(tmp_path):
    result = dispatch("qa", "tests", ToolContext(root=tmp_path), READ,
                      {"path": "a.py", "offset": 0, "length": 20000})
    assert result["error"] == {"code": "invalid_arguments"}


# ---- (3) codex write note ----

def test_the_note_is_the_exact_sentence():
    assert codex.TOOLS_NOTE == NOTE


@pytest.mark.parametrize(("role", "stage"), ut11.PAIRS)
def test_the_prompt_starts_with_the_note_then_context_then_prompt(launched, role, stage):
    tail = launched(role, stage).cmd[-1]
    assert tail.startswith(codex.TOOLS_NOTE)
    between = tail[len(codex.TOOLS_NOTE):tail.index(ut11.CONTEXT)]
    assert between.startswith("\n") and between.strip("\n") == ""
    assert tail.endswith(ut11.CONTEXT + ut11.PROMPT)
    assert tail.count(codex.TOOLS_NOTE) == 1


@pytest.mark.parametrize(("role", "stage"), ut11.PAIRS)
def test_nothing_else_in_argv_changes(launched, role, stage):
    launch = launched(role, stage)
    assert launch.cmd[:-1] == ut11.expected_argv(launch, role, stage, prompt="X")[:-1]
    assert launch.cmd[-2] == "--" and launch.cmd.count("--") == 1


def test_the_note_counts_toward_the_prompt_bound(launched, spy):
    base = len(launched("po", "spec", context="").cmd[-1].encode()) - len(ut11.PROMPT.encode())
    assert base >= len(NOTE.encode())
    spy.calls.clear()
    context = ut11.sized(codex.MAX_PROMPT_BYTES - base)
    assert len(launched("po", "spec", context=context).cmd[-1].encode()) == codex.MAX_PROMPT_BYTES
    spy.calls.clear()
    with pytest.raises(AgentError) as info:
        launched("po", "spec", context=ut11.sized(codex.MAX_PROMPT_BYTES - base + 1))
    assert info.value.category == ErrorCategory.POLICY and spy.calls == []
