"""API role limits: only reviewer/review has a toolset; the rest is refused before any call (E5 30).

Seams (assumed contract, new module `infrastructure.llm.api_roles`):

- `toolset(role, stage, project_root, allowlist) -> Toolset`. `Toolset.tool_schemas` is a list of
  `{"name", "description", "parameters"}` declarations (the shape of tests/llm_conformance.TOOLS)
  for `list_project_files` and `read_project_file`, in that order, strict-compatible: type
  object, every property required, additionalProperties false, the bounds of the spec table.
  `Toolset.dispatch(name, arguments)` returns the review_tools envelope with the root and the
  allowlist bound at construction (the allowlist is copied: later changes to the caller's
  collection do not widen it). The model never passes a root.
- Any other (role, stage) raises the POLICY AgentError (config.denied style) before the root or
  the allowlist is looked at. Its text names no model, endpoint, path or role.
- `review_allowlist(context) -> frozenset[str]` from the Reviewer context built in
  application/graph.py (`spec_path`, `task["path"]`, `changed_files`; `diff`, `report` and
  `mutation_score` add nothing). Entries unsafe for review_tools (absolute, `..`, empty
  components, NUL, `.env`, `.env.*`, `.git`, credential files, any letter case) and non-strings are
  left out. Existence is not checked.

Spec decision: domain/path_rules (TEST_DIRS, is_test_path) hides tests from the Developer only.
agents/reviewer.md says the Reviewer reads the tests and role evals put a test file into
changed_files, so tests stay in the Reviewer allowlist. The rule "findings never quote tests"
stays a prompt/graph matter and is not enforced here.
"""
import json
from copy import deepcopy

import pytest
from fake_llm import FakeLLMAdapter
from llm_conformance import MESSAGES, VALID_REPLY

from application.agent import AgentError, ErrorCategory
from infrastructure.llm.adapter import LLMResponse, ToolCall
from infrastructure.llm.operation import run_operation
from infrastructure.llm.review_reply import REVIEW_REPLY_SCHEMA, ReviewReply

LIST, READ = "list_project_files", "read_project_file"
TOOL_NAMES = [LIST, READ]
ALLOWED = ("reviewer", "review")
OTHER_PAIRS = [("po", "spec"), ("po", "tasks"), ("qa", "tests"), ("qa", "mutation"),
               ("qa", "acceptance"), ("developer", "developer"), ("reviewer", "spec"),
               ("reviewer", "tests"), ("reviewer", "Review"), ("Reviewer", "review"),
               ("review", "reviewer"), ("", ""), ("po", "review"), ("reviewer", "developer")]
SCHEMA_KEYS = {"name", "description", "parameters"}
STRING = {"type": "string"}


def int_prop(minimum, maximum=None):
    prop = {"type": "integer", "minimum": minimum}
    if maximum is not None:
        prop["maximum"] = maximum
    return prop


EXPECTED_PARAMETERS = {
    LIST: {"type": "object", "additionalProperties": False,
           "required": ["prefix", "offset", "limit"],
           "properties": {"prefix": STRING, "offset": int_prop(0), "limit": int_prop(1, 100)}},
    READ: {"type": "object", "additionalProperties": False,
           "required": ["path", "offset", "length"],
           "properties": {"path": STRING, "offset": int_prop(0), "length": int_prop(4, 8192)}},
}
CLOUD_TOOLS = {"code_execution", "code_interpreter", "google_search", "web_search", "url_context",
               "fetch", "web_fetch", "browser", "computer", "bash", "shell", "exec", "run",
               "python", "search_files", "grep", "write_file", "read_file"}
CONTENT = "hello\n"


def api_roles():
    from infrastructure.llm import api_roles as module

    return module


def toolset(root, allowlist, role="reviewer", stage="review"):
    return api_roles().toolset(role, stage, root, allowlist)


def declared(tools):
    return {schema["name"]: schema for schema in tools.tool_schemas}


def strip_descriptions(node):
    if isinstance(node, dict):
        return {key: strip_descriptions(value) for key, value in node.items()
                if key != "description"}
    return node


@pytest.fixture
def root(tmp_path):
    base = tmp_path / "root"
    (base / "src").mkdir(parents=True)
    (base / "src/a.txt").write_text(CONTENT)
    (tmp_path / "outside.txt").write_text("outside-secret")
    return base


@pytest.fixture
def tools(root):
    return toolset(root, {"src/a.txt"})


# --- the schemas -----------------------------------------------------------------------------

def test_only_the_two_read_tools_are_declared_in_order(tools):
    assert [schema["name"] for schema in tools.tool_schemas] == TOOL_NAMES


def test_each_declaration_has_exactly_name_description_parameters(tools):
    for schema in tools.tool_schemas:
        assert set(schema) == SCHEMA_KEYS
        assert isinstance(schema["description"], str) and schema["description"].strip()


@pytest.mark.parametrize("name", TOOL_NAMES)
def test_parameters_are_strict_with_the_bounds_of_the_spec_table(tools, name):
    parameters = declared(tools)[name]["parameters"]

    assert strip_descriptions(parameters) == EXPECTED_PARAMETERS[name]
    assert set(parameters["required"]) == set(parameters["properties"])


def test_no_cloud_execution_search_fetch_browser_or_shell_tool_is_declared(tools):
    names = {schema["name"] for schema in tools.tool_schemas}
    text = json.dumps(tools.tool_schemas)

    assert not names & CLOUD_TOOLS
    for forbidden in ("code_execution", "google_search", "url_context", "web_fetch", "browser",
                      "computer_use", "bash_"):
        assert forbidden not in text


def test_schemas_of_two_toolsets_are_independent(root):
    first = toolset(root, {"src/a.txt"})
    first.tool_schemas[0]["parameters"]["properties"]["limit"]["maximum"] = 10**6
    first.tool_schemas.pop()

    second = toolset(root, {"src/a.txt"})

    assert [s["name"] for s in second.tool_schemas] == TOOL_NAMES
    assert declared(second)[LIST]["parameters"]["properties"]["limit"]["maximum"] == 100


# --- schema and dispatch agree ---------------------------------------------------------------

def schema_accepts(schema, value):
    """The subset of JSON Schema the declarations may use."""
    kind = schema["type"]
    if kind == "object":
        if not isinstance(value, dict):
            return False
        props = schema["properties"]
        if set(schema["required"]) - set(value):
            return False
        if schema.get("additionalProperties") is False and set(value) - set(props):
            return False
        return all(schema_accepts(props[key], item) for key, item in value.items() if key in props)
    if kind == "string":
        return isinstance(value, str)
    assert kind == "integer"
    if not isinstance(value, int) or isinstance(value, bool):
        return False
    return schema.get("minimum", value) <= value <= schema.get("maximum", value)


GOOD = {LIST: {"prefix": "src", "offset": 0, "limit": 1},
        READ: {"path": "src/a.txt", "offset": 0, "length": 4}}
LIST_CASES = [{**GOOD[LIST], **change} for change in (
    {}, {"limit": 100}, {"limit": 50}, {"offset": 1}, {"offset": 0, "limit": 2},
    {"offset": -1}, {"limit": 0}, {"limit": 101}, {"limit": -5}, {"limit": 10**9},
    {"offset": 1.5}, {"limit": 1.5}, {"offset": True}, {"limit": True}, {"offset": "0"},
    {"limit": "1"}, {"offset": None}, {"limit": None}, {"prefix": 7}, {"prefix": None},
    {"prefix": ["src"]})]
LIST_CASES += [{"prefix": "src", "offset": 0}, {"offset": 0, "limit": 1}, {},
               {**GOOD[LIST], "root": "/"}, {**GOOD[LIST], "extra": 1}]
READ_CASES = [{**GOOD[READ], **change} for change in (
    {}, {"length": 8192}, {"length": 5}, {"offset": 6}, {"offset": 3, "length": 4},
    {"offset": -1}, {"length": 3}, {"length": 0}, {"length": 8193}, {"length": 10**9},
    {"offset": 1.5}, {"length": 4.5}, {"offset": True}, {"length": True}, {"offset": "0"},
    {"length": "4"}, {"offset": None}, {"length": None}, {"path": 7}, {"path": None},
    {"path": ["src/a.txt"]})]
READ_CASES += [{"path": "src/a.txt", "offset": 0}, {"offset": 0, "length": 4}, {},
               {**GOOD[READ], "root": "/"}, {**GOOD[READ], "allowlist": ["x"]}]


@pytest.mark.parametrize("name, arguments", [(LIST, a) for a in LIST_CASES]
                         + [(READ, a) for a in READ_CASES], ids=repr)
def test_dispatch_accepts_what_the_schema_allows_and_rejects_what_it_forbids(
        tools, name, arguments):
    allowed = schema_accepts(declared(tools)[name]["parameters"], arguments)

    result = tools.dispatch(name, deepcopy(arguments))

    assert result["ok"] is allowed
    if not allowed:
        assert result["error"] == {"code": "invalid_arguments"}


def test_dispatch_returns_the_content_and_the_listing_of_the_bound_root(tools):
    assert tools.dispatch(READ, GOOD[READ]) == {
        "ok": True, "data": {"text": CONTENT[:4], "next_offset": 4, "truncated": True},
        "error": None, "truncated": True}
    assert tools.dispatch(LIST, GOOD[LIST]) == {
        "ok": True, "data": {"paths": ["src/a.txt"], "next_offset": None, "truncated": False},
        "error": None, "truncated": False}


# --- dispatch is bound to the trusted root and allowlist -------------------------------------

@pytest.mark.parametrize("name", ["run_shell", "bash", "shell", "code_execution", "google_search",
                                  "web_fetch", "browser", "write_project_file", "write_file",
                                  "read_file", "delete_project_file", "LIST_PROJECT_FILES",
                                  "list_project_files ", "", None, 7, ["read_project_file"]])
def test_an_undeclared_name_is_unknown_and_has_no_side_effect(tools, root, name):
    before = sorted(p.name for p in root.rglob("*"))

    result = tools.dispatch(name, {"path": "pwned.txt", "content": "x", "command": "touch pwned"})

    assert result == {"ok": False, "data": None, "error": {"code": "unknown_tool"},
                      "truncated": False}
    assert sorted(p.name for p in root.rglob("*")) == before
    assert not (root / "pwned.txt").exists()


def test_the_model_cannot_choose_the_root(tools, tmp_path):
    result = tools.dispatch(READ, {**GOOD[READ], "root": str(tmp_path)})

    assert result["error"] == {"code": "invalid_arguments"}


def test_a_path_outside_the_allowlist_is_forbidden_even_if_the_file_exists(tools, root):
    (root / "src/b.txt").write_text("b\n")

    result = tools.dispatch(READ, {**GOOD[READ], "path": "src/b.txt"})

    assert result["error"] == {"code": "forbidden_path"}
    assert tools.dispatch(LIST, GOOD[LIST])["data"]["paths"] == ["src/a.txt"]


def test_the_allowlist_is_copied_when_the_toolset_is_made(root):
    allowlist = {"src/a.txt"}
    tools = toolset(root, allowlist)
    (root / "src/b.txt").write_text("b\n")

    allowlist.add("src/b.txt")

    result = tools.dispatch(READ, {**GOOD[READ], "path": "src/b.txt"})
    assert result["error"] == {"code": "forbidden_path"}


def test_a_symlink_allowed_by_name_is_still_refused(root, tmp_path):
    (root / "src/link.txt").symlink_to(tmp_path / "outside.txt")
    tools = toolset(root, {"src/link.txt"})

    result = tools.dispatch(READ, {**GOOD[READ], "path": "src/link.txt"})

    assert result["error"] == {"code": "forbidden_path"}
    assert "outside-secret" not in json.dumps(result)


@pytest.mark.parametrize("path", [".env", ".env.local", "src/.env", ".git/config",
                                  "credentials.json"])
def test_secret_names_are_refused_even_if_the_caller_put_them_in_the_allowlist(root, path):
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text("TOKEN=sentinel\n")
    tools = toolset(root, {path})

    result = tools.dispatch(READ, {**GOOD[READ], "path": path})

    assert result["error"] == {"code": "forbidden_path"}
    assert "sentinel" not in json.dumps(result)


# --- every other role and stage is refused before anything else ------------------------------

@pytest.mark.parametrize("role, stage", OTHER_PAIRS)
def test_other_pairs_raise_the_safe_policy_error(root, role, stage):
    with pytest.raises(AgentError) as caught:
        toolset(root, {"src/a.txt"}, role, stage)

    error = caught.value
    assert error.category is ErrorCategory.POLICY
    text = str(error)
    assert text
    for private in (str(root), "src/a.txt", "gemini", "http"):
        assert private not in text


@pytest.mark.parametrize("role, stage", OTHER_PAIRS)
def test_the_refusal_comes_before_the_root_and_the_allowlist_are_looked_at(role, stage):
    with pytest.raises(AgentError) as caught:
        api_roles().toolset(role, stage, "/nonexistent/\x00root", None)

    assert caught.value.category is ErrorCategory.POLICY


@pytest.mark.parametrize("role, stage", OTHER_PAIRS)
def test_a_refused_pair_never_reaches_the_adapter(root, role, stage):
    adapter = FakeLLMAdapter([LLMResponse("final", json.dumps(VALID_REPLY))])
    ticks = iter(range(10**6))

    with pytest.raises(AgentError) as caught:
        tools = toolset(root, {"src/a.txt"}, role, stage)
        run_operation(adapter, MESSAGES, REVIEW_REPLY_SCHEMA, tools.tool_schemas,
                      dispatch=tools.dispatch, clock=lambda: float(next(ticks)),
                      sleep=lambda s: None, jitter=lambda: 0.0)

    assert caught.value.category is ErrorCategory.POLICY
    assert adapter.requests == []


def test_the_reviewer_runs_the_whole_loop_through_the_toolset(root):
    adapter = FakeLLMAdapter([
        LLMResponse("tool_calls", tool_calls=(ToolCall("c1", LIST, GOOD[LIST]),)),
        LLMResponse("tool_calls", tool_calls=(ToolCall("c2", READ, GOOD[READ]),)),
        LLMResponse("final", json.dumps(VALID_REPLY))])
    tools = toolset(root, {"src/a.txt"})
    ticks = iter(range(10**6))

    result = run_operation(adapter, MESSAGES, REVIEW_REPLY_SCHEMA, tools.tool_schemas,
                           dispatch=tools.dispatch, clock=lambda: float(next(ticks)),
                           sleep=lambda s: None, jitter=lambda: 0.0)

    assert result.output == ReviewReply("ok", "approve", (), ())
    assert len(adapter.requests) == 3
    assert all(request["tools"] == tools.tool_schemas for request in adapter.requests)
    sent = [m for m in adapter.requests[2]["messages"] if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in sent] == ["c1", "c2"]
    assert json.loads(sent[0]["content"])["data"]["paths"] == ["src/a.txt"]
    assert json.loads(sent[1]["content"])["data"]["text"] == CONTENT[:4]


# --- the allowlist comes from the orchestrator's inputs --------------------------------------

def allowlist_of(**changes):
    context = {"spec_path": "docs/features/slug/spec.md",
               "task": {"id": "001", "path": "tasks/001-slugify.md", "blocked_by": []},
               "report": "3 passed", "mutation_score": 91,
               "changed_files": ["app/slug.py", "tests/test_slug.py"],
               "diff": "diff --git a/app/slug.py b/app/slug.py\n+x = 1\n"}
    context.update(changes)
    return api_roles().review_allowlist(context)


def test_the_allowlist_is_the_spec_the_task_and_the_changed_files():
    assert allowlist_of() == frozenset({
        "docs/features/slug/spec.md", "tasks/001-slugify.md", "app/slug.py",
        "tests/test_slug.py"})


def test_the_allowlist_is_a_frozenset_of_strings():
    result = allowlist_of()

    assert isinstance(result, frozenset)
    assert all(isinstance(item, str) for item in result)


def test_tests_stay_readable_because_the_reviewer_prompt_says_it_reads_them():
    assert "tests/test_slug.py" in allowlist_of(changed_files=["tests/test_slug.py"])


def test_paths_named_only_in_the_diff_report_or_score_add_nothing():
    result = allowlist_of(
        changed_files=["app/slug.py"],
        diff="+++ b/app/extra.py\n+see config/other.py\n",
        report="failed in app/report.py", mutation_score="app/score.py")

    assert result == frozenset({"docs/features/slug/spec.md", "tasks/001-slugify.md",
                                "app/slug.py"})


def test_missing_parts_of_the_context_give_a_smaller_allowlist():
    assert allowlist_of(changed_files=[]) == frozenset({"docs/features/slug/spec.md",
                                                        "tasks/001-slugify.md"})
    assert api_roles().review_allowlist({}) == frozenset()
    assert api_roles().review_allowlist({"changed_files": ["a.py"], "task": None}) == {"a.py"}


def test_duplicates_collapse_and_existence_is_not_checked():
    assert allowlist_of(spec_path="a.py", task={"path": "a.py"},
                        changed_files=["a.py", "a.py", "gone/deleted.py"]) == frozenset(
        {"a.py", "gone/deleted.py"})


def test_entries_that_are_not_strings_are_ignored():
    assert allowlist_of(spec_path=None, task={"path": 7},
                        changed_files=[7, None, ["x"], "ok.py"]) == frozenset({"ok.py"})


@pytest.mark.parametrize("path", [
    ".env", ".env.local", ".env.production", "config/.env", "a/b/.env.test",
    ".git/config", ".git/hooks/pre-commit", "sub/.git/HEAD", "credentials.json",
    "sub/credentials.json", ".netrc", "home/.npmrc", ".pypirc",
    ".ENV", ".Env.local", ".GIT/config", "Credentials.JSON", ".NetRC"])
def test_secrets_and_the_git_directory_are_never_allowed(path):
    result = allowlist_of(changed_files=["app/slug.py", path])

    assert path not in result
    assert "app/slug.py" in result


@pytest.mark.parametrize("path", ["/etc/passwd", "/app/slug.py", "../outside.py", "a/../b.py",
                                  "a//b.py", "./a.py", "a/./b.py", "", "a/", "a\x00b.py"])
def test_unsafe_paths_are_never_allowed(path):
    assert allowlist_of(changed_files=["app/slug.py", path]) == frozenset({
        "docs/features/slug/spec.md", "tasks/001-slugify.md", "app/slug.py"})


@pytest.mark.parametrize("path", [".envrc", ".github/workflows/ci.yml", "docs/env.md",
                                  "src/environment.py", ".gitignore"])
def test_similar_but_ordinary_names_stay_allowed(path):
    assert path in allowlist_of(changed_files=[path])


def test_an_unsafe_spec_or_task_path_is_dropped_too():
    assert allowlist_of(spec_path="/abs/spec.md", task={"path": "../t.md"},
                        changed_files=["a.py"]) == frozenset({"a.py"})


def test_the_allowlist_works_with_the_toolset_end_to_end(root):
    (root / "src/b.txt").write_text("b\n")
    allowlist = api_roles().review_allowlist({"changed_files": ["src/a.txt", ".env"],
                                              "diff": "+src/b.txt"})
    tools = toolset(root, allowlist)

    assert tools.dispatch(LIST, GOOD[LIST])["data"]["paths"] == ["src/a.txt"]
    assert tools.dispatch(READ, {**GOOD[READ], "path": "src/b.txt"})["error"] == {
        "code": "forbidden_path"}
