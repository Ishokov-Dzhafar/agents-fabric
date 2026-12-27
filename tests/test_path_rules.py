"""domain.path_rules: test paths, protected paths and which paths a stage may change."""
import importlib.machinery
import os

import pytest

from domain import path_rules
from domain.path_rules import is_protected, is_test_path, stage_allows
from infrastructure import workspace


@pytest.mark.parametrize("stage", ["qa_tests", "qa_mutation"])
def test_qa_stages_may_change_only_test_paths(stage):
    assert stage_allows(stage, "tests/test_a.py")
    assert not stage_allows(stage, "app/a.py")


def test_developer_may_change_neither_tests_nor_protected_paths():
    assert stage_allows("developer", "app/a.py")
    assert not stage_allows("developer", "tests/test_a.py")
    assert not stage_allows("developer", "pyproject.toml")
    assert not stage_allows("developer", ".github/ci.yml")


def test_an_unknown_stage_is_an_error_not_a_default():
    with pytest.raises(ValueError, match="stage"):
        stage_allows("reviewer", "app/a.py")


def test_is_test_path_recognizes_posix_paths_when_os_sep_is_a_backslash(monkeypatch):
    # RR-17: callers pass posix paths. On a host where os.sep == "\\" a multi-segment
    # posix path must still split, or the tests/ exclusion silently breaks.
    monkeypatch.setattr(os, "sep", "\\")
    assert is_test_path("tests/test_x.py")
    assert is_test_path("src/tests/test_x.py")
    assert not is_test_path("app/main.py")


def test_is_protected_recognizes_posix_paths_when_os_sep_is_a_backslash(monkeypatch):
    monkeypatch.setattr(os, "sep", "\\")
    assert is_protected(".github/workflows/ci.yml")
    assert not is_protected("docs/guide.md")


def test_qa_stage_allows_posix_test_path_when_os_sep_is_a_backslash(monkeypatch):
    monkeypatch.setattr(os, "sep", "\\")
    assert stage_allows("qa_tests", "tests/test_a.py")


# APFS opens the real file for the aliases: "\u017f" folds to "s" and "\ufb06" to "st".
@pytest.mark.parametrize("name", [
    "test/helpers.py", "test_app.py", "app_test.py", "conftest.py", "pytest.ini", "tox.ini",
    "src/tests.py", "src/test.py", ".pytest.ini", "pytest.toml", ".pytest.toml",
    "src/__pycache__/app.cpython-315.pyc", ".pytest_cache/v/cache/lastfailed",
    "te\u017fts/x.py", "te\ufb06/helpers.py", "src/te\ufb06_x.py", "src/app_te\ufb06.py",
    "confte\u017ft.py", "pyte\ufb06.ini", ".pyte\ufb06_cache/x",
])
def test_test_paths(name):
    assert is_test_path(name)


@pytest.mark.parametrize("name", [
    "pyproject.toml", "setup.cfg", "AGENTS.md", "CLAUDE.md", ".mcp.json", ".git/config",
    "sub/.Git/index", ".github/workflows/ci.yml", ".claude/settings.json", ".gitattributes",
    "app/.GitAttributes", "AGENT\u017f.md", "\u017fetup.cfg", ".claude/\u017fettings.json",
])
def test_protected_paths(name):
    assert is_protected(name)


@pytest.mark.parametrize("name", [
    "domain/path_rules.py", "DOMAIN/Path_Rules.py", "domain/path_rules/__init__.py",
    "domain/path_rules/__init__.pyc", "Domain/PATH_RULES/sub/x.py", "domain/path_rules.so",
    *("domain/path_rules" + suffix for suffix in importlib.machinery.EXTENSION_SUFFIXES),
])
def test_the_path_rules_and_what_would_shadow_them_are_protected(name):
    assert is_protected(name.replace("/", os.sep))


@pytest.mark.parametrize("name", [
    "path_rules.py", "app/path_rules.py", "orchestrator/domain/path_rules.py",
    "src/domain/path_rules.py", "orchestrator/__init__.py", "domain/__init__.py",
    "orchestrator/domain/path_rules/__init__.py", "domain/path_rules.pyi",
    "domain/path_rules_extra.py", "domain/path_rules_extra/__init__.py",
    "app/path_rules/__init__.py",
])
def test_neighbours_of_the_path_rules_are_not_protected(name):
    assert not is_protected(name.replace("/", os.sep))


def test_path_rules_have_one_definition():
    assert workspace.is_test_path is path_rules.is_test_path
    assert workspace.is_protected is path_rules.is_protected
