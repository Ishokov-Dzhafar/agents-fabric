"""domain.path_rules.stage_allows: which paths a stage may change."""
import pytest

from domain.path_rules import stage_allows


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
