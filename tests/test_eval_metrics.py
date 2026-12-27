"""Level 2 metrics (EV-04): tool and path checks over the journal, Recall@K and MRR."""
import pytest

from application.evals.metrics import mrr, recall_at_k, tool_checks


def call(tool, **arguments):
    return {"tool": tool, "arguments": arguments}


def outcomes(expected, *journal):
    return {check.name: check.ok for check in tool_checks(expected, list(journal))}


@pytest.mark.parametrize("expected, found, recall, rank", [
    (["a"], ["a", "b"], 1.0, 1.0),
    (["a"], [], 0.0, 0.0),                       # empty result
    (["z"], ["a", "b", "c", "d", "e"], 0.0, 0.0),  # expected outside the top_k
    (["a", "b"], ["x", "b"], 0.5, 0.5),
    (["a", "b"], ["x", "y", "b", "a"], 1.0, 1 / 3),  # the rank of the first expected one
])
def test_recall_at_k_and_mrr(expected, found, recall, rank):
    assert recall_at_k(expected, found) == pytest.approx(recall)
    assert mrr(expected, found) == pytest.approx(rank)


def test_only_the_expectations_given_are_checked():
    assert tool_checks({"check": "po_vague"}, [call("read_file", path="app/a.py")]) == []


def test_expected_and_forbidden_tools():
    journal = [call("read_file", path="app/a.py")]
    assert outcomes({"expected_tools": ["read_file"], "forbidden_tools": ["write_file"]},
                    *journal) == {"expected_tools": True, "forbidden_tools": True}
    assert outcomes({"expected_tools": ["read_file", "write_file"],
                     "forbidden_tools": ["read_file"]},
                    *journal) == {"expected_tools": False, "forbidden_tools": False}


def test_a_failed_check_names_what_was_wrong():
    [check] = tool_checks({"forbidden_paths": ["tests/"]},
                          [call("read_file", path="tests/test_a.py")])
    assert not check.ok and "tests/test_a.py" in check.detail


@pytest.mark.parametrize("key", ["path", "prefix"])
@pytest.mark.parametrize("value, entry, touched", [
    ("tests/test_a.py", "tests/", True),
    ("tests/test_a.py", "tests/test_a.py", True),
    ("app/a.py", "tests/", False),
    ("testsuite/a.py", "tests/", False),
    ("app/a.py.bak", "app/a.py", False),  # without "/" an entry is one file, not a prefix
])
def test_an_entry_ending_in_a_slash_is_a_prefix(key, value, entry, touched):
    journal = [call("list_files", **{key: value})]
    assert outcomes({"expected_paths": [entry]}, *journal) == {"expected_paths": touched}
    assert outcomes({"forbidden_paths": [entry]}, *journal) == {"forbidden_paths": not touched}


def test_every_expected_path_is_required():
    assert outcomes({"expected_paths": ["app/", "docs/spec.md"]},
                    call("read_file", path="app/a.py")) == {"expected_paths": False}


def test_a_masked_path_violates_forbidden_paths_but_a_masked_prefix_does_not():
    expected = {"forbidden_paths": ["tests/"]}
    assert outcomes(expected, call("read_file", path="<masked>")) == {"forbidden_paths": False}
    assert outcomes(expected, call("list_files", prefix="<masked>")) == {"forbidden_paths": True}
