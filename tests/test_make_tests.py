"""The CLI of scripts/make_tests.py. The container is replaced by tests/container_fake.py, which
runs the real pytest on the host, so these tests see real pytest results."""
import contextlib
import io
import json
import os
from types import SimpleNamespace
from unittest import mock

from infrastructure.local_ports import make_tests


def run(tmp_path, *args):
    """main() in this process, from tmp_path; the result looks like a CompletedProcess."""
    out, err = io.StringIO(), io.StringIO()
    with (mock.patch.dict(os.environ, FACTORY_RUNS_DIR=str(tmp_path / "runs")),
          contextlib.chdir(tmp_path), contextlib.redirect_stdout(out),
          contextlib.redirect_stderr(err)):
        returncode = make_tests.main(list(args))
    return SimpleNamespace(returncode=returncode, stdout=out.getvalue(), stderr=err.getvalue())


def make_project(tmp_path, test_source):
    project = tmp_path / "project"
    (project / "tests").mkdir(parents=True)
    (project / "app.py").write_text("def one():\n    return 1\n")
    (project / "tests" / "test_app.py").write_text(test_source)
    return project


PASSING = "from app import one\n\ndef test_one():\n    assert one() == 1\n"


def test_reset_prints_budget(tmp_path):
    project = make_project(tmp_path, PASSING)
    result = run(tmp_path, "--reset", "3", str(project))
    assert result.returncode == 0
    assert json.loads(result.stdout) == {"runs_left": 3}


def test_no_budget_is_refused(tmp_path):
    project = make_project(tmp_path, PASSING)
    result = run(tmp_path, str(project))
    assert result.returncode == 1
    assert json.loads(result.stdout) == {"error": "no runs left", "runs_left": 0}


def test_passing_project_reports_and_decrements(tmp_path):
    project = make_project(tmp_path, PASSING)
    run(tmp_path, "--reset", "2", str(project))
    result = run(tmp_path, str(project))
    assert result.returncode == 0
    assert json.loads(result.stdout) == {
        "passed": 1, "failed": 0, "failures": [], "runs_left": 1,
    }


FAILING = (
    "def test_one():\n"
    "    x = 2\n"
    '    assert x == 1, "TC-001: expected 1"\n'
)


def test_failure_reports_case_and_message_without_source(tmp_path):
    project = make_project(tmp_path, FAILING)
    run(tmp_path, "--reset", "1", str(project))
    result = run(tmp_path, str(project))
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["passed"] == 0
    assert report["failed"] == 1
    assert report["failures"][0]["case"] == "test_one"
    assert "TC-001" in report["failures"][0]["message"]
    assert "x == 1" not in result.stdout + result.stderr
    assert "Traceback" not in result.stdout + result.stderr


def test_only_five_failures_listed(tmp_path):
    source = "".join(f"def test_{i}():\n    assert False, 'TC-{i}'\n" for i in range(7))
    project = make_project(tmp_path, source)
    run(tmp_path, "--reset", "1", str(project))
    report = json.loads(run(tmp_path, str(project)).stdout)
    assert report["failed"] == 7
    assert len(report["failures"]) == 5


def test_long_message_truncated_to_first_line_300_chars(tmp_path):
    source = "def test_long():\n    assert False, 'A' * 500 + '\\nsecond'\n"
    project = make_project(tmp_path, source)
    run(tmp_path, "--reset", "1", str(project))
    message = json.loads(run(tmp_path, str(project)).stdout)["failures"][0]["message"]
    assert len(message) == 300
    assert "second" not in message


def test_exhausted_budget_refuses_next_call(tmp_path):
    project = make_project(tmp_path, PASSING)
    run(tmp_path, "--reset", "1", str(project))
    assert json.loads(run(tmp_path, str(project)).stdout)["runs_left"] == 0
    result = run(tmp_path, str(project))
    assert result.returncode == 1
    assert json.loads(result.stdout) == {"error": "no runs left", "runs_left": 0}


def test_import_error_sets_short_error(tmp_path):
    project = make_project(tmp_path, "import missing_module_xyz\n\ndef test_a():\n    pass\n")
    run(tmp_path, "--reset", "1", str(project))
    result = run(tmp_path, str(project))
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["error"]
    assert "\n" not in report["error"] and len(report["error"]) <= 300
    assert "Traceback" not in result.stdout + result.stderr
    assert "import missing_module_xyz" not in result.stdout + result.stderr


def test_no_tests_collected_sets_error(tmp_path):
    project = make_project(tmp_path, "x = 1\n")
    run(tmp_path, "--reset", "1", str(project))
    result = run(tmp_path, str(project))
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"] == "no tests collected"


def test_original_project_unchanged(tmp_path):
    project = make_project(tmp_path, FAILING)
    before = sorted(p.relative_to(project) for p in project.rglob("*"))
    run(tmp_path, "--reset", "1", str(project))
    run(tmp_path, str(project))
    assert sorted(p.relative_to(project) for p in project.rglob("*")) == before


def test_full_lists_the_cases_and_keeps_budget(tmp_path):
    project = make_project(tmp_path, FAILING)
    run(tmp_path, "--reset", "2", str(project))
    result = run(tmp_path, "--full", str(project))
    assert result.returncode == 1
    assert "FAILED test_one: AssertionError: TC-001: expected 1" in result.stdout
    assert "1 failed" in result.stdout
    assert json.loads(run(tmp_path, str(project)).stdout)["runs_left"] == 1


def test_timeout_reports_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setattr(make_tests, "TIMEOUT", 1)
    project = make_project(tmp_path, "import time\n\ndef test_slow():\n    time.sleep(30)\n")
    make_tests.save_runs(project, 1)
    assert make_tests.developer_run(project) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["error"] == "timed out after 1 s"
    assert report["runs_left"] == 0


def test_reset_records_active_project(tmp_path):
    project = make_project(tmp_path, PASSING)
    run(tmp_path, "--reset", "1", "project")
    active = json.loads((tmp_path / "runs" / "active.json").read_text())
    assert active == {"project": str(project.resolve())}


def test_zero_testcases_with_exit_0_is_error(tmp_path):
    project = make_project(tmp_path, PASSING)
    (project / "app.py").write_text("import os\nos._exit(0)\n")
    run(tmp_path, "--reset", "1", str(project))
    result = run(tmp_path, str(project))
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"].startswith("no usable test report")


def test_nonzero_exit_without_failures_is_error(tmp_path):
    project = make_project(tmp_path, PASSING)
    (project / "conftest.py").write_text(
        "def pytest_sessionfinish(session):\n    session.exitstatus = 7\n")
    run(tmp_path, "--reset", "1", str(project))
    result = run(tmp_path, str(project))
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert (report["passed"], report["failed"]) == (1, 0)
    assert report["error"] == "pytest exited with code 7"


def test_full_names_passing_tests(tmp_path):
    project = make_project(tmp_path, PASSING)
    result = run(tmp_path, "--full", str(project))
    assert result.returncode == 0
    assert "PASSED test_one" in result.stdout
