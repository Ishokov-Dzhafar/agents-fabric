"""domain.path_rules.stage_allows: which paths a stage may change."""
import os

import pytest

from domain.path_rules import is_protected, is_test_path, stage_allows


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
