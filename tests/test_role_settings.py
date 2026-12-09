"""Content of config/*-settings.json: what each role may edit (E2 tasks 4-6).

Task 0 probes (docs/plans/e2-plan.md): only Edit(...) rules act (Write(...) is inert), `*` does
not cross `/`, `**` does, matching ignores case, scoped allow works, deny wins.
"""
import json
import re
from pathlib import Path

import pytest

from domain.path_rules import is_test_path

CONFIG = Path(__file__).resolve().parent.parent / "config"
ALL = ["po-settings.json", "qa-settings.json", "qa-acceptance-settings.json",
       "developer-settings.json", "reviewer-settings.json"]
COMMON_DENY = [".claude/**", ".git/**", ".github/**", ".mcp.json", "AGENTS.md", "CLAUDE.md",
               "pyproject.toml", "setup.cfg", ".gitattributes", "**/.gitattributes"]
READ_TOOLS = ["Read", "Glob", "Grep"]


def permissions(name):
    return json.loads((CONFIG / name).read_text())["permissions"]


def edit_patterns(rules):
    return [rule[len("Edit("):-1] for rule in rules if rule.startswith("Edit(")]


def matches(pattern, path):
    """Claude's gitignore-like glob, as probed: `*` stays in a folder, `**` crosses, no case."""
    pattern = pattern[2:] if pattern.startswith("./") else pattern
    rx, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            rx, i = rx + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            rx, i = rx + ".*", i + 2
        elif pattern[i] == "*":
            rx, i = rx + "[^/]*", i + 1
        else:
            rx, i = rx + re.escape(pattern[i]), i + 1
    return re.fullmatch(rx, path, re.IGNORECASE) is not None


def may_edit(name, path):
    perms = permissions(name)
    return (any(matches(p, path) for p in edit_patterns(perms["allow"]))
            and not any(matches(p, path) for p in edit_patterns(perms["deny"])))


def test_the_matcher_follows_the_probes():
    assert matches("./tasks/*.md", "tasks/t.md")
    assert not matches("./tasks/*.md", "tasks/sub/t.md")
    assert matches("./tasks/*.md", "Tasks/T.MD")
    assert matches("**/test_*.py", "test_x.py")
    assert matches("**/test_*.py", "src/deep/test_z.py")


def test_there_is_no_shared_settings_file():
    assert not (CONFIG / "settings.json").exists()


@pytest.mark.parametrize("name", ALL)
def test_every_role_denies_bash_and_webfetch(name):
    deny = permissions(name)["deny"]
    assert "Bash" in deny
    assert "WebFetch" in deny


@pytest.mark.parametrize("name", ALL)
def test_every_role_keeps_the_common_edit_denies(name):
    deny = permissions(name)["deny"]
    for path in COMMON_DENY:
        assert f"Edit(./{path})" in deny or f"Edit({path})" in deny, path


@pytest.mark.parametrize("name", [n for n in ALL if n != "developer-settings.json"])
def test_allow_has_no_bare_edit_or_write_and_no_write_rules(name):
    allow = permissions(name)["allow"]
    assert "Edit" not in allow
    assert "Write" not in allow
    assert not [rule for rule in allow if rule.startswith("Write(")]
    assert not [rule for rule in allow if rule.startswith(("Bash", "WebFetch"))]


# --- 4. PO ---

def test_po_may_edit_only_the_spec_and_task_files():
    allow = permissions("po-settings.json")["allow"]
    assert [rule for rule in allow if rule not in READ_TOOLS] == [
        "Edit(./docs/factory/*/spec.md)", "Edit(./tasks/*.md)"]
    assert allow[:3] == READ_TOOLS


@pytest.mark.parametrize("path,allowed", [
    ("docs/factory/x/spec.md", True), ("tasks/001.md", True), ("Tasks/001.MD", True),
    ("docs/factory/x/other.md", False), ("docs/factory/spec.md", False),
    ("tasks/sub/001.md", False), ("tasks/001.txt", False), ("src/x.py", False),
    ("tests/test_x.py", False), ("README.md", False), ("AGENTS.md", False),
    (".claude/settings.json", False)])
def test_po_edit_rules_by_path(path, allowed):
    assert may_edit("po-settings.json", path) is allowed


# --- 5. QA ---

TEST_SAMPLES = ["tests/test_a.py", "tests/sub/helper.py", "test/x.py", "conftest.py",
                "pkg/conftest.py", "src/test_x.py", "src/deep/pkg/test_z.py", "src/x_test.py",
                "pytest.ini", "tox.ini", "pkg/tests.py", "test.py", ".pytest.ini",
                "pytest.toml", ".pytest.toml", "pkg/__pycache__/x.pyc", ".pytest_cache/v/c",
                "Tests/A.py", "src/Test_X.py"]
OTHER_SAMPLES = ["src/x.py", "app/core.py", "README.md", "docs/factory/x/spec.md",
                 "tasks/001.md", "tasks/sub/001.md", "tasks/001.txt", "src/testing.py",
                 "src/contest.py", "latest/x.py", "setup.py"]


def test_samples_are_what_is_test_path_says():
    assert all(is_test_path(path) for path in TEST_SAMPLES)
    assert not any(is_test_path(path) for path in OTHER_SAMPLES)


@pytest.mark.parametrize("name", ["qa-settings.json", "qa-acceptance-settings.json"])
@pytest.mark.parametrize("path", TEST_SAMPLES)
def test_qa_may_edit_every_test_path(name, path):
    assert may_edit(name, path), path


@pytest.mark.parametrize("path", OTHER_SAMPLES)
def test_qa_tests_and_mutation_stages_may_edit_nothing_else(path):
    assert not may_edit("qa-settings.json", path), path


@pytest.mark.parametrize("path", [p for p in OTHER_SAMPLES
                                  if p not in ("tasks/001.md",)])
def test_qa_acceptance_adds_only_task_files(path):
    assert not may_edit("qa-acceptance-settings.json", path), path


@pytest.mark.parametrize("path", ["tasks/001.md", "Tasks/002.MD"])
def test_qa_acceptance_may_write_bug_tasks(path):
    assert may_edit("qa-acceptance-settings.json", path)


@pytest.mark.parametrize("name", ["qa-settings.json", "qa-acceptance-settings.json"])
def test_qa_allow_is_read_tools_plus_edit_scopes(name):
    allow = permissions(name)["allow"]
    assert allow[:3] == READ_TOOLS
    assert all(rule.startswith("Edit(./") or rule.startswith("Edit(**/") for rule in allow[3:])
    assert len(allow) > 3


def test_qa_acceptance_allow_is_the_tests_allow_plus_the_task_files_only():
    tests = permissions("qa-settings.json")["allow"]
    acceptance = permissions("qa-acceptance-settings.json")["allow"]
    assert [rule for rule in acceptance if rule not in tests] == ["Edit(./tasks/*.md)"]
    assert [rule for rule in tests if rule not in acceptance] == []


# --- 6. Developer and Reviewer ---

@pytest.mark.parametrize("pattern", ["Edit(./tasks/**)", "Edit(./docs/factory/**)"])
def test_developer_settings_deny_editing_tasks_and_factory_docs(pattern):
    assert pattern in permissions("developer-settings.json")["deny"]


@pytest.mark.parametrize("path", ["tasks/001.md", "tasks/sub/x.md", "docs/factory/x/spec.md",
                                  "Docs/Factory/x/spec.md"])
def test_developer_cannot_edit_those_paths_but_can_read_them(path):
    assert not may_edit("developer-settings.json", path)
    deny = permissions("developer-settings.json")["deny"]
    assert not [rule for rule in deny if rule.startswith("Read(")
                and (matches(rule[5:-1], path))]


def test_developer_still_edits_ordinary_code():
    perms = permissions("developer-settings.json")
    assert perms["allow"] == ["Read", "Edit", "Write", "Glob", "Grep"]
    assert not any(matches(p, "src/x.py") for p in edit_patterns(perms["deny"]))
    assert not any(matches(p, "app/core.py") for p in edit_patterns(perms["deny"]))


def test_reviewer_has_no_edit_or_write_allow():
    assert permissions("reviewer-settings.json")["allow"] == ["Read", "Glob", "Grep"]
