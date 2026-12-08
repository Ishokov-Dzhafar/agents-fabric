"""The make_tests MCP server runs the Developer's code only in the container (e2-plan, task 12)."""
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from test_make_tests_container import Recorder
from test_make_tests_container import recorder as recorder
from test_make_tests_server import env as env

from application.ports import SandboxError
from infrastructure import container
from orchestrator import make_tests_server


def test_the_container_gets_the_workspace_code_and_the_tests_of_the_project(env, recorder):
    (env.workspace / "pkg").mkdir()
    (env.workspace / "pkg" / "util.py").write_text("x = 1\n")
    report = json.loads(make_tests_server.make_tests())
    [call] = recorder.calls
    assert call["app"] == ["app.py", "pkg/util.py"]
    assert call["tests"] == ["tests/conftest.py", "tests/test_app.py"]
    assert call["timeout"] == 300
    assert report == {"passed": 2, "failed": 0, "failures": [], "runs_left": 4}


def test_the_image_of_the_project_is_checked_first(env, recorder, monkeypatch):
    checked = []
    monkeypatch.setattr(container, "image_ready",
                        lambda project, image: checked.append((project, image)))
    make_tests_server.run_tests()
    assert checked == [(env.project, "factory-test:project")]
    assert recorder.calls[0]["image"] == "factory-test:project"


@pytest.mark.parametrize("broken", ["image_ready", "run_container"])
def test_without_docker_the_tool_fails_and_the_run_is_not_spent(env, recorder, monkeypatch, broken):
    def down(*args):
        raise SandboxError("docker is not installed or not in PATH")
    monkeypatch.setattr(container, broken, down)
    with pytest.raises(ToolError, match="make_tests failed"):
        make_tests_server.make_tests()
    assert not env.runs.exists()


def test_an_unusable_report_is_a_failed_run_that_spends_a_run(env, monkeypatch):
    monkeypatch.setattr(container, "run_container", Recorder(junit="<testsuite"))
    report = json.loads(make_tests_server.make_tests())
    assert report == {"passed": 0, "failed": 0, "failures": [], "runs_left": 4,
                      "error": "no usable test report: the report is not valid JUnit XML"}


def test_a_timeout_is_a_failed_run_that_spends_a_run(env, monkeypatch):
    monkeypatch.setattr(container, "run_container", Recorder(junit=None, timed_out=True))
    report = json.loads(make_tests_server.make_tests())
    assert report["error"] == "timed out after 300 s" and report["runs_left"] == 4


def test_symlinks_and_environments_of_the_workspace_are_not_copied(env, recorder, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("host secret")
    (env.workspace / "link.txt").symlink_to(outside / "secret.txt")
    (env.workspace / "linked").symlink_to(outside)
    for name in ("venv/lib.py", ".venv/lib.py", ".git/HEAD"):
        (env.workspace / name).parent.mkdir(parents=True, exist_ok=True)
        (env.workspace / name).write_text("x")
    (env.workspace / "test_planted.py").write_text("def test_x():\n    pass\n")
    make_tests_server.run_tests()
    assert recorder.calls[0]["app"] == ["app.py"]
