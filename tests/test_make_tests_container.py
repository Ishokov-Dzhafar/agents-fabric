"""scripts/make_tests.py runs a project's tests only in the container (e2-plan, task 12).

container.run_container is replaced by a recorder: nothing here starts pytest or Docker.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_container import FAKE_DOCKER

from application.ports import SandboxError
from infrastructure import container
from infrastructure.local_ports import make_tests

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "make_tests.py"
TWO_PASSED = '<testsuite><testcase name="test_a"/><testcase name="test_b"/></testsuite>'


def tree(folder):
    """Every path below `folder` that is not a plain folder (a symlink to one counts)."""
    return sorted(str(path.relative_to(folder)) for path in folder.rglob("*")
                  if path.is_symlink() or not path.is_dir())


class Recorder:
    """Takes the place of container.run_container: notes what it got, writes a canned report."""

    def __init__(self, junit=TWO_PASSED, returncode=0, timed_out=False, detail=""):
        self.junit, self.returncode, self.timed_out = junit, returncode, timed_out
        self.detail = detail
        self.calls = []

    def __call__(self, image, app, tests, out, cmd, timeout):
        self.calls.append({"image": image, "app": tree(app), "tests": tree(tests),
                           "cmd": cmd, "timeout": timeout})
        if self.junit is not None:
            (out / "report.xml").write_text(self.junit)
        return container.Result(None if self.timed_out else self.returncode, self.timed_out,
                                self.detail)


@pytest.fixture
def recorder(monkeypatch):
    recorder = Recorder()
    monkeypatch.setattr(container, "run_container", recorder)
    return recorder


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


def make_project(tmp_path):
    project = tmp_path / "project"
    (project / "tests").mkdir(parents=True)
    (project / "app.py").write_text("def one():\n    return 1\n")
    (project / "tests" / "test_app.py").write_text("def test_one():\n    pass\n")
    return project


def test_developer_run_gives_the_container_the_code_and_the_tests_apart(
        tmp_path, recorder, capsys):
    project = make_project(tmp_path)
    make_tests.save_runs(project, 2)
    assert make_tests.developer_run(project) == 0
    [call] = recorder.calls
    assert call["app"] == ["app.py"]
    assert call["tests"] == ["tests/test_app.py"]
    assert call["timeout"] == 300
    assert json.loads(capsys.readouterr().out) == {
        "passed": 2, "failed": 0, "failures": [], "runs_left": 1}


def test_git_environments_caches_and_symlinks_are_not_copied(tmp_path, recorder, capsys):
    project = make_project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("host secret")
    for name in (".git/HEAD", "venv/lib.py", ".venv/lib.py", "node_modules/m.js",
                 "__pycache__/app.pyc", "tests/__pycache__/test_app.pyc"):
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text("x")
    (project / "link.txt").symlink_to(outside / "secret.txt")
    (project / "linked").symlink_to(outside)
    (project / "tests" / "test_link.py").symlink_to(outside / "secret.txt")
    make_tests.save_runs(project, 1)
    make_tests.developer_run(project)
    [call] = recorder.calls
    assert call["app"] == ["app.py"]
    assert call["tests"] == ["tests/test_app.py"]


def test_pytest_settings_come_from_the_factory_not_the_project(tmp_path, recorder):
    make_tests.save_runs(make_project(tmp_path), 1)
    make_tests.developer_run(tmp_path / "project")
    assert recorder.calls[0]["cmd"] == [
        "python", "-m", "pytest", "-q", "-c", "/dev/null", "--rootdir=/tests",
        "--confcutdir=/tests", "-p", "no:cacheprovider", "--junitxml=/out/report.xml", "/tests"]


def test_the_test_image_of_the_project_is_the_one_checked_and_used(tmp_path, recorder, monkeypatch):
    checked = []
    monkeypatch.setattr(container, "image_ready",
                        lambda project, image: checked.append((project, image)))
    project = make_project(tmp_path)
    make_tests.save_runs(project, 1)
    make_tests.developer_run(project)
    assert checked == [(project, "factory-test:project")]
    assert recorder.calls[0]["image"] == "factory-test:project"


def test_without_the_image_the_error_propagates_and_no_run_is_spent(
        tmp_path, recorder, monkeypatch):
    def missing(project, image):
        raise SandboxError("the test image is missing")
    monkeypatch.setattr(container, "image_ready", missing)
    project = make_project(tmp_path)
    make_tests.save_runs(project, 2)
    with pytest.raises(SandboxError, match="missing"):
        make_tests.developer_run(project)
    assert recorder.calls == []
    assert make_tests.load_runs(project) == 2


def test_a_sandbox_error_during_the_run_spends_no_run_either(tmp_path, monkeypatch):
    def broken(*args):
        raise SandboxError("docker exited with code 125")
    monkeypatch.setattr(container, "run_container", broken)
    project = make_project(tmp_path)
    make_tests.save_runs(project, 2)
    with pytest.raises(SandboxError, match="125"):
        make_tests.developer_run(project)
    assert make_tests.load_runs(project) == 2


def test_a_missing_or_corrupt_report_is_a_failed_run_that_spends_a_run(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(container, "run_container", Recorder(junit="<testsuite"))
    project = make_project(tmp_path)
    make_tests.save_runs(project, 2)
    assert make_tests.developer_run(project) == 1
    assert json.loads(capsys.readouterr().out) == {
        "passed": 0, "failed": 0, "failures": [], "runs_left": 1,
        "error": "no usable test report: the report is not valid JUnit XML"}


def test_a_timeout_is_a_failed_run_with_a_clear_message(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(container, "run_container", Recorder(junit=None, timed_out=True))
    project = make_project(tmp_path)
    make_tests.save_runs(project, 2)
    assert make_tests.developer_run(project) == 1
    assert json.loads(capsys.readouterr().out) == {
        "passed": 0, "failed": 0, "failures": [], "runs_left": 1,
        "error": "timed out after 300 s"}


FULL = ('<testsuite><testcase name="test_a"/>'
        '<testcase name="test_b"><failure message="AssertionError: TC-1&#10;assert 2 == 1"/>'
        '</testcase><testcase name="test_c"><skipped message="not now"/></testcase>'
        '<testcase name="test_d"><error message="ImportError: no x"/></testcase></testsuite>')


def test_full_lists_every_case_from_the_report_and_returns_the_pytest_exit_code(
        tmp_path, monkeypatch, capsys):
    recorder = Recorder(junit=FULL, returncode=1)
    monkeypatch.setattr(container, "run_container", recorder)
    project = make_project(tmp_path)
    assert make_tests.main(["--full", str(project)]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "PASSED test_a", "FAILED test_b: AssertionError: TC-1", "SKIPPED test_c: not now",
        "ERROR test_d: ImportError: no x", "1 passed, 1 failed, 1 skipped, 1 error"]
    assert recorder.calls[0]["tests"] == ["tests/test_app.py"]


def test_full_does_not_use_up_the_runs(tmp_path, recorder):
    project = make_project(tmp_path)
    make_tests.save_runs(project, 2)
    assert make_tests.main(["--full", str(project)]) == 0
    assert make_tests.load_runs(project) == 2


def test_full_says_why_when_there_is_no_result(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(container, "run_container", Recorder(junit=None, timed_out=True))
    assert make_tests.main(["--full", str(make_project(tmp_path))]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == "timed out after 300 s\n"


def test_full_shows_the_first_stderr_line_when_there_is_no_report(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(container, "run_container", Recorder(
        junit=None, returncode=4, detail="ImportError: no module named x"))
    assert make_tests.main(["--full", str(make_project(tmp_path))]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.splitlines() == [
        "no usable test report: cannot open the report (No such file or directory)",
        "ImportError: no module named x"]


def test_the_developer_never_sees_the_stderr_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(container, "run_container", Recorder(junit=None, detail="SECRET-LINE"))
    project = make_project(tmp_path)
    make_tests.save_runs(project, 2)
    assert make_tests.developer_run(project) == 1
    captured = capsys.readouterr()
    assert "SECRET-LINE" not in captured.out + captured.err


def test_run_as_a_script_a_missing_image_is_a_message_not_a_traceback(tmp_path):
    project = make_project(tmp_path)  # no pyproject.toml: the image cannot even be named
    docker = tmp_path / "docker"
    docker.write_text(FAKE_DOCKER)
    docker.chmod(0o700)
    env = dict(os.environ, FACTORY_RUNS_DIR=str(tmp_path / "runs"), PATH=str(tmp_path),
               FAKE_DOCKER_LOG=str(tmp_path / "docker-calls.jsonl"))
    for args in (["--reset", "1"], []):
        proc = subprocess.run([sys.executable, str(SCRIPT), *args, str(project)], env=env,
                              capture_output=True, text=True, cwd=tmp_path, check=False)
    assert proc.returncode == 2 and proc.stdout == ""
    assert proc.stderr.startswith("make_tests: ") and "Traceback" not in proc.stderr
    assert "pyproject.toml" in proc.stderr


FAILING = ('<testsuite><testcase name="test_a"/><testcase name="test_b">'
           '<failure message="AssertionError: TC-1"/></testcase></testsuite>')


def test_the_ports_run_the_tests_in_the_container_without_spending_the_budget(
        tmp_path, monkeypatch):
    from infrastructure.local_ports import LocalPorts
    recorder = Recorder(junit=FAILING, returncode=1)
    monkeypatch.setattr(container, "run_container", recorder)
    project = make_project(tmp_path)
    ok, report = LocalPorts().check_new_tests_fail(str(project), {})
    assert ok and report == {"passed": 1, "failed": 1,
                             "failures": [{"case": "test_b", "message": "AssertionError: TC-1"}]}
    ok, report = LocalPorts().verify_code(str(project), {})
    assert not ok and len(recorder.calls) == 2
    assert make_tests.load_runs(project) == 0 and not (tmp_path / "runs" / "active.json").exists()


def test_the_ports_let_a_sandbox_error_through(tmp_path, monkeypatch):
    from infrastructure.local_ports import LocalPorts

    def down(*args):
        raise SandboxError("the test image is missing")
    monkeypatch.setattr(container, "image_ready", down)
    project = str(make_project(tmp_path))
    for method in (LocalPorts().check_new_tests_fail, LocalPorts().verify_code):
        with pytest.raises(SandboxError, match="image is missing"):
            method(project, {})


def test_the_ports_check_docker_and_then_the_image_of_the_project(tmp_path, monkeypatch):
    from infrastructure.local_ports import LocalPorts
    seen = []
    monkeypatch.setattr(container, "docker_ready", lambda: seen.append("docker"))
    monkeypatch.setattr(container, "image_ready",
                        lambda project, image: seen.append(("image", str(project), image)))
    project = make_project(tmp_path)
    LocalPorts().check_sandbox(str(project))
    assert seen == ["docker", ("image", str(project), container.image_name(project))]


def test_the_ports_do_not_look_for_the_image_when_docker_is_down(tmp_path, monkeypatch):
    from infrastructure.local_ports import LocalPorts

    def down():
        raise SandboxError("the docker daemon is not running")
    monkeypatch.setattr(container, "docker_ready", down)
    monkeypatch.setattr(container, "image_ready", lambda *args: pytest.fail("image looked up"))
    with pytest.raises(SandboxError, match="daemon"):
        LocalPorts().check_sandbox(str(make_project(tmp_path)))
