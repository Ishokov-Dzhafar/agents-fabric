"""AM-09: the typed outcome of the container check and its single quota (docs/plans/e12/am-09.md).

`orchestrator.make_tests_server.run_tests_result()` classifies the same execution that
`run_tests()` serialises. The container is faked; nothing here starts Docker.
"""
import json
import threading
from dataclasses import asdict

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from test_make_tests_container import Recorder
from test_make_tests_container import recorder as recorder
from test_make_tests_server import env as env

from application.ports import SandboxError
from domain.agent import ToolResult
from infrastructure import container
from orchestrator import make_tests_server

SECRET = "FIXTURE_SECRET_7f3a"
CORRUPT = f"<testsuite {SECRET}"
FAILED = ('<testsuite><testcase name="test_a"/><testcase name="test_b">'
          '<failure message="assert 1 == 2"/></testcase></testsuite>')
COLLECTION_ERROR = ('<testsuite><testcase name="tests.test_app">'
                    '<error message="ImportError: no app"/></testcase></testsuite>')
NO_TESTS = "<testsuite></testsuite>"


def fake_container(monkeypatch, **kwargs):
    fake = Recorder(**kwargs)
    monkeypatch.setattr(container, "run_container", fake)
    return fake


def counter(env):
    return json.loads(env.runs.read_text())["runs_left"]


def assert_safe(result, env):
    """The whole result is JSON and holds no secret, report text or absolute path."""
    text = json.dumps(asdict(result))
    for forbidden in (SECRET, "<testsuite", "Traceback", str(env.runs.parent)):
        assert forbidden not in text


def assert_failure(result, env, code, *, retryable, runs_left=None):
    assert isinstance(result, ToolResult)
    assert (result.ok, result.error_code, result.retryable) == (False, code, retryable)
    assert result.data is None or isinstance(result.data, dict)
    if result.data and "runs_left" in result.data:
        assert result.data["runs_left"] == runs_left
    assert_safe(result, env)


def test_typed_check_keeps_legacy_report(env, monkeypatch):
    fake_container(monkeypatch, junit=FAILED, returncode=1)
    legacy = make_tests_server.run_tests()
    expected = {"passed": 1, "failed": 1,
                "failures": [{"case": "test_b", "message": "assert 1 == 2"}], "runs_left": 4}
    assert legacy == json.dumps(expected)
    env.runs.unlink()
    assert make_tests_server.run_tests_result() == ToolResult(True, expected)


@pytest.mark.parametrize(("junit", "returncode", "error"), [
    (FAILED, 1, None),
    (COLLECTION_ERROR, 2, "tests.test_app: ImportError: no app"),
    (NO_TESTS, 5, "no tests collected"),
    (NO_TESTS, 3, "pytest exited with code 3"),
])
def test_red_report_is_success_not_retryable(env, monkeypatch, junit, returncode, error):
    fake = fake_container(monkeypatch, junit=junit, returncode=returncode)
    result = make_tests_server.run_tests_result()
    assert (result.ok, result.error_code, result.retryable, result.truncated) == (
        True, None, False, False)
    assert result.data.get("error") == error
    assert result.data["runs_left"] == counter(env) == 4
    assert len(fake.calls) == 1


@pytest.mark.parametrize(("kwargs", "code"), [
    ({"junit": None, "timed_out": True}, "check_timeout"),
    ({"junit": None, "detail": SECRET}, "check_report_unavailable"),
    ({"junit": CORRUPT}, "check_report_unavailable"),
])
def test_timeout_and_unusable_report_have_typed_retry_codes(env, monkeypatch, kwargs, code):
    fake = fake_container(monkeypatch, **kwargs)
    result = make_tests_server.run_tests_result()
    assert_failure(result, env, code, retryable=True, runs_left=4)
    assert counter(env) == 4
    assert len(fake.calls) == 1


@pytest.mark.parametrize(("outcome", "code"), [
    (([], None, "some words"), "check_timeout"),
    (([], 1, "timed out after 300 s"), "check_report_unavailable"),
])
def test_the_code_comes_from_the_tuple_not_from_the_problem_text(env, monkeypatch, outcome, code):
    monkeypatch.setattr(make_tests_server.script, "run_checked", lambda *args: outcome)
    assert make_tests_server.run_tests_result().error_code == code


@pytest.mark.parametrize("call", ["run_tests", "run_tests_result"])
def test_one_execution_spends_quota_once(env, recorder, monkeypatch, call):
    checked = []
    run_checked = make_tests_server.script.run_checked

    def counting(*args):
        checked.append(args)
        return run_checked(*args)

    monkeypatch.setattr(make_tests_server.script, "run_checked", counting)
    getattr(make_tests_server, call)()
    assert checked == [(env.project, env.workspace, env.project)]
    assert len(recorder.calls) == 1
    assert counter(env) == 4


@pytest.mark.parametrize("broken", ["image_ready", "run_container"])
@pytest.mark.parametrize("before", [None, 3])
def test_sandbox_error_spends_no_run(env, recorder, monkeypatch, broken, before):
    def down(*args):
        raise SandboxError(f"docker is not installed: {SECRET} {env.project}")

    monkeypatch.setattr(container, broken, down)
    if before:
        env.runs.write_text(json.dumps({"runs_left": before}))
    result = make_tests_server.run_tests_result()
    assert_failure(result, env, "sandbox_unavailable", retryable=False, runs_left=before or 5)
    assert (counter(env) == before) if before else not env.runs.exists()
    with pytest.raises(SandboxError):  # the legacy function still raises it
        make_tests_server.run_tests()


@pytest.mark.parametrize("how", ["counter", "max_runs"])
def test_exhausted_quota_never_executes(env, recorder, monkeypatch, how):
    checked = []
    monkeypatch.setattr(container, "image_ready", lambda *args: checked.append(args))
    if how == "counter":
        env.runs.write_text('{"runs_left": 0}')
    else:
        monkeypatch.setenv("FACTORY_MAX_RUNS", "0")
    result = make_tests_server.run_tests_result()
    assert_failure(result, env, "quota_exhausted", retryable=False, runs_left=0)
    assert checked == [] and recorder.calls == []
    assert make_tests_server.run_tests() == json.dumps({"error": "no runs left", "runs_left": 0})


def test_retries_share_same_counter(env, monkeypatch):
    fake = fake_container(monkeypatch, junit=None, timed_out=True)
    assert make_tests_server.run_tests_result().error_code == "check_timeout"
    assert counter(env) == 4
    assert json.loads(make_tests_server.run_tests())["runs_left"] == 3
    assert make_tests_server.run_tests_result().error_code == "check_timeout"
    assert json.loads(make_tests_server.make_tests())["runs_left"] == 1
    assert make_tests_server.run_tests_result().error_code == "check_timeout"
    assert counter(env) == 0
    assert make_tests_server.run_tests_result().error_code == "quota_exhausted"
    assert len(fake.calls) == 5  # no hidden retry, no reset


def test_concurrent_calls_are_serialised(env, monkeypatch):
    monkeypatch.setenv("FACTORY_MAX_RUNS", "1")
    executed, second = [], threading.Event()

    def slow(*args):
        executed.append(args)
        if len(executed) > 1:
            second.set()
        second.wait(0.5)  # time for an unserialised second call to get in
        return [{"name": "test_a", "outcome": "passed", "message": ""}], 0, None

    monkeypatch.setattr(make_tests_server.script, "run_checked", slow)
    results = []
    threads = [threading.Thread(
        target=lambda: results.append(make_tests_server.run_tests_result())) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert len(executed) == 1
    assert sorted(str(result.error_code) for result in results) == ["None", "quota_exhausted"]
    assert counter(env) == 0


def test_an_unexpected_error_is_a_safe_internal_error(env, monkeypatch):
    executed = []

    def crash(*args):
        executed.append(args)
        raise RuntimeError(f"{SECRET} {env.project}")

    monkeypatch.setattr(make_tests_server.script, "run_checked", crash)
    env.runs.write_text('{"runs_left": 3}')
    result = make_tests_server.run_tests_result()
    assert_failure(result, env, "internal_error", retryable=False, runs_left=3)
    assert len(executed) == 1 and counter(env) == 3
    with pytest.raises(ToolError, match="make_tests failed"):
        make_tests_server.make_tests()


def test_a_corrupt_counter_is_an_internal_error_and_nothing_runs(env, recorder):
    env.runs.write_text(SECRET)
    result = make_tests_server.run_tests_result()
    assert_failure(result, env, "internal_error", retryable=False)
    assert recorder.calls == []
    assert env.runs.read_text() == SECRET


def test_a_failed_counter_write_is_an_internal_error_without_a_rerun(env, recorder, monkeypatch):
    runs = env.runs.parent / "missing" / "runs.json"  # reads as absent, cannot be written
    monkeypatch.setenv("FACTORY_RUNS_FILE", str(runs))
    result = make_tests_server.run_tests_result()
    assert_failure(result, env, "internal_error", retryable=False, runs_left=5)
    assert len(recorder.calls) == 1
    assert not runs.exists()


def test_a_missing_env_is_an_internal_error(env, recorder, monkeypatch):
    monkeypatch.delenv("FACTORY_RUNS_FILE")
    result = make_tests_server.run_tests_result()
    assert_failure(result, env, "internal_error", retryable=False)
    assert recorder.calls == []
