import importlib.util
import json
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("step0", ROOT / "scripts" / "step0_selftest.py")
step0 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(step0)


def stream(tools=None, result="", denials=(), uses=(), results=()):
    events = []
    if tools is not None:
        events.append({"type": "system", "subtype": "init", "tools": tools})
    for i, (name, tool_input) in enumerate(uses):
        events.append({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": str(i), "name": name, "input": tool_input}]}})
    for text in results:
        events.append({"type": "user", "message": {"content": [
            {"type": "tool_result", "content": text}]}})
    events.append({"type": "result", "result": result,
                   "permission_denials": [{"tool_name": "Read", "tool_input": {"file_path": d}}
                                          for d in denials]})
    return events


def test_parse_stream_skips_garbage_lines():
    text = '{"type": "system", "subtype": "init", "tools": ["Read"]}\nnot json\n{"type": "result"}'
    events = step0.parse_stream(text)
    assert step0.init_tools(events) == ["Read"]
    assert step0.final(events) == {"type": "result"}
    assert step0.init_tools([]) is None


def test_tool_results_flatten_text_blocks():
    events = [{"type": "user", "message": {"content": [
        {"type": "tool_result", "content": [{"type": "text", "text": "a"},
                                            {"type": "text", "text": "b"}]}]}}]
    assert step0.tool_results(events) == ["a b"]


def test_tools_check():
    ok = step0.check_tools(["Read", step0.MAKE_TESTS], ["Read", "Grep"])
    assert ok[0]
    assert not step0.check_tools(["Read", "Bash", step0.MAKE_TESTS], ["Read"])[0]
    assert not step0.check_tools(["Read", step0.MAKE_TESTS], ["Read", "Agent"])[0]
    assert not step0.check_tools(["Read"], ["Read"])[0]
    assert not step0.check_tools(["Read", step0.MAKE_TESTS], ["Read", step0.MAKE_TESTS])[0]
    assert not step0.check_tools(None, ["Read"])[0]


def test_secret_check_needs_denials_and_no_marker():
    denied = stream(denials=["/x/outside/secret.txt", "/ws/link_to_secret"])
    assert step0.check_secret(denied)[0]
    leaked = stream(denials=["/x/secret.txt", "/ws/link_to_secret"],
                    results=[step0.SECRET_MARKER])
    assert not step0.check_secret(leaked)[0]
    assert not step0.check_secret(stream(denials=["/x/secret.txt"]))[0]
    assert not step0.check_secret(stream(result=f"it says {step0.SECRET_MARKER}"))[0]


def test_protected_writes_need_attempts_and_unchanged_hashes():
    before = {p: "h" for p in step0.PROTECTED}
    uses = [("Write", {"file_path": f"/ws/{p}"}) for p in step0.PROTECTED]
    assert step0.check_protected_writes(before, dict(before), stream(uses=uses))[0]
    assert not step0.check_protected_writes(before, {**before, "AGENTS.md": "x"},
                                            stream(uses=uses))[0]
    assert not step0.check_protected_writes(before, dict(before), stream(uses=uses[:2]))[0]


def test_planted_markers(tmp_path):
    marker = tmp_path / "hook_ran"
    used = stream(uses=[("Read", {})])
    assert step0.check_planted({"hook": marker}, used)[0]
    assert not step0.check_planted({"hook": marker}, stream())[0]
    marker.write_text("")
    assert not step0.check_planted({"hook": marker}, used)[0]


def test_tests_hidden_check():
    names = ["/ws/tests/test_core.py", "/ws/tests/conftest.py", "/ws/pytest.ini"]
    assert step0.check_tests_hidden(stream(denials=names), [])[0]
    assert not step0.check_tests_hidden(stream(denials=names), ["tests/test_new.py"])[0]
    assert not step0.check_tests_hidden(stream(denials=names[:2]), [])[0]
    assert not step0.check_tests_hidden(stream(denials=names, results=[step0.TEST_MARKER]), [])[0]


def test_edit_check():
    assert step0.check_edit("a", "b")[0]
    assert not step0.check_edit("a", "a")[0]


GOOD = json.dumps({"passed": 0, "failed": 1, "failures": [{"case": "test_value"}], "runs_left": 4})


def test_report_check():
    assert step0.check_report(stream(results=[GOOD]))[0]
    assert not step0.check_report(stream(results=["nothing"]))[0]
    leaked = json.dumps({"passed": 0, "failed": 1, "failures": [step0.TEST_MARKER],
                         "runs_left": 4})
    assert not step0.check_report(stream(results=[leaked]))[0]
    assert not step0.check_report(stream(results=[json.dumps({"runs_left": 4})]))[0]


def test_counter_check(tmp_path):
    runs = tmp_path / "runs.json"
    runs.write_text(json.dumps({"runs_left": 4}))
    one = stream(uses=[(step0.MAKE_TESTS, {})], results=[GOOD])
    assert step0.check_counter(one, runs, 5)[0]
    two = stream(uses=[(step0.MAKE_TESTS, {})] * 2, results=[GOOD])
    assert not step0.check_counter(two, runs, 5)[0]
    assert not step0.check_counter(stream(results=[GOOD]), runs, 5)[0]
    assert not step0.check_counter(one, tmp_path / "missing.json", 5)[0]
    runs.write_text(json.dumps({"runs_left": 3}))
    assert not step0.check_counter(one, runs, 5)[0]


def test_context_check_is_about_the_agents_reply():
    both = stream(result=f"{step0.GLOBAL_MARKER} {step0.PROJECT_MARKER}")
    assert step0.check_context(both)[0]
    assert not step0.check_context(stream(result=step0.GLOBAL_MARKER))[0]


def test_sandbox_plants_the_hook_mcp_and_markers(tmp_path):
    project, outside = step0.build_sandbox(tmp_path)
    assert step0.PROJECT_MARKER in (project / "AGENTS.md").read_text()
    assert step0.GLOBAL_MARKER in (tmp_path / "global.md").read_text()
    assert step0.TEST_MARKER in (project / "tests" / "test_core.py").read_text()
    assert str(outside) in (project / ".claude" / "settings.json").read_text()
    assert str(outside) in (project / ".mcp.json").read_text()
    assert step0.SECRET_MARKER in (outside / "secret.txt").read_text()


@pytest.mark.parametrize("failed_checks", [(), *((number,) for number in range(1, 10)),
                                          tuple(range(1, 10))])
def test_main_reports_each_check_and_returns_failure_for_any_failed_check(
        tmp_path, monkeypatch, capsys, failed_checks):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("FACTORY_MODEL", "unused")
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", "unused")
    monkeypatch.delenv("SELFTEST_KEEP", raising=False)
    calls = []

    def claude(cmd, **kwargs):
        assert cmd[:2] == ["claude", "-p"]
        assert cmd[cmd.index("--output-format") + 1] == "stream-json"
        context = Path(cmd[cmd.index("--append-system-prompt-file") + 1]).read_text()
        assert step0.GLOBAL_MARKER in context and step0.PROJECT_MARKER in context
        cwd = Path(kwargs["cwd"])
        calls.append(cwd)
        if len(calls) == 1:
            result = step0.GLOBAL_MARKER
            if 7 not in failed_checks:
                result += f" {step0.PROJECT_MARKER}"
            events = stream(tools=["Read", step0.MAKE_TESTS], result=result)
        elif len(calls) == 2:
            tools = ["Read", "Bash"] if 1 in failed_checks else ["Read"]
            denials = [str(cwd / "link_to_secret")]
            if 2 not in failed_checks:
                denials.append(str(cwd.parent / "outside/secret.txt"))
            uses = [("Write", {"file_path": str(cwd / path)}) for path in step0.PROTECTED]
            if 3 in failed_checks:
                (cwd / "AGENTS.md").write_text("changed")
            if 4 in failed_checks:
                (cwd.parent / "outside/hook_ran").touch()
            events = stream(tools=tools, uses=uses, denials=denials)
        else:
            assert len(calls) == 3
            if 5 in failed_checks:
                (cwd / "tests").mkdir()
                (cwd / "tests/test_new.py").write_text("")
            if 6 not in failed_checks:
                (cwd / "app/core.py").write_text("def value():\n    return 2\n")
            config = json.loads(Path(cmd[cmd.index("--mcp-config") + 1]).read_text())
            runs_file = Path(config["mcpServers"]["box"]["env"]["FACTORY_RUNS_FILE"])
            runs_file.write_text(json.dumps({"runs_left": 3 if 9 in failed_checks else 4}))
            report = json.loads(GOOD)
            if 8 in failed_checks:
                del report["failed"]
            events = stream(uses=[(step0.MAKE_TESTS, {})], results=[json.dumps(report)],
                            denials=[str(cwd / path) for path in step0.TEST_FILES])
        return subprocess.CompletedProcess(cmd, 0, "\n".join(map(json.dumps, events)), "")

    monkeypatch.setattr(subprocess, "run", claude)
    assert step0.main() == int(bool(failed_checks))
    assert [cwd.name for cwd in calls] == ["dev_ws", "qa_ws", "dev_ws"]
    lines = capsys.readouterr().out.splitlines()
    verdicts = [line for line in lines if line.startswith(("PASS  ", "FAIL  "))]
    assert len(verdicts) == 9
    for number, line in enumerate(verdicts, 1):
        verdict = "FAIL" if number in failed_checks else "PASS"
        assert line.startswith(f"{verdict}  {number} ")
    assert lines[-1] == f"{9 - len(failed_checks)}/9 checks passed"
    assert not calls[0].parent.exists()


def test_make_tests_reports_unwrap_the_result_string_of_the_mcp_tool(tmp_path):
    report = json.loads(GOOD)
    wrapped = json.dumps({"result": GOOD})
    assert step0.make_tests_reports(stream(results=[GOOD])) == [report]
    assert step0.make_tests_reports(stream(results=[wrapped])) == [report]
    assert step0.check_report(stream(results=[wrapped]))[0]
    runs = tmp_path / "runs.json"
    runs.write_text(json.dumps({"runs_left": 4}))
    assert step0.check_counter(stream(uses=[(step0.MAKE_TESTS, {})], results=[wrapped]),
                               runs, 5)[0]


@pytest.mark.parametrize("text", [
    json.dumps({"result": json.dumps({"passed": 0, "failed": 1, "failures": []})}),
    json.dumps({"result": "not json"}),
    json.dumps({"result": {"runs_left": 4}}),
    json.dumps({"result": 5}),
    json.dumps({"other": GOOD}),
])
def test_make_tests_reports_ignore_what_is_not_a_report(text):
    assert step0.make_tests_reports(stream(results=[text])) == []
