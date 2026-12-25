"""AM-10: run_readonly_check of the workflow server runs the injected container check.

Real SDK sessions; the container is a recorder, so nothing here starts Docker.
"""
import json

import anyio
import pytest
from fake_embedding import FakeEmbedder
from mcp import Client
from test_hw7_mcp_server import envelope
from test_make_tests_container import Recorder
from test_make_tests_server import env as env
from test_retrieval_vectors import TABLE

from domain.agent import ToolResult
from infrastructure import container
from infrastructure.local_ports import make_tests as script
from infrastructure.mcp.server import create_server
from orchestrator.make_tests_server import run_tests_result

TOOL = "run_readonly_check"
OTHER_TOOLS = ["search_code_and_adr", "read_symbol_context"]
SECRET = "FIXTURE_SECRET_7f3a"
FAILED = ('<testsuite><testcase name="test_a"/><testcase name="test_b">'
          '<failure message="assert 1 == 2"/></testcase></testsuite>')


def serve(env, check=run_tests_result):
    """Wired as the entry point will wire it: the server gets the typed callable."""
    return create_server(env.project, FakeEmbedder(TABLE), run_tests_result=check)


def session(server, *calls):
    """The results of run_readonly_check for the argument dicts, in one SDK client session."""
    async def run():
        with anyio.fail_after(30):
            async with Client(server) as client:
                return [await client.call_tool(TOOL, arguments) for arguments in calls]
    return anyio.run(run)


def listed(server):
    async def run():
        with anyio.fail_after(30):
            async with Client(server) as client:
                return (await client.list_tools()).tools
    return anyio.run(run)


def fake_container(monkeypatch, **kwargs):
    fake = Recorder(**kwargs)
    monkeypatch.setattr(container, "run_container", fake)
    return fake


def counter(env):
    return json.loads(env.runs.read_text())["runs_left"]


def tree(root):
    return {str(p.relative_to(root)): p.read_bytes() if p.is_file() else None
            for p in root.rglob("*")}


def assert_failure(body, code, *, retryable, runs_left=None):
    """A closed code with a message for the model, and runs_left only if the check gave one."""
    assert (body["ok"], body["error_code"], body["retryable"]) == (False, code, retryable)
    data = dict(body["data"])
    message = data.pop("message")
    assert isinstance(message, str) and message
    assert data == ({} if runs_left is None else {"runs_left": runs_left})


def test_sdk_check_accepts_no_arguments(env):
    tools = listed(serve(env))
    assert [tool.name for tool in tools] == [*OTHER_TOOLS, TOOL]
    tool = tools[-1]
    assert tool.description
    assert tool.input_schema.get("properties", {}) == {}
    assert not tool.input_schema.get("required")
    assert tool.input_schema["additionalProperties"] is False
    notes = tool.annotations
    assert (notes.read_only_hint, notes.destructive_hint, notes.idempotent_hint) == (
        True, False, False)


def test_without_a_check_callback_the_tool_is_not_offered(env):
    server = create_server(env.project, FakeEmbedder(TABLE))
    assert [tool.name for tool in listed(server)] == OTHER_TOOLS
    [result] = session(server, {})
    assert envelope(result)["error_code"] == "invalid_input"


def test_check_uses_injected_typed_callback(env, monkeypatch):
    fake = fake_container(monkeypatch)
    calls = []
    report = {"passed": 3, "failed": 1, "runs_left": 2, "error": "e" * 300,
              "failures": [{"case": f"test_{n}", "message": "m" * 300} for n in range(5)]}

    def check(*args, **kwargs):
        calls.append((args, kwargs))
        return ToolResult(True, report)

    [result] = session(serve(env, check), {})
    assert envelope(result) == {"ok": True, "data": report, "error_code": None,
                                "retryable": False, "truncated": False}
    assert calls == [((), {})]
    assert fake.calls == [] and not env.runs.exists()


@pytest.mark.parametrize(("code", "retryable", "runs_left"), [
    ("check_timeout", True, 4),
    ("check_report_unavailable", True, 4),
    ("quota_exhausted", False, 0),
    ("sandbox_unavailable", False, None),
    ("internal_error", False, None),
])
def test_typed_failure_keeps_code_and_retryable(env, code, retryable, runs_left):
    data = None if runs_left is None else {"runs_left": runs_left}
    [result] = session(serve(env, lambda: ToolResult(False, data, code, retryable=retryable)), {})
    assert_failure(envelope(result), code, retryable=retryable, runs_left=runs_left)


def test_red_report_is_success_without_retry(env, monkeypatch):
    fake = fake_container(monkeypatch, junit=FAILED, returncode=1)
    [result] = session(serve(env), {})
    assert envelope(result) == {
        "ok": True, "error_code": None, "retryable": False, "truncated": False,
        "data": {"passed": 1, "failed": 1, "runs_left": 4,
                 "failures": [{"case": "test_b", "message": "assert 1 == 2"}]}}
    assert len(fake.calls) == 1 and counter(env) == 4


def test_check_timeout_retries_keep_counter(env, monkeypatch):
    fake = fake_container(monkeypatch, junit=None, timed_out=True)
    monkeypatch.setenv("FACTORY_MAX_RUNS", "3")
    server = serve(env)
    for left in (2, 1):
        [result] = session(server, {})
        assert_failure(envelope(result), "check_timeout", retryable=True, runs_left=left)
        assert counter(env) == left
    third, fourth = map(envelope, session(server, {}, {}))
    assert_failure(third, "check_timeout", retryable=True, runs_left=0)
    assert_failure(fourth, "quota_exhausted", retryable=False, runs_left=0)
    assert len(fake.calls) == 3  # one attempt per call: the server does not retry


def test_quota_exhaustion_prevents_container_call(env, monkeypatch):
    fake = fake_container(monkeypatch)
    checked = []
    monkeypatch.setattr(container, "image_ready", lambda *args: checked.append(args))
    env.runs.write_text('{"runs_left": 0}')
    [result] = session(serve(env), {})
    assert_failure(envelope(result), "quota_exhausted", retryable=False, runs_left=0)
    assert checked == [] and fake.calls == [] and counter(env) == 0


def test_check_cannot_override_project_command_or_timeout(env, monkeypatch):
    fake = fake_container(monkeypatch)
    images = []
    monkeypatch.setattr(container, "image_ready", lambda *args: images.append(args))
    server = serve(env)
    overrides = [{"project": "/etc"}, {"workspace": "/etc"}, {"path": "/etc"},
                 {"image": "evil:latest"}, {"command": ["sh", "-c", SECRET]}, {"timeout": 1},
                 {"env": {"A": SECRET}}, {"runs_file": "/dev/null"}, {"max_runs": 99}]
    for result in session(server, *overrides):
        assert_failure(envelope(result), "invalid_input", retryable=False)
        assert SECRET not in result.content[0].text
    assert fake.calls == [] and images == [] and not env.runs.exists()
    [result] = session(server, {})
    assert envelope(result)["ok"] is True
    [call] = fake.calls
    assert (call["image"], call["cmd"], call["timeout"]) == (
        "factory-test:project", script.PYTEST, 300)
    assert images == [(env.project, "factory-test:project")]
    assert call["app"] == ["app.py"]
    assert call["tests"] == ["tests/conftest.py", "tests/test_app.py"]


@pytest.mark.parametrize("kwargs", [
    {"junit": FAILED.replace('1 == 2"/>', f'1 == 2">{SECRET}</failure>').replace(
        "</testsuite>", f"<system-out>{SECRET}</system-out></testsuite>"), "returncode": 1},
    {"junit": None, "returncode": 1},
    {"junit": f"<testsuite {SECRET}"},
    {"junit": None, "timed_out": True},
])
def test_check_response_hides_stdout_and_test_source(env, monkeypatch, kwargs):
    fake_container(monkeypatch, detail=f"{SECRET} on stderr", **kwargs)
    [result] = session(serve(env), {})
    envelope(result)
    text = result.content[0].text
    # TEST_SOURCE_MARKER is in the hidden test file of the `env` project.
    for forbidden in (SECRET, "TEST_SOURCE_MARKER", "def test_", "Traceback", "<testsuite",
                      str(env.runs.parent)):
        assert forbidden not in text


def test_check_callback_that_raises_is_a_closed_error(env):
    def check():
        raise RuntimeError(f"{SECRET} {env.project}")

    [result] = session(serve(env, check), {})
    assert_failure(envelope(result), "internal_error", retryable=False)
    assert SECRET not in result.content[0].text
    assert str(env.project) not in result.content[0].text


def test_check_response_is_bounded_and_marks_truncation(env):
    huge = "д" * 20_000
    report = {"passed": 0, "failed": 1000, "runs_left": 1, "error": huge,
              "failures": [{"case": huge, "message": huge} for _ in range(1000)]}
    [result] = session(serve(env, lambda: ToolResult(True, report)), {})
    body = envelope(result)  # at most 16 KiB of UTF-8
    assert (body["ok"], body["error_code"], body["truncated"]) == (True, None, True)
    data = body["data"]
    assert (data["passed"], data["failed"], data["runs_left"]) == (0, 1000, 1)
    assert 1 <= len(data["failures"]) <= 5
    for text in (data["error"], data["failures"][0]["case"], data["failures"][0]["message"]):
        assert text.startswith("д") and text.endswith("[truncated]")


def test_check_response_keeps_at_most_five_failures(env):
    report = {"passed": 0, "failed": 6, "runs_left": 1,
              "failures": [{"case": f"test_{n}", "message": "no"} for n in range(6)]}
    [result] = session(serve(env, lambda: ToolResult(True, report)), {})
    body = envelope(result)
    assert body["truncated"] is True
    assert body["data"] == {**report, "failures": report["failures"][:5]}


def test_check_does_not_change_target(env, monkeypatch):
    class Writing(Recorder):
        def __call__(self, image, app, tests, out, cmd, timeout):
            result = super().__call__(image, app, tests, out, cmd, timeout)
            (app / "app.py").write_text("changed")  # the copies never come back
            (app / "new.py").write_text("new")
            (tests / "tests" / "test_app.py").write_text("changed")
            return result

    fake = Writing()
    monkeypatch.setattr(container, "run_container", fake)
    monkeypatch.setenv("FACTORY_WORKSPACE", str(env.project))  # diagnosis of an existing project
    before = tree(env.project)
    [result] = session(serve(env), {})
    assert envelope(result)["ok"] is True
    assert len(fake.calls) == 1 and counter(env) == 4
    assert tree(env.project) == before
