"""scripts/make_tests.run_hooks_in_container: the host side of the formatter run (e2-plan, 14a).
container.run_container is replaced by tests/container_fake.HooksRun: no Docker starts."""
import json

import container_fake
import pytest

from infrastructure import container
from infrastructure.local_ports import make_tests

REPORT = {"run_code": 0, "changed": {}, "removed": [], "others": [], "over_limit": False,
          "log": ""}


def make_project(tmp_path):
    project = tmp_path / "project"
    (project / "app").mkdir(parents=True)
    (project / "app" / "m.py").write_text("x=1\n")
    (project / "tests").mkdir()
    (project / "tests" / "test_m.py").write_text("def test_m(): pass\n")
    return project


def test_the_script_runs_with_the_command_and_files_over_the_code_and_the_tests(
        tmp_path, monkeypatch):
    run = container_fake.HooksRun(REPORT)
    monkeypatch.setattr(container, "run_container", run)
    report, problem = make_tests.run_hooks_in_container(
        "img", make_project(tmp_path), ["ruff", "format"], ["app/m.py"])
    assert (report, problem) == (REPORT, None)
    call = run.calls[0]
    assert call.image == "img" and call.timeout == make_tests.HOOKS_TIMEOUT == 300
    assert call.cmd[:3] == ["python", "-I", "/tests/hooks_in_container.py"]
    assert json.loads(call.cmd[3]) == {"command": ["ruff", "format"], "files": ["app/m.py"]}
    assert call.app == ["app/m.py"]
    assert call.tests == ["hooks_in_container.py", "tests/test_m.py"]


def test_a_timeout_and_a_missing_or_broken_report_are_problems(tmp_path, monkeypatch):
    project = make_project(tmp_path)
    for run in (container_fake.HooksRun(timed_out=True), container_fake.HooksRun(),
                container_fake.HooksRun(raw=b"not json")):
        monkeypatch.setattr(container, "run_container", run)
        report, problem = make_tests.run_hooks_in_container("img", project, ["fmt"], ["app/m.py"])
        assert report is None
        assert problem.startswith(("timed out after 300 s", "no usable hooks report"))


@pytest.mark.parametrize("bad", [
    [], {**REPORT, "run_code": "0"}, {**REPORT, "run_code": True}, {**REPORT, "changed": []},
    {**REPORT, "changed": {"a": 1}}, {**REPORT, "removed": "a"}, {**REPORT, "others": [1]},
    {**REPORT, "over_limit": 0}, {**REPORT, "log": None},
    {k: v for k, v in REPORT.items() if k != "log"}])
def test_a_report_of_the_wrong_shape_is_a_problem(tmp_path, monkeypatch, bad):
    monkeypatch.setattr(container, "run_container", container_fake.HooksRun(bad))
    report, problem = make_tests.run_hooks_in_container(
        "img", make_project(tmp_path), ["fmt"], ["app/m.py"])
    assert report is None and problem == "no usable hooks report: not a hooks report"
