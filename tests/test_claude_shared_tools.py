"""UT-10 (track A): Claude roles use the shared tools; the per-role limits live in role_tools.

Assumed interface:

- `config/role-settings.json` is the only settings file: `{"permissions": {"allow": [], "deny":
  [...]}}` with plain tool names. po/developer/qa/qa-acceptance/reviewer settings files are gone,
  and `claude.py` has no WRITE_TOOLS, READ_TOOLS, SETTINGS or QA_SETTINGS.
- The CLI exports the thread id as FACTORY_RUN_ID while start, resume or retry run.
- `scripts/step0_selftest.py` launches every role with `role-settings.json`.
The launch itself is in tests/test_claude_shared_tools_launch.py.
"""
import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest
from test_orchestrator_graph import FakePorts
from test_step0_selftest import step0, stream

from domain import path_rules
from infrastructure.llm import claude, role_tools
from infrastructure.llm.role_tools import ToolContext, dispatch, toolset
from infrastructure.paths import REPO_ROOT
from orchestrator.__main__ import main


@pytest.fixture(autouse=True)
def known_client_version(monkeypatch):
    """The mains record a qualification: no test runs `<cli> --version`."""
    from infrastructure import bootstrap
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, *a, **k: "test-version")


CONFIG = REPO_ROOT / "config"
OLD_FILES = ["po-settings.json", "developer-settings.json", "qa-settings.json",
             "qa-acceptance-settings.json", "reviewer-settings.json"]
NATIVE_DENIED = ["Bash", "WebFetch", "Read", "Edit", "Write", "Glob", "Grep", "Agent"]
WRITE, EDIT, DEPRECATE = "write_project_file", "edit_project_file", "deprecate_project_file"
READ = "read_project_file"


# ---- one settings file ----

def test_role_settings_is_the_only_settings_file():
    assert (CONFIG / "role-settings.json").is_file()
    assert [name for name in OLD_FILES if (CONFIG / name).exists()] == []
    assert sorted(path.name for path in CONFIG.glob("*settings*.json")) == ["role-settings.json"]


def test_role_settings_allow_nothing_and_deny_the_native_tools():
    settings = json.loads((CONFIG / "role-settings.json").read_text())
    assert set(settings) == {"permissions"}
    assert set(settings["permissions"]) == {"allow", "deny"}
    assert settings["permissions"]["allow"] == []
    assert set(NATIVE_DENIED) <= set(settings["permissions"]["deny"])


def test_the_old_settings_constants_are_gone():
    for name in ("WRITE_TOOLS", "READ_TOOLS", "SETTINGS", "QA_SETTINGS"):
        assert not hasattr(claude, name), name


# ---- the limits the five deleted files expressed are held by the shared dispatch (Q1, Q4) ----

FILES = {"src/app.py": "app = 1\n", "README.md": "hello\n",
         "tests/test_old.py": "def test_a(): pass\n", "tasks/001-old.md": "old task\n",
         "docs/factory/f/spec.md": "spec\n"}


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    (root / "docs/factory/x").mkdir()
    return root


def call(role, stage, root, name, arguments):
    context = ToolContext(root=root, deprecations=[])
    return dispatch(role, stage, context, name, arguments)


def can_read(role, stage, root, path):
    return call(role, stage, root, READ, {"path": path, "offset": 0, "length": 100})["ok"]


def can_write(role, stage, root, path):
    return call(role, stage, root, WRITE, {"path": path, "content": "new = 1\n"})["ok"]


def snapshot(root):
    return {str(p.relative_to(root)): p.read_text() for p in root.rglob("*") if p.is_file()}


def refused_writes(role, stage, root, paths):
    """No way of changing a path (write, edit, deprecate) works, and nothing on disk changes."""
    before = snapshot(root)
    for path in paths:
        assert not can_write(role, stage, root, path), path
        edit = {"path": path, "old_text": "1", "new_text": "2"}
        assert not call(role, stage, root, EDIT, edit)["ok"], path
        assert not call(role, stage, root, DEPRECATE, {"path": path, "reason": "x"})["ok"], path
    assert snapshot(root) == before


def test_every_pair_is_covered_below():
    assert set(role_tools.READS) == {("po", "spec"), ("po", "tasks"), ("qa", "tests"),
                                     ("qa", "mutation"), ("qa", "acceptance"),
                                     ("developer", "code"), ("reviewer", "review"),
                                     ("reviewer", "explain")}
    assert set(role_tools.WRITES) == set(role_tools.READS) - {("reviewer", "review"),
                                                              ("reviewer", "explain")}


@pytest.mark.parametrize("stage", ["tests", "mutation", "acceptance"])
def test_qa_neither_reads_nor_changes_production_files(project, stage):
    assert not can_read("qa", stage, project, "src/app.py")
    assert can_read("qa", stage, project, "tests/test_old.py")
    refused_writes("qa", stage, project, ["src/app.py", "README.md"])


@pytest.mark.parametrize("stage", ["tests", "mutation"])
def test_qa_writes_tests(project, stage):
    assert can_write("qa", stage, project, "tests/test_x.py")
    assert (project / "tests/test_x.py").read_text() == "new = 1\n"


def test_only_qa_acceptance_writes_bug_tasks(project):
    assert can_write("qa", "acceptance", project, "tasks/bug.md")
    refused_writes("qa", "tests", project, ["tasks/bug.md", "tasks/001-old.md"])
    refused_writes("qa", "mutation", project, ["tasks/bug.md", "tasks/001-old.md"])


@pytest.mark.parametrize("stage", ["spec", "tasks"])
def test_po_writes_only_the_spec_and_the_tasks(project, stage):
    assert can_write("po", stage, project, "docs/factory/x/spec.md")
    assert can_write("po", stage, project, "tasks/002-new.md")
    refused_writes("po", stage, project, ["src/app.py", "README.md", "tests/test_x.py",
                                          "docs/factory/x/other.md", "tasks/sub/a.md"])


def test_developer_has_no_tests_tasks_or_factory_docs(project):
    assert can_read("developer", "code", project, "src/app.py")
    assert not can_read("developer", "code", project, "tests/test_old.py")
    assert can_write("developer", "code", project, "src/app.py")
    refused_writes("developer", "code", project, ["tests/test_x.py", "tests/test_old.py",
                                                  "tasks/bug.md", "docs/factory/x/spec.md"])


def test_reviewer_has_no_way_to_write(project):
    names = {tool["name"] for tool in toolset("reviewer", "review", ToolContext(root=project))}
    assert names and not names & {WRITE, EDIT, DEPRECATE}
    assert can_read("reviewer", "review", project, "src/app.py")
    refused_writes("reviewer", "review", project, ["src/app.py", "tasks/bug.md"])


def test_reviewer_explain_has_no_way_to_write(project):
    names = {tool["name"] for tool in toolset("reviewer", "explain", ToolContext(root=project))}
    assert names and not names & {WRITE, EDIT, DEPRECATE}
    assert can_read("reviewer", "explain", project, "src/app.py")
    refused_writes("reviewer", "explain", project, ["src/app.py", "tasks/bug.md"])


# ---- FACTORY_RUN_ID is the thread id for the length of a command ----

class Spy(FakePorts):
    def __init__(self, seen, **kw):
        super().__init__(**kw)
        self.seen = seen

    def run_agent(self, role, stage, context):
        self.seen.append(os.environ.get("FACTORY_RUN_ID"))
        return super().run_agent(role, stage, context)


@pytest.fixture
def cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    monkeypatch.delenv("FACTORY_RUN_ID", raising=False)
    seen = []

    def run(*argv):
        assert main(list(argv), ports=Spy(seen)) == 0
        return json.loads(capsys.readouterr().out)
    return run, seen


def test_start_exports_the_new_thread_id_and_restores_the_environment(cli, monkeypatch):
    run, seen = cli
    monkeypatch.setenv("FACTORY_RUN_ID", "outer")
    thread = run("start", "/p", "short", "make it")["thread"]
    assert seen and set(seen) == {thread}
    assert os.environ["FACTORY_RUN_ID"] == "outer"


def test_resume_exports_the_given_thread_id(cli):
    run, seen = cli
    thread = run("start", "/p", "short", "make it")["thread"]
    seen.clear()
    run("resume", thread, "accept")
    assert seen and set(seen) == {thread}
    assert "FACTORY_RUN_ID" not in os.environ


def test_retry_exports_the_given_thread_id(cli, capsys):
    run, seen = cli

    def boom(*args):
        raise RuntimeError("boom")

    failing = FakePorts()
    failing.run_agent = boom
    with pytest.raises(RuntimeError):
        main(["start", "/p", "short", "make it"], ports=failing)
    thread = capsys.readouterr().err.split()[1]
    assert "FACTORY_RUN_ID" not in os.environ  # also restored after a failure
    run("retry", thread)
    assert seen and set(seen) == {thread}


# ---- step0_selftest launches with the shared settings ----

def test_step0_selftest_launches_every_role_with_role_settings(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("FACTORY_MODEL", "unused")
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", "unused")
    monkeypatch.delenv("SELFTEST_KEEP", raising=False)
    seen = []

    def claude_run(cmd, **kwargs):
        allowed = cmd[cmd.index("--allowedTools") + 1] if "--allowedTools" in cmd else ""
        seen.append((Path(cmd[cmd.index("--settings") + 1]).name, allowed.split(",")))
        return subprocess.CompletedProcess(cmd, 0, json.dumps(stream(tools=["Read"])[0]), "")

    monkeypatch.setattr(subprocess, "run", claude_run)
    step0.main()
    assert [name for name, _ in seen] == ["role-settings.json"] * 3
    developer, qa, again = (tools for _, tools in seen)
    assert "mcp__box__make_tests" in developer and "mcp__box__make_tests" in again
    assert "mcp__box__make_tests" not in qa


# ---- review fix m9: what path_rules calls a test is closed to the Developer, open to QA tests ----

TEST_FILE_PATHS = sorted(path_rules.TEST_FILES)
TEST_DIR_PATHS = [f"{name}/x_helper.py" for name in sorted(path_rules.TEST_DIRS)]
NESTED_TEST_FILES = [f"sub/{name}" for name in TEST_FILE_PATHS]
ROOT_CONFIGS = ["conftest.py", "pytest.ini", "tox.ini"]


@pytest.fixture
def everything(tmp_path):
    root = tmp_path / "project"
    for rel in [*TEST_FILE_PATHS, *TEST_DIR_PATHS, *NESTED_TEST_FILES, "src/app.py",
                "tests/test_new.py", "test/test_new.py", "tests/helpers/util.py",
                "tests/x_helper.py", "test/x_helper.py"]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("new = 1\n")
    return root


@pytest.mark.parametrize("path", [*TEST_FILE_PATHS, *TEST_DIR_PATHS, *NESTED_TEST_FILES])
def test_the_developer_cannot_read_any_test_path(everything, path):
    assert not can_read("developer", "code", everything, path)
    assert can_read("developer", "code", everything, "src/app.py")


@pytest.mark.parametrize("path", [*TEST_FILE_PATHS, *TEST_DIR_PATHS])
def test_the_developer_cannot_reach_a_test_path_through_list_or_search(everything, path):
    for name, args in (("list_project_files", {"prefix": path, "offset": 0, "limit": 100}),
                       ("search_project_files", {"query": "new", "prefix": path, "offset": 0,
                                                 "limit": 50})):
        assert not call("developer", "code", everything, name, args)["ok"], (name, path)


@pytest.mark.parametrize("stage", ["tests", "mutation"])
@pytest.mark.parametrize("path", ["tests/test_new.py", "tests/helpers/util.py", "test/test_new.py"])
def test_qa_writes_and_edits_test_paths_below_tests(everything, stage, path):
    edit = {"path": path, "old_text": "new = 1", "new_text": "new = 2"}
    assert call("qa", stage, everything, EDIT, edit)["ok"]
    assert can_write("qa", stage, everything, path)
    assert can_write("qa", stage, everything, "tests/test_created.py")


@pytest.mark.parametrize("stage", ["tests", "mutation"])
@pytest.mark.parametrize("path", ROOT_CONFIGS)
def test_qa_cannot_write_root_level_test_configuration(everything, stage, path):
    refused_writes("qa", stage, everything, [path])


@pytest.mark.parametrize("stage", ["tests", "mutation"])
@pytest.mark.parametrize("path", [*TEST_FILE_PATHS, "tests/x_helper.py", "test/x_helper.py"])
def test_qa_reads_test_paths(everything, stage, path):
    assert can_read("qa", stage, everything, path)
