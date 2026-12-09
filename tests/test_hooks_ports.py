"""LocalPorts runs the project's declared formatter before the tests (e2-plan, task 14a).
container.run_container is a dispatcher: the hooks script gets tests/container_fake.HooksRun, the
test command the fake that runs pytest with the host's python. No Docker starts."""
import json

import container_fake
import pytest

from infrastructure import container
from infrastructure.local_ports import LocalPorts

DECLARED = '[tool.factory]\nformat = ["ruff", "format"]\n'


def make_project(tmp_path, pyproject=DECLARED):
    project = tmp_path / "project"
    (project / "app").mkdir(parents=True)
    (project / "app" / "a.py").write_text("x=1\n")
    (project / "tests").mkdir()
    (project / "tests" / "test_a.py").write_text("def test_a(): assert True\n")
    (project / "pyproject.toml").write_text(pyproject)
    return project


@pytest.fixture
def world(monkeypatch):
    """world(report, changed=[...]): the formatter answers `report`; `changed` are the agent's
    changed paths. Returns the order of what ran."""
    def install(report=None, changed=("app/a.py",), **kw):
        hooks_run = container_fake.HooksRun(report, **kw)
        order = []

        def run(image, app, tests, out, cmd, timeout):
            if "-I" in cmd:
                order.append("hooks")
                return hooks_run(image, app, tests, out, cmd, timeout)
            order.append("tests")
            return container_fake.run_container(image, app, tests, out, cmd, timeout)
        monkeypatch.setattr(container, "run_container", run)
        monkeypatch.setattr(LocalPorts, "changed_paths", lambda self, project: list(changed))
        return order, hooks_run
    return install


def formatted(**fields):
    return {"run_code": 0, "changed": {}, "removed": [], "others": [], "over_limit": False,
            "log": "", **fields}


def test_the_developers_changed_file_is_formatted_and_the_tests_run_after_it(tmp_path, world):
    order, _ = world(formatted(changed={"app/a.py": "x = 1\n"}))
    project = make_project(tmp_path)
    ok, report = LocalPorts().verify_code(str(project), {}, "developer")
    assert ok and order == ["hooks", "tests"]
    assert (project / "app" / "a.py").read_text() == "x = 1\n"
    assert report["hooks"] == {"ran": True, "taken": ["app/a.py"], "rejected": [], "failed": ""}


def test_without_a_declaration_nothing_is_formatted_and_the_report_is_unchanged(tmp_path, world):
    order, _ = world(formatted())
    ok, report = LocalPorts().verify_code(str(make_project(tmp_path, "[tool.other]\nx = 1\n")), {})
    assert ok and order == ["tests"] and "hooks" not in report


def test_a_stage_with_no_file_of_its_own_starts_no_container_and_names_what_it_skipped(
        tmp_path, world):
    order, _ = world(formatted(), changed=["tests/test_a.py", "pyproject.toml"])
    ok, report = LocalPorts().verify_code(str(make_project(tmp_path)), {}, "developer")
    assert order == ["tests"]
    assert report["hooks"] == {"ran": False, "taken": [], "rejected": [
        "tests/test_a.py", "pyproject.toml"], "failed": ""}


def test_a_formatter_that_fails_is_a_failed_check_with_its_first_line_and_changes_nothing(
        tmp_path, world):
    world(formatted(run_code=1, log="error: cannot parse a.py",
                    changed={"app/a.py": "x = 1\n"}))
    project = make_project(tmp_path)
    ok, report = LocalPorts().verify_code(str(project), {})
    assert not ok and report["passed"] == 1  # the tests still ran, on the agent's own file
    assert report["hooks"] == {"ran": True, "taken": [], "rejected": [],
                               "failed": "error: cannot parse a.py"}
    assert (project / "app" / "a.py").read_text() == "x=1\n"


def test_a_formatter_that_fails_without_output_still_says_so(tmp_path, world):
    world(formatted(run_code=2))
    ok, report = LocalPorts().verify_code(str(make_project(tmp_path)), {})
    assert not ok and report["hooks"]["failed"] == "the formatter exited with code 2"


def test_the_new_tests_check_formats_only_test_files_and_a_failing_formatter_fails_it(
        tmp_path, world):
    order, run = world(formatted(run_code=1, log="boom"), changed=["app/a.py", "tests/test_a.py"])
    project = make_project(tmp_path)
    (project / "tests" / "test_a.py").write_text("def test_a(): assert False\n")
    ok, report = LocalPorts().check_new_tests_fail(str(project), {})
    assert not ok and report["failed"] == 1 and report["hooks"]["rejected"] == ["app/a.py"]
    assert report["hooks"]["failed"] == "boom"
    assert json.loads(run.calls[0].cmd[3])["files"] == ["tests/test_a.py"]


@pytest.mark.parametrize("fields, message", [
    ({"timed_out": True}, "timed out"), ({"raw": b"nope"}, "no usable hooks report"),
    ({"report": formatted(over_limit=True)}, "too many or too large")])
def test_a_formatter_that_could_not_run_is_a_sandbox_error_and_changes_nothing(
        tmp_path, world, fields, message):
    from application.ports import SandboxError
    order, _ = world(**{"report": None, **fields}, changed=["app/a.py", "tests/test_a.py"])
    project = make_project(tmp_path)
    for method in (LocalPorts().check_new_tests_fail, LocalPorts().verify_code):
        with pytest.raises(SandboxError, match=message):
            method(str(project), {})
    assert order == ["hooks", "hooks"]  # the tests did not run
    assert (project / "app" / "a.py").read_text() == "x=1\n"


def test_the_log_gets_only_counters_of_the_formatter_run(tmp_path, world, logs_dir):
    from infrastructure import logs
    world(formatted(changed={"app/a.py": "x = 1\n"}, others=["SECRET/other.py"], log="SECRET-LOG"))
    with logs.to_files():
        LocalPorts().verify_code(str(make_project(tmp_path)), {})
    text = (logs_dir / "debug.log").read_text(encoding="utf-8")
    assert "hooks_done ran=True taken=1 rejected=1 failed=False" in text
    assert "SECRET" not in text and "app/a.py" not in text
