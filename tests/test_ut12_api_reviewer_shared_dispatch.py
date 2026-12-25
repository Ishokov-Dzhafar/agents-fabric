"""UT-12: the API Reviewer runs on the shared role tools (`role_tools`), the single implementation.

Target wiring: `api_roles.toolset` keeps its signature and its role/stage gate, then takes the
schemas from `role_tools.toolset` and dispatches through `role_tools.dispatch`, both with an api
`ToolContext(root, allowlist=frozenset(allowlist), api=True)`. `role_tools` no longer imports
`api_roles`; the schema declarations (`_schemas`, `_integer`) live in `role_tools`.
"""
import json
import os
from types import SimpleNamespace

import pytest
from fake_llm import FakeLLMAdapter
from llm_conformance import VALID_REPLY

from application.agent import AgentError
from infrastructure.llm import api_roles, review_tools, role_tools
from infrastructure.llm.adapter import LLMResponse, ToolCall
from infrastructure.llm.api_reviewer import ApiReviewerAgent
from infrastructure.llm.qualification import Step
from infrastructure.llm.role_tools import ToolContext

LIST, READ = "list_project_files", "read_project_file"
SENTINEL = {"ok": True, "data": {"spy": 1}, "error": None, "truncated": False}
OTHER_PAIRS = sorted({pair for pair in [*role_tools.READS, *role_tools.WRITES,
                                        ("po", "review"), ("reviewer", "tests"),
                                        ("nobody", "nothing"), ("", "")]
                      if pair not in (("reviewer", "review"), ("reviewer", "explain"))})


class Spy:
    def __init__(self, result):
        self.result, self.calls = result, []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.result


class Untouchable:
    def __fspath__(self):
        raise AssertionError("the root was used")

    def __getattr__(self, name):
        raise AssertionError("the root was used")


def exploding_iterable():
    raise AssertionError("the allowlist was iterated")
    yield  # pragma: no cover


def project(tmp_path):
    root = tmp_path / "proj"
    (root / "app").mkdir(parents=True)
    (root / "app/core.py").write_text("def f():\n    return 1\n")
    (root / "app/other.py").write_text("other\n")
    (root / ".env").write_text("SECRET=1\n")
    (tmp_path / "outside.txt").write_text("outside\n")
    (root / "app/link.py").symlink_to(tmp_path / "outside.txt")
    return root


# ---- 1, 2: api_roles goes through role_tools ---------------------------------------------------

def test_api_dispatch_goes_through_role_tools_dispatch(monkeypatch, tmp_path):
    spy = Spy(SENTINEL)
    monkeypatch.setattr(role_tools, "dispatch", spy)
    allow = ["app/core.py"]
    tools = api_roles.toolset("reviewer", "review", tmp_path, allow)
    arguments = {"path": "app/core.py", "offset": 0, "length": 100}

    result = tools.dispatch(READ, arguments)

    assert result is SENTINEL
    [(args, kwargs)] = spy.calls
    assert not kwargs
    role, stage, context, name, passed = args
    assert (role, stage, name, passed) == ("reviewer", "review", READ, arguments)
    assert context == ToolContext(tmp_path, allowlist=frozenset(allow), api=True)
    assert context.api is True and isinstance(context.allowlist, frozenset)


def test_api_schemas_come_from_role_tools_toolset(monkeypatch, tmp_path):
    marker = [{"name": "marker"}]
    spy = Spy(marker)
    monkeypatch.setattr(role_tools, "toolset", spy)

    tools = api_roles.toolset("reviewer", "review", tmp_path, ["a.py"])

    assert tools.tool_schemas == marker
    [(args, _)] = spy.calls
    assert args[:2] == ("reviewer", "review")
    assert args[2] == ToolContext(tmp_path, allowlist=frozenset(["a.py"]), api=True)


# ---- 3: the dependency points from api_roles to role_tools only --------------------------------

def test_role_tools_api_mode_does_not_call_api_roles(monkeypatch, tmp_path):
    def boom(*args, **kwargs):
        raise AssertionError("role_tools called api_roles")

    monkeypatch.setattr(api_roles, "toolset", boom)
    (tmp_path / "a.txt").write_text("x")
    context = ToolContext(tmp_path, allowlist=frozenset({"a.txt"}), api=True)

    names = [schema["name"] for schema in role_tools.toolset("reviewer", "review", context)]
    result = role_tools.dispatch("reviewer", "review", context, READ,
                                 {"path": "a.txt", "offset": 0, "length": 10})

    assert names == [LIST, READ] and result["ok"] is True


def test_api_roles_no_longer_owns_dispatch_or_schemas():
    assert not hasattr(api_roles, "dispatch")
    assert not hasattr(api_roles, "_schemas")
    assert not hasattr(api_roles, "_integer")
    assert callable(role_tools._schemas) and callable(role_tools._integer)
    assert not hasattr(role_tools, "api_roles")


# ---- 4: the gate stays in api_roles, before role_tools, root and allowlist ---------------------

@pytest.mark.parametrize("role,stage", OTHER_PAIRS)
def test_other_pairs_are_refused_before_role_tools_root_or_allowlist(monkeypatch, role, stage):
    spy = Spy(SENTINEL)
    monkeypatch.setattr(role_tools, "toolset", spy)
    monkeypatch.setattr(role_tools, "dispatch", spy)

    with pytest.raises(AgentError):
        api_roles.toolset(role, stage, Untouchable(), exploding_iterable())

    assert spy.calls == []


# ---- 5: write and test tools are refused through the real API path -----------------------------

@pytest.mark.parametrize("name", ["write_project_file", "edit_project_file",
                                  "deprecate_project_file", "make_tests",
                                  "search_project_files", "nope"])
def test_non_review_tools_are_unknown_without_filesystem_access(monkeypatch, tmp_path, name):
    def no_fs(*args, **kwargs):
        raise AssertionError("filesystem access")

    tools = api_roles.toolset("reviewer", "review", tmp_path / "missing", ["a.py"])
    monkeypatch.setattr(os, "open", no_fs)
    monkeypatch.setattr("builtins.open", no_fs)

    result = tools.dispatch(name, {"path": "a.py", "text": "x"})

    assert result["ok"] is False and result["error"] == {"code": "unknown_tool"}


def test_api_schema_names_are_exactly_the_two_read_tools(tmp_path):
    tools = api_roles.toolset("reviewer", "review", tmp_path, [])
    assert [schema["name"] for schema in tools.tool_schemas] == [LIST, READ]


# ---- 6: parity of the three entry points ------------------------------------------------------

CALLS = [(READ, {"path": "app/core.py", "offset": 0, "length": 100}),
         (READ, {"path": "app/other.py", "offset": 0, "length": 100}),
         (READ, {"path": ".env", "offset": 0, "length": 100}),
         (READ, {"path": "app/../.env", "offset": 0, "length": 100}),
         (READ, {"path": "app/link.py", "offset": 0, "length": 100}),
         (LIST, {"prefix": "app", "offset": 0, "limit": 10}),
         (READ, {"path": "app/core.py"}), ("nope", {})]


@pytest.mark.parametrize("name,arguments", CALLS)
def test_three_entry_points_return_identical_results(tmp_path, name, arguments):
    root = project(tmp_path)
    allow = frozenset(["app/core.py", ".env", "app/link.py", "app/../.env"])
    context = ToolContext(root, allowlist=allow, api=True)

    via_api = api_roles.toolset("reviewer", "review", root, allow).dispatch(name, arguments)
    via_shared = role_tools.dispatch("reviewer", "review", context, name, arguments)
    direct = review_tools.dispatch(name, arguments, root=root, allowlist=allow)

    assert via_api == via_shared == direct


# ---- 7: self_test_client ----------------------------------------------------------------------

def test_self_test_client_reads_through_role_tools_dispatch(monkeypatch, tmp_path):
    spy = Spy(SENTINEL)
    monkeypatch.setattr(role_tools, "dispatch", spy)
    steps = [Step("read", {"path": "tests/test_core.py"}),
             Step("write", {"path": "x", "text": "y"})]

    events = api_roles.self_test_client("reviewer", tmp_path, steps)

    assert len(spy.calls) == 1
    args, _ = spy.calls[0]
    assert args[:2] == ("reviewer", "review") and args[3] == READ
    assert args[2].api is True and args[2].root == tmp_path
    assert args[2].allowlist == frozenset(["tests/test_core.py"])
    assert events[0].ok is True and json.loads(events[0].output) == SENTINEL
    assert events[1].ok is False and events[1].output == "no such tool"


# ---- 8: ApiReviewerAgent reaches role_tools.dispatch -------------------------------------------

def test_api_reviewer_tool_call_reaches_role_tools_dispatch(monkeypatch, tmp_path):
    root = project(tmp_path)
    real = role_tools.dispatch
    seen = []

    def spy(role, stage, context, name, arguments):
        seen.append((role, stage, context, name))
        return real(role, stage, context, name, arguments)

    monkeypatch.setattr(role_tools, "dispatch", spy)
    monkeypatch.setattr("infrastructure.llm.session.prepare",
                        lambda *args: SimpleNamespace(context_text="ctx", prompt="go"))
    adapter = FakeLLMAdapter([
        LLMResponse("tool_calls", tool_calls=[ToolCall("c", READ, {
            "path": "app/core.py", "offset": 0, "length": 100})]),
        LLMResponse("final", json.dumps(VALID_REPLY))])
    context = {"project": str(root), "spec_path": "s.md", "task": {"path": "t.md"},
               "changed_files": ["app/core.py"]}

    ApiReviewerAgent(adapter).run_agent("reviewer", "review", context)

    [(role, stage, ctx, name)] = seen
    assert (role, stage, name) == ("reviewer", "review", READ)
    assert ctx.api is True and "app/core.py" in ctx.allowlist
