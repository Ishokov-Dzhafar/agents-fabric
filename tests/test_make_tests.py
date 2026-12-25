"""The CLI of scripts/make_tests.py. The container is replaced by tests/container_fake.py, which
runs the real pytest on the host, so these tests see real pytest results."""
import contextlib
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import container_fake
import pytest

from infrastructure import container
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


SECRET_FILES = [".env", ".env.local", ".ENV.local", "config/.env", "a/b/.env.production",
                "tests/.env", ".env.template"]
RUN_FILES = [".runs/state.json", "a/b/.runs/log/run.jsonl", "tests/.runs/state.json"]
ENV_FOLDER_FILES = [".env/value.txt", "a/.env/bin/activate"]
TEMPLATE_FILES = [".env.example", ".env.sample", "config/.env.example"]
ORDINARY_FILES = ["env.py", "config/env", "runs/report.py"]


def write_fakes(root, names):
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("FAKE_TOKEN=not-a-real-value\n")


def copied(tmp_path, names):
    """The files copy_files takes from a project holding `names`, when every file is wanted."""
    source, dest = tmp_path / "source", tmp_path / "dest"
    write_fakes(source, names)
    dest.mkdir()
    make_tests.copy_files(source, dest, lambda rel: True)
    return sorted(path.relative_to(dest).as_posix() for path in dest.rglob("*") if path.is_file())


@pytest.mark.parametrize("name", SECRET_FILES)
def test_copy_leaves_out_env_files(tmp_path, name):
    assert copied(tmp_path, [name, "app.py"]) == ["app.py"]


@pytest.mark.parametrize("name", ENV_FOLDER_FILES)
def test_copy_leaves_out_env_folders(tmp_path, name):
    assert copied(tmp_path, [name, "app.py"]) == ["app.py"]


@pytest.mark.parametrize("name", RUN_FILES)
def test_copy_leaves_out_runs_folders(tmp_path, name):
    assert copied(tmp_path, [name, "app.py"]) == ["app.py"]


def test_copy_keeps_env_templates_and_ordinary_files(tmp_path):
    names = TEMPLATE_FILES + ORDINARY_FILES
    assert copied(tmp_path, names) == sorted(names)


def make_project_with_secrets(tmp_path):
    project = make_project(tmp_path, PASSING)
    write_fakes(project, SECRET_FILES + RUN_FILES + [".env.example", "tests/.env.example"])
    return project


def assert_no_secrets(call):
    taken = [*call.app, *call.tests]
    assert [name for name in SECRET_FILES + RUN_FILES if Path(name).as_posix() in taken] == []
    assert ".env.example" in call.app and "tests/.env.example" in call.tests


def test_the_test_run_gets_no_env_files_and_no_runs_folders(tmp_path, monkeypatch):
    seen = container_fake.HooksRun()  # it only notes the files; no report is needed
    monkeypatch.setattr(container, "run_container", seen)
    project = make_project_with_secrets(tmp_path)
    make_tests.run_in_container("img", project, project)
    assert_no_secrets(seen.calls[0])


def test_the_mutation_run_gets_no_env_files_and_no_runs_folders(tmp_path, monkeypatch):
    seen = container_fake.MutationRun()
    monkeypatch.setattr(container, "run_container", seen)
    make_tests.run_mutation_in_container("img", make_project_with_secrets(tmp_path), [])
    assert_no_secrets(seen.calls[0])


def test_the_hooks_run_gets_no_env_files_and_no_runs_folders(tmp_path, monkeypatch):
    seen = container_fake.HooksRun()
    monkeypatch.setattr(container, "run_container", seen)
    make_tests.run_hooks_in_container("img", make_project_with_secrets(tmp_path), ["fmt"], [])
    assert_no_secrets(seen.calls[0])
