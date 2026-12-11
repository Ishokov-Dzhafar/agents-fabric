"""UT-8: the existing `make_tests` through the shared role tools, for the Developer only.

Assumed interface (contract docs/plans/e5-tools-contract.md, row `make_tests`, column T):

- `ToolContext(root, ..., make_tests=None)`: the factory injects a callable with no arguments that
  returns the existing report as a JSON string, i.e. `orchestrator.make_tests_server.run_tests`
  (paths, limits, image and the run counter come from the factory, never from the model).
  Without it the tool is hidden and dispatch gives `unknown_tool`, as with `deprecations`.
- `toolset("developer", "code", context)` lists `make_tests` with an empty object schema; no other
  role or stage lists it, and their dispatch gives `unknown_tool` without running anything.
- `dispatch(..., "make_tests", {})` returns the envelope with the parsed report as `data`;
  any argument is `invalid_arguments`; an exception from the runner is `internal_error`.
"""
import json

import pytest

from infrastructure.llm.role_tools import ToolContext, dispatch, toolset
from orchestrator import make_tests_server

TOOL = "make_tests"
DEVELOPER = ("developer", "code")
OTHER_CLI_PAIRS = [("po", "spec"), ("po", "tasks"), ("qa", "tests"), ("qa", "mutation"),
                   ("qa", "acceptance"), ("reviewer", "review")]
UNSUPPORTED = [("developer", "review"), ("developer", "tests"), ("po", "code"), ("ops", "x"),
               ("qa", "code"), ("", "")]
MARKER = "TEST_SOURCE_MARKER"
REPORT = {"passed": 1, "failed": 1,
          "failures": [{"case": "test_bad", "message": "assert 1 == 2"}], "runs_left": 4}


def fail(code):
    return {"ok": False, "data": None, "error": {"code": code}, "truncated": False}


class Runner:
    """A fake port: counts its calls and returns a fixed report."""

    def __init__(self, report=REPORT):
        self.calls, self.report = 0, report

    def __call__(self):
        self.calls += 1
        return json.dumps(self.report)


@pytest.fixture
def root(tmp_path):
    project = tmp_path / "project"
    (project / "app").mkdir(parents=True)
    (project / "app" / "login.py").write_text("def login():\n    return 1\n")
    return project


def names(schemas):
    return [schema["name"] for schema in schemas]


def test_developer_code_lists_make_tests_with_no_arguments(root):
    schemas = toolset(*DEVELOPER, ToolContext(root, make_tests=Runner()))
    [schema] = [s for s in schemas if s["name"] == TOOL]
    assert schema["description"]
    parameters = schema["parameters"]
    assert parameters["type"] == "object"
    assert parameters.get("properties", {}) == {}
    assert parameters.get("required", []) == []
    assert parameters["additionalProperties"] is False


def test_without_a_runner_make_tests_is_hidden_and_unknown(root):
    context = ToolContext(root)
    assert TOOL not in names(toolset(*DEVELOPER, context))
    assert dispatch(*DEVELOPER, context, TOOL, {}) == fail("unknown_tool")


def test_the_runner_does_not_change_the_other_tools(root):
    with_runner = names(toolset(*DEVELOPER, ToolContext(root, make_tests=Runner())))
    without = names(toolset(*DEVELOPER, ToolContext(root)))
    assert with_runner == [*without, TOOL]


def test_developer_gets_the_report_unchanged(root):
    runner = Runner()
    result = dispatch(*DEVELOPER, ToolContext(root, make_tests=runner), TOOL, {})
    assert result == {"ok": True, "data": REPORT, "error": None, "truncated": False}
    assert runner.calls == 1


def test_exhausted_report_is_passed_through(root):
    runner = Runner({"error": "no runs left", "runs_left": 0})
    result = dispatch(*DEVELOPER, ToolContext(root, make_tests=runner), TOOL, {})
    assert result["ok"] is True
    assert result["data"] == {"error": "no runs left", "runs_left": 0}


@pytest.mark.parametrize("arguments", [
    {"command": "rm -rf /"}, {"path": "tests"}, {"args": []}, {"": None}, None, [], "pytest", 1])
def test_any_argument_is_invalid_and_nothing_runs(root, arguments):
    runner = Runner()
    result = dispatch(*DEVELOPER, ToolContext(root, make_tests=runner), TOOL, arguments)
    assert result == fail("invalid_arguments")
    assert runner.calls == 0


@pytest.mark.parametrize("pair", OTHER_CLI_PAIRS + UNSUPPORTED)
def test_other_roles_and_stages_never_run_tests(root, pair):
    runner = Runner()
    context = ToolContext(root, make_tests=runner)
    if pair in OTHER_CLI_PAIRS:
        assert TOOL not in names(toolset(*pair, context))
    assert dispatch(*pair, context, TOOL, {}) == fail("unknown_tool")
    assert runner.calls == 0


def test_api_reviewer_never_runs_tests(root):
    runner = Runner()
    context = ToolContext(root, allowlist=frozenset({"app/login.py"}), api=True,
                          make_tests=runner)
    assert TOOL not in names(toolset("reviewer", "review", context))
    assert dispatch("reviewer", "review", context, TOOL, {}) == fail("unknown_tool")
    assert runner.calls == 0


def test_an_allowlist_outside_the_api_never_runs_tests(root):
    runner = Runner()
    context = ToolContext(root, allowlist=frozenset({"app/login.py"}), make_tests=runner)
    assert dispatch(*DEVELOPER, context, TOOL, {}) == fail("unknown_tool")
    assert runner.calls == 0


def test_a_runner_failure_is_a_closed_internal_error(root):
    def broken():
        raise RuntimeError(f"sandbox failed: {MARKER} /secret/path")

    result = dispatch(*DEVELOPER, ToolContext(root, make_tests=broken), TOOL, {})
    assert result == fail("internal_error")
    assert MARKER not in json.dumps(result)


# The real counter of the existing server, with only the container run replaced.
@pytest.fixture
def server_runner(tmp_path, monkeypatch):
    project, workspace = tmp_path / "real", tmp_path / "workspace"
    project.mkdir()
    workspace.mkdir()
    runs = tmp_path / "runs.json"
    monkeypatch.setenv("FACTORY_WORKSPACE", str(workspace))
    monkeypatch.setenv("FACTORY_PROJECT", str(project))
    monkeypatch.setenv("FACTORY_RUNS_FILE", str(runs))
    monkeypatch.delenv("FACTORY_MAX_RUNS", raising=False)
    runs_made = []

    def fake_run_checked(project, code_root, tests_root, on_detail=None):
        runs_made.append((project, code_root, tests_root))
        cases = [{"name": "test_ok", "outcome": "passed", "message": ""},
                 *({"name": f"test_bad_{n}", "outcome": "failed",
                    "message": f"assert {n} == 0"} for n in range(7))]
        return cases, 1, None

    monkeypatch.setattr(make_tests_server.script, "run_checked", fake_run_checked)
    return make_tests_server.run_tests, runs_made, runs, project, workspace


def test_shared_counter_allows_five_runs_then_refuses_without_running(root, server_runner):
    run_tests, runs_made, runs, project, workspace = server_runner
    lefts = []
    for _ in range(5):
        # A fresh context per call: the counter lives in the factory's runs file, not here.
        result = dispatch(*DEVELOPER, ToolContext(root, make_tests=run_tests), TOOL, {})
        assert result["ok"] is True
        report = result["data"]
        assert set(report) == {"passed", "failed", "failures", "runs_left"}
        assert report["passed"] == 1 and report["failed"] == 7
        assert len(report["failures"]) == 5
        assert all(set(f) == {"case", "message"} for f in report["failures"])
        lefts.append(report["runs_left"])
    assert lefts == [4, 3, 2, 1, 0]
    assert runs_made == [(project, workspace, project)] * 5

    sixth = dispatch(*DEVELOPER, ToolContext(root, make_tests=run_tests), TOOL, {})
    assert sixth["data"] == {"error": "no runs left", "runs_left": 0}
    assert len(runs_made) == 5
    assert json.loads(runs.read_text()) == {"runs_left": 0}


def test_dispatch_and_server_share_one_counter(root, server_runner):
    run_tests, runs_made, _, _, _ = server_runner
    assert json.loads(make_tests_server.make_tests())["runs_left"] == 4
    result = dispatch(*DEVELOPER, ToolContext(root, make_tests=run_tests), TOOL, {})
    assert result["data"]["runs_left"] == 3
    assert json.loads(make_tests_server.make_tests())["runs_left"] == 2
    assert len(runs_made) == 3

