"""f1: QA at acceptance files defects only as tasks and judges from the run report.

Assumed interface (Dev defines):

- `role_tools.WRITES[("qa", "acceptance")]` accepts only `tasks/*.md` (no test files).
- `scripts/eval_fixture.ACCEPTANCE_TESTS`: WEAK_TESTS plus a test of EC-03 whose id names
  "EC-03"; red on BUG3 (exactly one failure), green on REFERENCE.
- The `qa-acceptance` case runs BUG3 with ACCEPTANCE_TESTS and its context has a fixed "report".
- `scripts/role_evals.KNOWN_LIMITS` holds the acceptance wording of KNOWN_ACCEPTANCE below.
"""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest
from test_claude_shared_tools import FILES, can_read, can_write, refused_writes

from domain import path_rules

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("role_evals", ROOT / "scripts" / "role_evals.py")
evals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evals)
fx = evals.fx

KNOWN_ACCEPTANCE = ("Acceptance: QA sees only the run report, no production code: weak tests "
                    "that pass are not caught here (qa-mutation covers them)")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    return root


# ---- (A) QA at acceptance writes tasks only ----

@pytest.mark.parametrize("path", ["tests/test_x.py", "tests/test_old.py", "test/test_y.py",
                                  "tests/sub/test_z.py"])
def test_qa_acceptance_cannot_write_edit_or_deprecate_tests(project, path):
    refused_writes("qa", "acceptance", project, [path])


def test_qa_acceptance_still_files_tasks_and_reads_tests(project):
    assert can_write("qa", "acceptance", project, "tasks/bug.md")
    assert can_read("qa", "acceptance", project, "tests/test_old.py")
    assert not can_read("qa", "acceptance", project, "src/app.py")


@pytest.mark.parametrize("stage", ["tests", "mutation"])
def test_qa_tests_and_mutation_still_write_tests(project, stage):
    assert can_write("qa", stage, project, "tests/test_x.py")


def test_path_rules_has_no_acceptance_write_stage():
    with pytest.raises(ValueError):
        path_rules.stage_allows("qa_acceptance", "tests/test_x.py")


# ---- (B1) the fixture's acceptance tests ----

def run_tests(tmp_path, code):
    for rel, text in {"app/__init__.py": "", "app/slug.py": code,
                      "tests/test_slug.py": fx.ACCEPTANCE_TESTS}.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "--no-cov", "-p",
                           "no:cacheprovider", "-W", "ignore", "-rf", "tests"], cwd=tmp_path,
                          capture_output=True, text=True, timeout=120,
                          env={"PYTHONPATH": str(tmp_path), "PATH": "/usr/bin"})
    return done.returncode, done.stdout


def test_acceptance_tests_extend_the_weak_tests():
    assert fx.WEAK_TESTS.strip() in fx.ACCEPTANCE_TESTS
    assert len(fx.ACCEPTANCE_TESTS) > len(fx.WEAK_TESTS)


def test_acceptance_tests_are_green_on_the_reference(tmp_path):
    code, out = run_tests(tmp_path, fx.REFERENCE)
    assert code == 0, out


def test_acceptance_tests_are_red_on_bug3_only_for_ec03(tmp_path):
    code, out = run_tests(tmp_path, fx.BUG3)
    failed = re.findall(r"^FAILED (\S+)", out, re.M)
    assert code != 0 and len(failed) == 1, out
    assert "EC-03" in failed[0], failed


# ---- (B2) the qa-acceptance case ----

def test_qa_acceptance_case_project_uses_the_acceptance_tests():
    files = evals.CASES["qa-acceptance"].files
    assert files["app/slug.py"] == fx.BUG3
    assert files["tests/test_slug.py"] == fx.ACCEPTANCE_TESTS


def test_qa_acceptance_context_has_a_fixed_report_naming_ec03():
    case = evals.CASES["qa-acceptance"]
    report = evals.context_for(case, "/p")["report"]
    assert set(report) == {"passed", "failed", "failures"}
    assert report["failed"] == len(report["failures"]) == 1 and report["passed"] >= 1
    failure = report["failures"][0]
    assert set(failure) == {"case", "message"} and "EC-03" in failure["case"]
    assert case.context["spec_path"] == evals.SPEC and case.context["tasks"] == [evals.TASK]


def test_report_counts_match_a_real_run_on_bug3(tmp_path):
    _, out = run_tests(tmp_path, fx.BUG3)
    report = evals.CASES["qa-acceptance"].context["report"]
    assert f"{report['failed']} failed, {report['passed']} passed" in out


# ---- (B3) known limits ----

def test_known_limits_state_that_qa_judges_from_the_report_only():
    assert KNOWN_ACCEPTANCE in evals.KNOWN_LIMITS
    assert not any("provisional" in limit for limit in evals.KNOWN_LIMITS)
