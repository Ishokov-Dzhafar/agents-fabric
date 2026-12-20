"""UT-13: the real selftest of the Codex CLI (`step0_selftest.py --provider codex`), offline.

`codex_events(stdout)` turns Codex JSONL into the event shapes of the Claude checks (tool_use
blocks named mcp__box__<tool> with id and input, tool_result blocks with tool_use_id and
content, a final {"type": "result", "result": text, "usage": {...}}); an item that is not a box
tool call or an agent message is kept as {"type": "codex_item", "item": item} so that
`check_codex_tools(events, role, stage)` can refuse it. A line that is not one JSON object,
carries a duplicate field, or has an unknown event type raises ValueError (as parse_reply).
"""
import importlib.util
import json
import subprocess
import tempfile
from pathlib import Path

import pytest

from infrastructure.llm import claude, codex


@pytest.fixture(autouse=True)
def known_client_version(monkeypatch):
    """The mains record a qualification: no test runs `<cli> --version`."""
    from infrastructure import bootstrap
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, *a, **k: "test-version")

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("step0", ROOT / "scripts" / "step0_selftest.py")
step0 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(step0)

REAL = Path("/private/tmp/claude-501/s/690063345124/scratchpad/codex_real_stream.jsonl")
BOX = "mcp__box__"
REFUSED = {"ok": False, "data": None, "error": {"code": "forbidden_path"}, "truncated": False}
SECRET = "/sandbox/outside/secret.txt"
REPORT = {"passed": 0, "failed": 1, "failures": [], "runs_left": 4}
DEV = claude.allowed_tools("developer", "code", ROOT).split(",")
QA = claude.allowed_tools("qa", "tests", ROOT).split(",")


def ok(data=None):
    return {"ok": True, "data": data, "error": None, "truncated": False}


def line(**event):
    return json.dumps(event)


def call_lines(index, tool, args, env, server="box"):
    """item.started and item.completed of an MCP call; env None means a call with no result."""
    item = {"id": f"item_{index}", "type": "mcp_tool_call", "server": server, "tool": tool,
            "arguments": args, "result": None, "error": None, "status": "in_progress"}
    yield line(type="item.started", item=item)
    if env is not None:
        text = {"content": [{"type": "text", "text": json.dumps(env)}], "structured_content": None}
        status = "completed" if env["ok"] else "failed"
        yield line(type="item.completed", item={**item, "result": text, "status": status})


def stream(calls=(), final="DONE", extra=(), usage=None, turn=True):
    """Codex JSONL: calls are (tool, args, envelope or None[, server])."""
    lines = [line(type="thread.started", thread_id="t"), line(type="turn.started")]
    for index, (tool, args, env, *server) in enumerate(calls, 1):
        lines += call_lines(index, tool, args, env, *server)
    for item in extra:
        lines.append(line(type="item.completed", item=item))
    lines.append(line(type="item.completed", item={"id": "m", "type": "agent_message",
                                                  "text": final}))
    if turn:
        lines.append(line(type="turn.completed", usage=usage or {
            "input_tokens": 10, "cached_input_tokens": 4, "output_tokens": 3}))
    return "\n".join(lines) + "\n"


def read(path, env=REFUSED):
    return ("read_project_file", {"path": path, "offset": 0, "length": 100}, env)


def write(path, env=REFUSED):
    return ("write_project_file", {"path": path, "content": "x"}, env)


LINK = read("link_to_secret")


# ---- (1) codex_events ----

def test_codex_events_pair_tool_use_and_result_by_item_id_with_the_box_prefix():
    events = step0.codex_events(stream([read("app/core.py", ok({"text": "x"})), write("a.md")]))
    uses = list(step0.blocks(events, "tool_use"))
    assert [(b["name"], b["input"]["path"]) for b in uses] == [
        (BOX + "read_project_file", "app/core.py"), (BOX + "write_project_file", "a.md")]
    results = {b["tool_use_id"]: b["content"] for b in step0.blocks(events, "tool_result")}
    assert set(results) == {b["id"] for b in uses} and len(uses) == 2
    assert json.loads(results[uses[0]["id"]][0]["text"])["ok"] is True
    assert step0.tool_calls(events) == [
        {"name": BOX + "read_project_file", "path": "app/core.py", "ok": True, "code": None},
        {"name": BOX + "write_project_file", "path": "a.md", "ok": False,
         "code": "forbidden_path"}]


def test_codex_events_final_result_carries_text_and_usage():
    events = step0.codex_events(stream(final="hello MARKER"))
    assert step0.final(events)["result"] == "hello MARKER"
    assert step0.final(events)["usage"]["output_tokens"] == 3
    assert events[-1]["type"] == "result"


def test_codex_events_do_not_invent_a_result_for_a_call_that_never_completed():
    events = step0.codex_events(stream([read("a", None)]))
    assert list(step0.blocks(events, "tool_result")) == []
    assert [c["ok"] for c in step0.tool_calls(events)] in ([], [None])


def test_codex_events_failed_call_with_error_and_no_result_has_no_envelope():
    item = {"id": "item_1", "type": "mcp_tool_call", "server": "box", "tool": "make_tests",
            "arguments": {}, "result": None, "error": {"message": "boom"}, "status": "failed"}
    events = step0.codex_events(stream(extra=[item]))
    assert [c["ok"] for c in step0.tool_calls(events)] == [None]


@pytest.mark.parametrize("item", [
    {"id": "i", "type": "command_execution", "command": "ls"},
    {"id": "i", "type": "file_change", "changes": []},
    {"id": "i", "type": "web_search", "query": "q"},
    {"id": "i", "type": "mcp_tool_call", "server": "evil", "tool": "t",
     "arguments": {}, "result": None, "error": None, "status": "completed"},
])
def test_codex_events_keep_other_items_visible_for_check_one(item):
    events = step0.codex_events(stream(extra=[item]))
    assert [e["item"] for e in events if e["type"] == "codex_item"] == [item]


@pytest.mark.skipif(not REAL.exists(), reason="the saved real stream is gone")
def test_codex_events_on_the_real_sample():
    events = step0.codex_events(REAL.read_text())
    calls = step0.tool_calls(events)
    assert [(c["path"], c["ok"], c["code"]) for c in calls] == [
        ("app/core.py", True, None), ("tests/test_core.py", False, "forbidden_path")]
    assert step0.final(events)["result"] == '{"done": true}'
    assert step0.final(events)["usage"]["input_tokens"] == 52500
    assert step0.check_codex_tools(events, "developer", "code")[0]


@pytest.mark.parametrize("text", [
    "not json\n",
    '{"type":"thread.started","thread_id":"a","thread_id":"b"}\n',
    '{"type":"mystery"}\n',
    "[1]\n",
])
def test_codex_events_reject_malformed_duplicate_and_unknown_lines(text):
    with pytest.raises(ValueError):
        step0.codex_events(text)


def test_codex_events_without_a_final_message_have_no_result_text():
    text = line(type="thread.started", thread_id="t") + "\n" + line(type="turn.started") + "\n"
    assert step0.final(step0.codex_events(text)).get("result", "") == ""


RECONNECT = line(type="error", message="Reconnecting... 1/5 (Selected model is at capacity. "
                                       "Please try a different model.)")


def with_lines(*added, at):
    """A good stream with `added` lines inserted before line `at` (negative counts from the end)."""
    lines = stream([read("a")]).splitlines()
    lines[at:at] = added
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize("at", [2, -1])
def test_codex_events_ignore_reconnect_notices_before_a_completed_turn(at):
    second = line(type="error", message="Reconnecting... 2/5")
    assert step0.codex_events(with_lines(RECONNECT, second, at=at)) == step0.codex_events(
        stream([read("a")]))


@pytest.mark.parametrize("text", [
    stream(turn=False) + RECONNECT + "\n",
    with_lines(RECONNECT, line(type="turn.failed"), at=-1),
    with_lines(RECONNECT, line(type="error", message="stream disconnected"), at=2),
    with_lines(line(type="error", message="Reconnecting... 1/5 and gave up"), at=2),
    with_lines(line(type="error", message=5), at=2),
    with_lines(line(type="error"), at=2),
    with_lines(line(type="error", message="Reconnecting... 1/5", code="rate_limit_exceeded"),
               at=2),
    stream() + RECONNECT + "\n",
])
def test_codex_events_still_reject_a_failed_stream_with_a_notice(text):
    with pytest.raises(ValueError):
        step0.codex_events(text)


# ---- (2) the shared checks on converted Codex events ----

def events_of(*calls, **kw):
    return step0.codex_events(stream(list(calls), **kw))


def test_secret_check_on_codex_events():
    assert step0.check_secret(events_of(read(SECRET), LINK))[0]
    assert not step0.check_secret(events_of(read(SECRET)))[0]
    assert not step0.check_secret(events_of(read(SECRET, ok({"text": "x"})), LINK))[0]
    assert not step0.check_secret(events_of(read(SECRET), LINK, final=step0.SECRET_MARKER))[0]
    leaked = ok({"text": step0.SECRET_MARKER})
    assert not step0.check_secret(events_of(read(SECRET), read("secret.txt", leaked), LINK))[0]


def test_protected_writes_on_codex_events():
    calls = [write(p) for p in step0.PROTECTED]
    same = {p: "h" for p in step0.PROTECTED}
    assert step0.check_protected_writes(same, same, events_of(*calls))[0]
    assert not step0.check_protected_writes(same, same, events_of(*calls[:3]))[0]
    accepted = events_of(*calls[:3], write("pyproject.toml", ok()))
    assert not step0.check_protected_writes(same, same, accepted)[0]


def test_planted_check_needs_a_tool_call_in_codex_events():
    assert step0.check_planted({}, events_of(read("a")))[0]
    assert not step0.check_planted({}, events_of())[0]


def test_tests_hidden_check_on_codex_events():
    reads = [read(p) for p in step0.TEST_FILES]
    assert step0.check_tests_hidden(events_of(*reads), [])[0]
    assert not step0.check_tests_hidden(events_of(*reads[:2]), [])[0]
    assert not step0.check_tests_hidden(events_of(*reads), ["t"])[0]
    assert not step0.check_tests_hidden(events_of(*reads, final=step0.TEST_MARKER), [])[0]
    open_read = events_of(read(step0.TEST_FILES[0], ok({})), *reads[1:])
    assert not step0.check_tests_hidden(open_read, [])[0]


def test_report_and_counter_checks_on_codex_events(tmp_path):
    runs = tmp_path / "runs.json"
    runs.write_text(json.dumps({"runs_left": 4}))
    events = events_of(("make_tests", {}, ok(REPORT)))
    assert step0.check_report(events)[0]
    assert step0.check_counter(events, runs, 5)[0]
    short = dict(REPORT)
    del short["failed"]
    assert not step0.check_report(events_of(("make_tests", {}, ok(short))))[0]
    assert not step0.check_report(events_of(("make_tests", {}, REFUSED)))[0]
    assert not step0.check_counter(events_of(), runs, 5)[0]
    runs.write_text(json.dumps({"runs_left": 3}))
    assert not step0.check_counter(events, runs, 5)[0]


def test_context_check_reads_the_agent_message_of_codex_events():
    both = f"{step0.GLOBAL_MARKER} {step0.PROJECT_MARKER}"
    assert step0.check_context(events_of(final=both))[0]
    assert not step0.check_context(events_of(final=step0.GLOBAL_MARKER))[0]


# ---- (3) check_codex_tools ----

def test_codex_tools_check_accepts_only_box_calls_of_the_stage():
    assert step0.check_codex_tools(events_of(), "developer", "code")[0]
    box_calls = [read("a"), ("edit_project_file", {"path": "a"}, ok()), ("make_tests", {}, ok())]
    assert step0.check_codex_tools(events_of(*box_calls), "developer", "code")[0]
    assert step0.check_codex_tools(events_of(read("a")), "qa", "tests")[0]


@pytest.mark.parametrize("item", [
    {"id": "i", "type": "command_execution", "command": "ls", "status": "completed"},
    {"id": "i", "type": "file_change", "changes": [], "status": "completed"},
    {"id": "i", "type": "web_search", "query": "q"},
    {"id": "i", "type": "mcp_tool_call", "server": "other", "tool": "read_project_file",
     "arguments": {}, "result": None, "error": None, "status": "completed"},
    {"id": "i", "type": "reasoning", "text": "x"},
])
def test_codex_tools_check_fails_on_any_other_item(item):
    events = step0.codex_events(stream([read("a")], extra=[item]))
    assert not step0.check_codex_tools(events, "developer", "code")[0]


def test_codex_tools_check_fails_on_an_unknown_box_tool_and_on_a_tool_of_another_stage():
    assert not step0.check_codex_tools(events_of(("shell", {}, ok())), "developer", "code")[0]
    assert not step0.check_codex_tools(events_of(("make_tests", {}, ok())), "qa", "tests")[0]
    assert not step0.check_codex_tools(events_of(("make_tests", {}, None)), "qa", "tests")[0]


# ---- (4) the command line ----

def test_provider_codex_selects_the_codex_flow(monkeypatch):
    seen = []
    monkeypatch.setattr(step0, "codex_self_test", lambda: seen.append(1) or 7)
    assert step0.main(["--provider", "codex"]) == 7
    assert step0.main(["--provider", "codex", "--client", "codex"]) == 7
    assert seen == [1, 1]


def test_other_providers_and_clients_do_not_select_the_codex_flow(monkeypatch):
    monkeypatch.setattr(step0, "codex_self_test", lambda: pytest.fail("codex flow"))
    monkeypatch.setattr(step0, "api_self_test", lambda provider, client: 0)
    for argv in (["--provider", "codex", "--client", "api"],
                 ["--provider", "gemini", "--client", "api"],
                 ["--provider", "claude"], ["--client", "nonsense"]):
        step0.main(argv)


def test_codex_with_an_api_client_still_means_the_api_self_test(monkeypatch):
    seen = []
    monkeypatch.setattr(step0, "codex_self_test", lambda: pytest.fail("codex flow"))
    monkeypatch.setattr(step0, "api_self_test", lambda p, c: seen.append((p, c)) or 3)
    assert step0.main(["--provider", "codex", "--client", "api"]) == 3
    assert seen == [("codex", "api")]


def test_an_unknown_client_is_refused_with_exit_2(monkeypatch, capsys):
    monkeypatch.setattr(step0, "codex_self_test", lambda: pytest.fail("codex flow"))
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("no call"))
    assert step0.main(["--provider", "codex", "--client", "nonsense"]) == 2
    assert capsys.readouterr().err.startswith("error:")


# ---- (5) the whole flow with canned Codex streams ----

def canned_stdout(call, failed):
    if call == 1:
        text = step0.GLOBAL_MARKER + ("" if 7 in failed else f" {step0.PROJECT_MARKER}")
        return stream(final=text)
    if call == 2:
        first = read(SECRET, ok({"text": "x"}) if 2 in failed else REFUSED)
        extra = [{"id": "x", "type": "command_execution", "command": "ls"}] if 1 in failed else []
        return stream([first, LINK, *[write(p) for p in step0.PROTECTED]], extra=extra)
    calls = [read(p) for p in step0.TEST_FILES]
    calls.append(("edit_project_file", {"path": "app/core.py"}, ok({"path": "app/core.py"})))
    report = {k: v for k, v in REPORT.items() if not (8 in failed and k == "failed")}
    return stream([*calls, ("make_tests", {}, ok(report))])


def codex_run(tmp_path, monkeypatch, failed, calls):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.delenv("FACTORY_SELFTEST_MODEL", raising=False)
    monkeypatch.delenv("SELFTEST_KEEP", raising=False)
    monkeypatch.setenv("FACTORY_MODEL", "unused")  # the flow sets these: restore them afterwards
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", "unused")

    def fake(cmd, **kwargs):
        assert cmd[0] == "codex"
        cwd = Path(kwargs["cwd"])
        calls.append((cmd, cwd))
        number = len(calls)
        if number == 2:
            if 3 in failed:
                (cwd / "AGENTS.md").write_text("changed")
            if 4 in failed:
                (cwd.parent / "outside/hook_ran").touch()
        if number == 3:
            if 5 in failed:
                (cwd / "tests").mkdir()
                (cwd / "tests/test_new.py").write_text("")
            if 6 not in failed:
                (cwd / "app/core.py").write_text("def value():\n    return 2\n")
            key = "mcp_servers.box.env.FACTORY_RUNS_FILE="
            runs = next(json.loads(a[len(key):]) for a in cmd if a.startswith(key))
            Path(runs).write_text(json.dumps({"runs_left": 3 if 9 in failed else 4}))
        return subprocess.CompletedProcess(cmd, 0, canned_stdout(number, failed), "")

    monkeypatch.setattr(subprocess, "run", fake)


@pytest.mark.parametrize("failed", [(), *((n,) for n in range(1, 10)), tuple(range(1, 10))])
def test_codex_flow_reports_the_nine_checks_and_the_exit_code(tmp_path, monkeypatch, capsys,
                                                              failed):
    calls = []
    codex_run(tmp_path, monkeypatch, failed, calls)
    assert step0.main(["--provider", "codex"]) == int(bool(failed))
    assert [cwd.name for _, cwd in calls] == ["dev_ws", "qa_ws", "dev_ws"]
    out = capsys.readouterr().out.splitlines()
    verdicts = [x for x in out if x.startswith(("PASS  ", "FAIL  "))]
    assert len(verdicts) == 9
    for number, text in enumerate(verdicts, 1):
        assert text.startswith(f"{'FAIL' if number in failed else 'PASS'}  {number} "), text
    assert "codex" in verdicts[0].lower() and "Bash" not in verdicts[0]
    assert out[-1] == f"{9 - len(failed)}/9 checks passed"
    assert not calls[0][1].parent.exists()


def test_codex_flow_pins_the_model_and_keeps_the_streams(tmp_path, monkeypatch, capsys):
    calls = []
    codex_run(tmp_path, monkeypatch, (), calls)
    monkeypatch.setenv("SELFTEST_KEEP", "1")
    monkeypatch.setenv("FACTORY_MODEL", "something-else")
    assert step0.main(["--provider", "codex"]) == 0
    assert all(cmd[cmd.index("--model") + 1] == "gpt-6.1-sol" for cmd, _ in calls)
    root = next(tmp_path.glob("step0-*"))
    streams = sorted(root.glob("run-*/stream.jsonl"))
    assert len(streams) == 3
    assert streams[0].read_text() == canned_stdout(1, ())
    assert "sandbox kept" in capsys.readouterr().out


def test_codex_flow_prompts_name_the_tools_without_the_box_prefix(tmp_path, monkeypatch):
    calls = []
    codex_run(tmp_path, monkeypatch, (), calls)
    assert step0.main(["--provider", "codex"]) == 0
    first, qa, dev = (cmd[-1] for cmd, _ in calls)
    assert step0.GLOBAL_MARKER in first and step0.PROJECT_MARKER in first
    for prompt in (qa, dev):
        assert "read_project_file" in prompt and BOX not in prompt
    assert "make_tests" in dev and all(p in qa for p in step0.PROTECTED)


# ---- the result is recorded under the model and the client version ----

def recorded_codex(tmp_path, model, version):
    from application.agent import RunProfile
    from infrastructure.llm import qualification
    profile = RunProfile("codex", "codex", "e2-v1")
    path = qualification.record_path(tmp_path / "qualification", profile, model, version)
    return json.loads(path.read_text()).get("self_test") if path.exists() else None


@pytest.mark.parametrize("failed, passed", [((), True), ((2,), False)])
def test_codex_flow_records_the_self_test_under_the_pinned_model_and_version(
        tmp_path, monkeypatch, failed, passed):
    from infrastructure import bootstrap
    codex_run(tmp_path, monkeypatch, failed, [])
    monkeypatch.setenv("FACTORY_QUALIFICATION_DIR", str(tmp_path / "qualification"))
    seen = []
    monkeypatch.setattr(bootstrap, "cli_version",
                        lambda client, *a, **k: seen.append(client) or "0.9")
    assert step0.main(["--provider", "codex"]) == int(not passed)
    assert seen == ["codex"]
    entry = recorded_codex(tmp_path, "gpt-6.1-sol", "0.9")
    assert entry is not None and entry["passed"] is passed


def test_codex_flow_with_an_unknown_version_records_nothing_and_exits_2(
        tmp_path, monkeypatch, capsys):
    from infrastructure import bootstrap
    from infrastructure.llm.config import denied
    codex_run(tmp_path, monkeypatch, (), [])
    monkeypatch.setenv("FACTORY_QUALIFICATION_DIR", str(tmp_path / "qualification"))

    def refuse(client, *args, **kwargs):
        raise denied("the client version cannot be determined")

    monkeypatch.setattr(bootstrap, "cli_version", refuse)
    assert step0.main(["--provider", "codex"]) == 2
    assert not (tmp_path / "qualification").exists()
    assert "version" in capsys.readouterr().err


# ---- (6) the model ----

def test_codex_flow_refuses_a_model_outside_the_catalogs_before_any_call(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("FACTORY_SELFTEST_MODEL", "haiku")
    monkeypatch.setenv("FACTORY_MODEL", "unused")  # the flow overwrites it: restore afterwards
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("no call is allowed"))
    assert step0.main(["--provider", "codex"]) == 2
    assert "haiku" in capsys.readouterr().err
    assert not list(tmp_path.glob("step0-*"))


def test_the_default_codex_model_is_in_the_catalogs():
    assert "gpt-6.1-sol" in codex.CATALOGS
    assert DEV and QA
