"""CF-27, EC-01, EC-06, EC-14, EC-16: threads saved before codefab and the old interfaces.

A legacy fixture is a run made by the command line on fake ports without FACTORY_MODEL, then cut
down to what the code on `main` saved: no `updated_at`, a profile without
role settings (none at all for a thread saved before E5) and no control.sqlite or lock files.
The expected JSON, messages and exit codes are those of `main`.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest
from test_codefab_history import command, details, project_dir, session
from test_codefab_resume import SELECT, console
from test_codefab_start import ROLES
from test_codefab_thread_card import RESUME_GATE, actions, card, field
from test_orchestrator_graph import RED, FakePorts, asks, reply

from application.agent import AgentError, ErrorCategory
from application.ports import SandboxError
from application.run_history import list_threads
from infrastructure import bootstrap
from infrastructure.llm.errors import PHRASES
from orchestrator.__main__ import USAGE, main

REPO = Path(__file__).resolve().parents[1]
ADDED_KEYS = ("updated_at",)  # state that `main` never saved
CLAUDE = {"provider": "claude", "client": "claude", "restrictions": "e2-v1",
          "endpoint": None, "roles": {}}
CODEX = {**CLAUDE, "provider": "codex", "client": "codex"}
NOW = datetime(2026, 3, 4, 12, 34, tzinfo=UTC)


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    for name in ("FACTORY_MODEL", "FACTORY_CALLER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(bootstrap, "now", lambda: NOW)


def make_legacy(tmp_path, *, before_e5=False):
    """Cut every saved run down to the shape `main` writes."""
    with bootstrap.checkpoints() as saver:
        saver.setup()
        with closing(saver.conn.cursor()) as cursor:
            rows = cursor.execute(
                "SELECT thread_id, checkpoint_id, type, checkpoint FROM checkpoints").fetchall()
            for thread, checkpoint_id, kind, blob in rows:
                checkpoint = saver.serde.loads_typed((kind, blob))
                values = checkpoint["channel_values"]
                for key in (*ADDED_KEYS, *(["profile"] if before_e5 else [])):
                    values.pop(key, None)
                    checkpoint["channel_versions"].pop(key, None)
                    for seen in checkpoint["versions_seen"].values():
                        seen.pop(key, None)
                kind, blob = saver.serde.dumps_typed(checkpoint)
                cursor.execute("UPDATE checkpoints SET type = ?, checkpoint = ? WHERE "
                               "thread_id = ? AND checkpoint_id = ?",
                               (kind, blob, thread, checkpoint_id))
            dropped = (*ADDED_KEYS, *(["profile"] if before_e5 else []))
            cursor.executemany("DELETE FROM writes WHERE channel = ?", [(k,) for k in dropped])
        saver.conn.commit()
    runs = tmp_path / "runs"
    (runs / "control.sqlite").unlink(missing_ok=True)
    shutil.rmtree(runs / "locks", ignore_errors=True)


def legacy(capsys, tmp_path, name="one", *, ports=None, before_e5=False, replies=0,
           provider="claude"):
    """A legacy run waiting at a gate: gate spec, or `replies` accepted gates later."""
    project = tmp_path / name / "app"
    project.mkdir(parents=True)
    (project / "pyproject.toml").write_text(
        '[tool.factory.llm]\nproviders = ["claude", "codex"]\n')
    ports = ports or FakePorts()
    out = command(capsys, "start", "--provider", provider, str(project), "short",
                  "sort invoices", ports=ports)
    for _ in range(replies):
        out = command(capsys, "resume", out["thread"], "accept", ports=ports)
    make_legacy(tmp_path, before_e5=before_e5)
    return out["thread"]


def snapshot(thread):
    return bootstrap.saved_snapshot(thread)


def values(thread):
    return snapshot(thread).values


def stored():
    """Every checkpoint as saved."""
    with bootstrap.checkpoints() as saver:
        return [(saved.config, saved.checkpoint, saved.pending_writes)
                for saved in saver.list(None)]


def models(thread):
    """{role: (model, effort)} of the saved profile; empty while nothing is pinned."""
    roles = values(thread).get("profile", {}).get("roles", {})
    return {role: (item["model"], item["effort"]) for role, item in roles.items()}


def used(thread, stage):
    """The models attributed to the calls of a stage."""
    return [entry["model"] for entry in values(thread)["usage_detail"][stage]]


def status(capsys, thread):
    return command(capsys, "status", thread, ports=FakePorts())


def failed_resume(capsys, thread, ports, *words):
    """`resume` fails inside a step: the exception of the CLI, nothing printed to stdout."""
    with pytest.raises(RuntimeError):
        main(["resume", thread, *words], ports=ports)
    assert capsys.readouterr().out == ""


def drive(capsys, thread, gate, ports):
    """Accept gates by the command line until the thread waits at `gate`."""
    for _ in range(20):
        out = command(capsys, "status", thread, ports=ports)
        if out["interrupt"]["gate"] == gate:
            return out
        command(capsys, "resume", thread, "accept", ports=ports)
    raise AssertionError(f"never reached gate {gate}")


# --- opening a legacy thread ---------------------------------------------------------------


@pytest.mark.parametrize("before_e5", [False, True], ids=["bare-profile", "before-e5"])
def test_status_in_the_console_shows_unknown_values_and_saves_nothing(
        tmp_path, capsys, monkeypatch, before_e5):
    thread = legacy(capsys, tmp_path, before_e5=before_e5)
    before = stored()
    monkeypatch.setenv("FACTORY_MODEL", "claude-later")  # the viewer's setting, not the run's

    shown = card(capsys, thread)
    again = card(capsys, thread)

    for output in (shown, again):
        for label in ("Model", "Effort", "Updated"):
            assert field(output, label) == "unknown", output
        assert field(output, "Request") == "sort invoices"
        assert field(output, "Stage") == "spec"
        assert actions(output) == RESUME_GATE, output
        assert "claude-later" not in output
    [listed] = session(capsys, "/threads")
    rest = details(listed, thread, values(thread)["project"], "short", "sort invoices")
    assert "unknown" in rest and str(NOW.year) not in rest, rest
    assert stored() == before


def test_legacy_threads_come_after_timed_ones_in_thread_id_order(tmp_path, capsys, monkeypatch):
    old = sorted([legacy(capsys, tmp_path, "one"), legacy(capsys, tmp_path, "two", before_e5=True),
                  legacy(capsys, tmp_path, "three")])
    new = command(capsys, "start", str(project_dir(tmp_path / "new")), "short", "sort",
                  ports=FakePorts())["thread"]
    before = stored()

    for _ in range(2):
        found = list_threads(bootstrap.saved_states())
        assert [run.thread for run in found] == [new, *old]
        assert [run.updated_at for run in found][1:] == [None, None, None]

    assert stored() == before


@pytest.mark.parametrize("before_e5", [False, True], ids=["bare-profile", "before-e5"])
def test_status_of_the_command_line_prints_the_json_of_main(
        tmp_path, capsys, monkeypatch, before_e5):
    thread = legacy(capsys, tmp_path, before_e5=before_e5, replies=1)
    before = stored()
    monkeypatch.setenv("FACTORY_MODEL", "claude-later")

    assert main(["status", thread], ports=FakePorts()) == 0

    out, err = capsys.readouterr()
    assert err == ""
    assert json.loads(out) == {
        "thread": thread, "status": "running", "reason": None,
        "interrupt": {"gate": "tasks", "task": None, "takes": ["accept", "rework"],
                      "summary": reply("po", "tasks"), "paths": None, "branch": None}}
    assert out == json.dumps(json.loads(out), indent=2) + "\n"
    assert stored() == before


# --- only future parameters are pinned -------------------------------------------------------


@pytest.mark.parametrize("before_e5", [False, True], ids=["bare-profile", "before-e5"])
@pytest.mark.parametrize("entry", ["console", "command line"])
def test_resume_pins_the_model_of_the_next_call_only(
        tmp_path, capsys, monkeypatch, entry, before_e5):
    thread = legacy(capsys, tmp_path, before_e5=before_e5)
    monkeypatch.setenv("FACTORY_MODEL", "claude-later")
    ports = FakePorts()

    if entry == "console":
        console(capsys, monkeypatch, ports, *SELECT, "/resume accept")
    else:
        command(capsys, "resume", thread, "accept", ports=ports)

    assert ports.calls.count("po/tasks") == 1
    assert models(thread) == dict.fromkeys(ROLES, ("claude-later", None))
    assert used(thread, "spec") == [None], "the earlier call must stay unknown"
    assert used(thread, "tasks") == ["claude-later"]
    assert values(thread)["updated_at"] == NOW.isoformat(timespec="microseconds")


def test_a_run_resumed_without_a_model_stays_unknown_until_one_is_set(
        tmp_path, capsys, monkeypatch):
    thread = legacy(capsys, tmp_path)
    command(capsys, "resume", thread, "accept", ports=FakePorts())

    assert models(thread) == {} and used(thread, "tasks") == [None]
    shown = card(capsys, thread)
    assert field(shown, "Model") == "unknown" and field(shown, "Effort") == "unknown"
    assert field(shown, "Updated") != "unknown"

    monkeypatch.setenv("FACTORY_MODEL", "claude-later")
    command(capsys, "resume", thread, "accept", ports=FakePorts())

    assert models(thread) == dict.fromkeys(ROLES, ("claude-later", None))
    assert used(thread, "spec") == [None] and used(thread, "tasks") == [None]
    assert used(thread, "tests") == ["claude-later"]


def test_a_legacy_codex_thread_pins_the_applied_effort(tmp_path, capsys, monkeypatch):
    # the stand-in ports of `start` need no codex catalog
    thread = legacy(capsys, tmp_path, provider="codex")
    assert values(thread)["profile"] == CODEX
    monkeypatch.setenv("FACTORY_MODEL", "codex-later")

    command(capsys, "resume", thread, "accept", ports=FakePorts())

    assert models(thread) == dict.fromkeys(ROLES, ("codex-later", "medium"))
    assert used(thread, "spec") == [None] and used(thread, "tasks") == ["codex-later"]


@pytest.mark.parametrize("before_e5", [False, True], ids=["bare-profile", "before-e5"])
def test_a_model_is_chosen_before_an_effort_and_keeps_the_gate(
        tmp_path, capsys, monkeypatch, before_e5):
    thread = legacy(capsys, tmp_path, before_e5=before_e5)
    before, ports = stored(), FakePorts()

    *_, refused = console(capsys, monkeypatch, ports, *SELECT, "/effort high")
    assert "the thread's model is unknown, choose it with /model first" in refused, refused
    assert stored() == before and models(thread) == {}, refused

    *_, shown = console(capsys, monkeypatch, ports, *SELECT, "/model claude-next")

    assert models(thread) == dict.fromkeys(ROLES, ("claude-next", None)), shown
    assert snapshot(thread).interrupts[0].value["gate"] == "spec"
    assert field(card(capsys, thread), "Effort").count("unknown") == len(ROLES)
    assert ports.calls == []

    command(capsys, "resume", thread, "accept", ports=ports)
    assert used(thread, "spec") == [None] and used(thread, "tasks") == ["claude-next"]


@pytest.mark.parametrize("model", [None, "claude-later"], ids=["no-model", "model-set"])
def test_retry_of_a_failed_legacy_step_runs_it_once(tmp_path, capsys, monkeypatch, model):
    thread = legacy(capsys, tmp_path)
    failed_resume(capsys, thread, FakePorts(agents={("po", "tasks"): [RuntimeError("boom")]}),
                  "accept")
    make_legacy(tmp_path)
    if model:
        monkeypatch.setenv("FACTORY_MODEL", model)
    ports = FakePorts()

    out = command(capsys, "retry", thread, ports=ports)

    assert out["interrupt"]["gate"] == "tasks"
    assert ports.calls.count("po/tasks") == 1 and "po/spec" not in ports.calls
    assert used(thread, "spec") == [None] and used(thread, "tasks") == [model]
    assert models(thread) == (dict.fromkeys(ROLES, (model, None)) if model else {})


@pytest.mark.parametrize("model", [None, "claude-later"], ids=["no-model", "model-set"])
@pytest.mark.parametrize("reply_words", [["accept"], ["rework", "rename it"]],
                         ids=["accept", "rework"])
def test_retry_of_a_failed_legacy_gate_applies_the_saved_reply(
        tmp_path, capsys, monkeypatch, model, reply_words):
    thread = legacy(capsys, tmp_path)
    ports = FakePorts()
    drive(capsys, thread, "merge", ports)
    make_legacy(tmp_path)
    check = ports.pr_status

    def broken(project, branch):
        raise RuntimeError("gh is down")

    ports.pr_status = broken
    failed_resume(capsys, thread, ports, *reply_words)
    make_legacy(tmp_path)
    ports.pr_status = check
    if reply_words[0] == "rework":
        ports.queues["pr"] = ["open"]  # a merged PR takes no rework
    if model:
        monkeypatch.setenv("FACTORY_MODEL", model)
    earlier = {stage: used(thread, stage) for stage in values(thread)["usage_detail"]}
    tokens = sum(values(thread)["usage"].values())
    assert models(thread) == {}

    out = command(capsys, "retry", thread, ports=ports)

    assert out["interrupt"]["gate"] == {"accept": "acceptance", "rework": "code"}[reply_words[0]]
    assert models(thread) == (dict.fromkeys(ROLES, (model, None)) if model else {})
    assert sum(values(thread)["usage"].values()) > tokens, "the retry made no call"
    stages = values(thread)["usage_detail"]
    for stage, before_retry in earlier.items():
        assert used(thread, stage)[:len(before_retry)] == before_retry
    # entries are summed per model, so an unknown one adds no entry: only a set one shows
    assert {name for stage in stages for name in used(thread, stage)} == {None, model}
    if reply_words[0] == "rework":
        assert ports.contexts["developer/code"][-1]["comment"] == "rename it"


# --- legacy stops: escalation and provider pause ---------------------------------------------


def test_an_escalated_legacy_thread_is_shown_and_retried(tmp_path, capsys, monkeypatch):
    ports = FakePorts(check=[(False, {"error": "collection failed"})] * 3)
    thread = legacy(capsys, tmp_path, ports=ports, replies=2)
    assert status(capsys, thread)["status"] == "escalated"

    shown = card(capsys, thread)
    assert field(shown, "Stage") == "qa_tests" and actions(shown) == {("/retry", "")}, shown
    assert field(shown, "Updated") == "unknown"

    retried = FakePorts()
    console(capsys, monkeypatch, retried, *SELECT, "/retry")

    assert status(capsys, thread)["interrupt"]["gate"] == "tests"
    assert retried.calls.count("qa/tests") == 1 and "po/spec" not in retried.calls


def test_a_legacy_provider_pause_keeps_its_json_and_takes_no_reply(tmp_path, capsys, monkeypatch):
    limit = AgentError("limit", category=ErrorCategory.LIMIT)
    ports = FakePorts(agents={("po", "tasks"): [limit]})
    thread = legacy(capsys, tmp_path, ports=ports, replies=1)

    assert status(capsys, thread) == {
        "thread": thread, "status": "waiting_provider", "reason": "provider limit",
        "interrupt": None, "alternatives": ["codex"], "qualified": False,
        "message": PHRASES[ErrorCategory.LIMIT]}

    before = stored()
    assert main(["resume", thread, "accept"], ports=FakePorts()) == 2
    assert capsys.readouterr().err == (
        f"thread {thread}: waiting for a provider choice, not for a reply. See status, then run: "
        f"python -m orchestrator resume [--provider <name>] {thread}\n")
    assert stored() == before

    again = FakePorts()
    console(capsys, monkeypatch, again, *SELECT, "/retry")
    assert status(capsys, thread)["interrupt"]["gate"] == "tasks"
    assert again.calls.count("po/tasks") == 1


# --- EC-16: the earlier checks through the slash commands ------------------------------------


def unchanged(capsys, monkeypatch, thread, ports, line, refusal):
    """The line is refused with `refusal`: no checkpoint, no call, no time."""
    before, calls = stored(), list(ports.calls)
    *_, shown = console(capsys, monkeypatch, ports, *SELECT, line)
    assert refusal in shown, shown
    assert stored() == before and ports.calls == calls, shown
    assert field(card(capsys, thread), "Updated") == "unknown"


NO_SUCH_REPLY = "Reply with /resume accept"
NOT_THIS_GATE = "gate spec takes only accept | rework"


@pytest.mark.parametrize(("line", "refusal"), [
    ("/resume rewrok", NO_SUCH_REPLY), ("/resume reject", NOT_THIS_GATE),
    ("/resume Accept", NO_SUCH_REPLY), ("/resume answer x", NOT_THIS_GATE),
    ("/resume accept m_1", "only gate equivalent takes mutant ids"),
    ("/retry", "nothing failed, it waits for you")])
def test_a_legacy_gate_refuses_what_it_does_not_take(
        tmp_path, capsys, monkeypatch, line, refusal):
    thread = legacy(capsys, tmp_path)

    unchanged(capsys, monkeypatch, thread, FakePorts(), line, refusal)

    assert status(capsys, thread)["interrupt"]["gate"] == "spec"


@pytest.mark.parametrize("line", ["/resume accept", "/resume rework x"])
def test_legacy_questions_take_only_an_answer(tmp_path, capsys, monkeypatch, line):
    ports = FakePorts(agents={("po", "spec"): [asks("DB?")]})
    thread = legacy(capsys, tmp_path, ports=ports)

    unchanged(capsys, monkeypatch, thread, FakePorts(), line, "gate questions takes only answer")
    console(capsys, monkeypatch, FakePorts(), *SELECT, '/resume answer "SQLite"')

    assert status(capsys, thread)["interrupt"]["gate"] == "spec"


def test_a_legacy_reply_of_the_wrong_shape_stops_the_step(tmp_path, capsys, monkeypatch):
    thread = legacy(capsys, tmp_path)
    bad = FakePorts(agents={("po", "tasks"): [{"summary": "no tasks"}]})

    console(capsys, monkeypatch, bad, *SELECT, "/resume accept")
    make_legacy(tmp_path)

    saved = snapshot(thread)
    assert saved.next == ("po_tasks",) and "tasks" not in saved.values
    assert actions(card(capsys, thread)) == {("/retry", "")}
    console(capsys, monkeypatch, FakePorts(), *SELECT, "/retry")
    assert status(capsys, thread)["interrupt"]["gate"] == "tasks"


def test_qa_that_never_goes_red_escalates_a_legacy_run_after_three_attempts(
        tmp_path, capsys, monkeypatch):
    thread = legacy(capsys, tmp_path, replies=1)
    ports = FakePorts(check=[(False, {"error": "collection failed"})] * 5)

    console(capsys, monkeypatch, ports, *SELECT, "/resume accept")

    assert status(capsys, thread)["status"] == "escalated"
    assert ports.calls.count("qa/tests") == 3


def test_a_legacy_run_without_the_sandbox_is_refused_before_a_call(tmp_path, capsys, monkeypatch):
    thread = legacy(capsys, tmp_path, replies=1)
    ports = FakePorts()

    def missing(project):
        raise SandboxError("test image factory-test:app is missing")

    ports.check_sandbox = missing

    unchanged(capsys, monkeypatch, thread, ports, "/resume accept",
              "test image factory-test:app is missing")


def test_a_legacy_developer_that_leaves_tests_red_never_reaches_a_human_gate(
        tmp_path, capsys, monkeypatch):
    thread = legacy(capsys, tmp_path, replies=2)
    assert status(capsys, thread)["interrupt"]["gate"] == "tests"
    ports = FakePorts(verify=[(False, RED[1])] * 5)

    console(capsys, monkeypatch, ports, *SELECT, "/resume accept")

    assert status(capsys, thread)["status"] == "escalated"
    assert ports.calls.count("developer/code") == 3 and "reviewer/review" not in ports.calls
    assert not any(call.startswith("pr ") for call in ports.calls)


@pytest.mark.parametrize(("replies", "writer"), [(0, "po"), (3, "reviewer")])
def test_a_legacy_role_that_changes_other_files_escalates(
        tmp_path, capsys, monkeypatch, replies, writer):
    thread = legacy(capsys, tmp_path, replies=replies)
    ports = FakePorts(**{f"{writer}_changed": [["src/other.py"]]})

    console(capsys, monkeypatch, ports, *SELECT, "/resume accept")

    shown = status(capsys, thread)
    assert shown["status"] == "escalated" and "src/other.py" in shown["reason"], shown
    assert not any(call.startswith("pr ") for call in ports.calls)


def test_the_push_of_a_legacy_run_still_needs_the_human_accept(tmp_path, capsys, monkeypatch):
    thread = legacy(capsys, tmp_path)
    ports = FakePorts(pr=["open"])
    drive(capsys, thread, "push", ports)
    make_legacy(tmp_path)
    calls = list(ports.calls)

    console(capsys, monkeypatch, ports, *SELECT, "/model claude-next", "/effort high", "/retry",
            "/resume", "/resume answer yes")

    assert status(capsys, thread)["interrupt"]["gate"] == "push"
    assert ports.calls == calls

    console(capsys, monkeypatch, ports, *SELECT, "/resume accept")

    assert [call for call in ports.calls if call.startswith("pr ")] == ["pr factory/short-001"]
    assert status(capsys, thread)["interrupt"]["gate"] == "merge"


@pytest.mark.parametrize("before_e5", [False, True], ids=["bare-profile", "before-e5"])
def test_rework_at_a_legacy_review_gate_reuses_the_saved_report(
        tmp_path, capsys, monkeypatch, before_e5):
    thread = legacy(capsys, tmp_path, before_e5=before_e5)
    ports = FakePorts()
    drive(capsys, thread, "review", ports)
    make_legacy(tmp_path, before_e5=before_e5)
    saved, reruns = values(thread), []
    assert saved["code_report_task"] == saved["current"]["id"]
    ports.acceptance_report = reruns.append
    calls = len(ports.calls)

    console(capsys, monkeypatch, ports, *SELECT, "/resume rework tidy up")

    assert status(capsys, thread)["interrupt"]["gate"] == "review"
    assert ports.contexts["reviewer/review"][-1]["report"] == saved["code_report"]
    assert reruns == []
    assert "developer/code" not in ports.calls[calls:]
    assert not any(call.startswith("pr ") for call in ports.calls)


# --- old command line and machine interfaces -------------------------------------------------


@pytest.mark.parametrize("argv", [
    [], ["start"], ["resume"], ["resume", "t", "answer"], ["retry"], ["status"], ["diagnose"],
    ["start", "p", "f", " "], ["resume", "--client", "x", "t"], ["unknown"]])
def test_wrong_arguments_print_usage_and_exit_2(capsys, argv):
    assert main(argv, ports=FakePorts()) == 2
    assert capsys.readouterr() == ("", USAGE + "\n")


@pytest.mark.parametrize("words", [["resume", "nope", "accept"], ["retry", "nope"]])
def test_an_unknown_thread_is_refused_with_the_message_of_main(capsys, words):
    assert main(words, ports=FakePorts()) == 2
    assert capsys.readouterr() == (
        "", f"thread nope: nothing to {words[0]} (unknown or finished thread)\n")


def test_the_mcp_server_speaks_only_json_rpc_on_stdio(tmp_path):
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                    "clientInfo": {"name": "legacy", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
    project = project_dir(tmp_path / "one")
    env = os.environ | {"PYTHONPATH": str(REPO), "FACTORY_RUNS_DIR": str(tmp_path / "runs")}
    server = subprocess.Popen(
        [sys.executable, "-m", "orchestrator", "mcp-server", str(project), "diag-legacy"],
        cwd=tmp_path, env=env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL)
    lines = []
    watchdog = threading.Timer(60, server.kill)
    watchdog.start()
    try:
        for request in requests:
            server.stdin.write(json.dumps(request) + "\n")
            server.stdin.flush()
            if "id" in request:
                lines.append(server.stdout.readline())
        server.stdin.close()
        lines += server.stdout.readlines()
        assert server.wait(timeout=15) == 0
    finally:
        watchdog.cancel()
        if server.poll() is None:
            server.kill()
            server.wait()

    messages = [json.loads(line) for line in lines]
    assert all(message["jsonrpc"] == "2.0" for message in messages)
    assert [message["id"] for message in messages] == [1, 2]
    assert messages[1]["result"]["tools"]
