"""EC-02, EC-07, EC-16: `/resume` and `/retry` in the console act on the selected thread.

`/status N` selects a thread and shows its card. `/resume <reply>` (the forms the card lists) and
`/retry` act on it through the checks of the command line, and only on the state the user was last
shown. After an action, and after a refusal of an outdated one, the card of the current state is
printed. The console is entered through `codefab_main`; its ports are fakes.
"""
import io
import json
import sys
from contextlib import contextmanager, redirect_stderr
from types import SimpleNamespace

import pytest
from prompt_toolkit import PromptSession
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from test_codefab_history import command, project_dir, started
from test_codefab_thread_card import field, saved_finished
from test_equivalent_mutants import Ports, claim
from test_orchestrator_graph import FakePorts, asks

import orchestrator.__main__ as entry
from infrastructure import bootstrap, run_control
from orchestrator.__main__ import codefab_main, main

SELECT = ("/threads", "/status 1")  # the only thread of the test


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


def inline_worker(monkeypatch):
    """Run the console's worker jobs in this process, on its fake ports: each has ended, and is
    reported, before the next line is typed."""
    def launch(thread, job):
        errors = io.StringIO()
        with redirect_stderr(errors):
            code = entry.run_job(json.loads(json.dumps(job)))  # as it crosses the pipe
        return SimpleNamespace(poll=lambda: code, result=lambda: (code, errors.getvalue()))

    monkeypatch.setattr(entry, "launch_worker", launch)


def console(capsys, monkeypatch, ports, *steps):
    """Type the lines into one console; a callable among them runs between two lines, as another
    client would. What each line printed."""
    monkeypatch.setattr(bootstrap, "local_ports", lambda *args, **kwargs: ports)
    pending, outputs, typed = [*steps, "/quit"], [], []

    def prompt(session, *args, **kwargs):
        if typed:
            outputs.append(capsys.readouterr().out)
        while callable(pending[0]):
            pending.pop(0)()
        typed.append(pending.pop(0))
        return typed[-1]

    with monkeypatch.context() as patch, create_pipe_input() as pipe, create_app_session(
            input=pipe, output=DummyOutput()):
        inline_worker(patch)
        patch.setattr(PromptSession, "prompt", prompt)
        patch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
        patch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
        assert codefab_main([]) == 0
    assert not pending, "the console closed before the last line"
    return outputs


def status(capsys, thread):
    return command(capsys, "status", thread, ports=FakePorts())


def gate(capsys, thread):
    return status(capsys, thread)["interrupt"]["gate"]


def checkpoint(thread):
    with bootstrap.open_graph(FakePorts()) as graph:
        return graph.get_state({"configurable": {"thread_id": thread}}).config


def test_resume_accept_moves_the_selected_thread_to_the_next_gate(tmp_path, capsys,
                                                                  monkeypatch):
    thread = started(capsys, project_dir(tmp_path / "one"))
    ports = FakePorts()

    *_, shown = console(capsys, monkeypatch, ports, *SELECT, "/resume accept")

    assert gate(capsys, thread) == "tasks", shown
    assert "tasks" in field(shown, "Stage")
    assert ports.calls.count("po/tasks") == 1


def test_resume_rework_gives_the_comment_to_the_stage(tmp_path, capsys, monkeypatch):
    thread = started(capsys, project_dir(tmp_path / "one"))
    ports = FakePorts()

    console(capsys, monkeypatch, ports, *SELECT, "/resume rework name the currency")

    assert gate(capsys, thread) == "spec"
    [context] = ports.contexts["po/spec"]
    assert "name the currency" in str(context)


def test_resume_answer_takes_the_quoted_text_of_the_card_form(tmp_path, capsys, monkeypatch):
    thread = command(capsys, "start", str(project_dir(tmp_path / "one")), "short", "sort",
                     ports=FakePorts(agents={("po", "spec"): [asks("Which store?")]}))["thread"]

    console(capsys, monkeypatch, FakePorts(), *SELECT, '/resume answer "SQLite, one file"')

    assert gate(capsys, thread) == "spec"
    assert bootstrap.saved_state(thread)["answers"][-1]["answer"] == "SQLite, one file"


def test_resume_accept_with_ids_approves_only_those_mutants(tmp_path, capsys, monkeypatch):
    def scripted():
        return Ports(agents={("qa", "mutation"): [claim("m_1", "m_2")]}, mutation=[0.5, 0.9])

    ports = scripted()
    out = command(capsys, "start", str(project_dir(tmp_path / "one")), "short", "sort",
                  ports=ports)
    for _ in range(40):
        if out["interrupt"]["gate"] == "equivalent":
            break
        out = command(capsys, "resume", out["thread"], "accept", ports=ports)

    console(capsys, monkeypatch, ports, *SELECT, "/resume accept m_2")

    assert ports.mutation_tasks[-1]["equivalent"] == ["m_2"]


def test_retry_repeats_the_unfinished_step(tmp_path, capsys, monkeypatch):
    thread = started(capsys, project_dir(tmp_path / "one"))
    with pytest.raises(RuntimeError, match="boom"):
        main(["resume", thread, "accept"],
             ports=FakePorts(agents={("po", "tasks"): [RuntimeError("boom")]}))
    capsys.readouterr()
    ports = FakePorts()

    *_, shown = console(capsys, monkeypatch, ports, *SELECT, "/retry")

    assert gate(capsys, thread) == "tasks", shown
    assert "tasks" in field(shown, "Stage")
    assert ports.calls.count("po/tasks") == 1


def test_a_reply_the_state_does_not_take_changes_nothing(tmp_path, capsys, monkeypatch):
    thread = started(capsys, project_dir(tmp_path / "one"))
    before = checkpoint(thread)
    ports = FakePorts()

    unselected, _, _, unknown, answer, ids, retry, _ = console(
        capsys, monkeypatch, ports, "/resume accept", *SELECT, "/resume maybe",
        "/resume answer yes", "/resume accept m_1", "/retry", "/help")

    assert "/threads" in unselected, unselected
    for output in (unknown, answer):
        assert "rework" in output and "unavailable" not in output, output
    assert ids and retry and "unavailable" not in ids + retry
    assert ports.calls == []
    assert checkpoint(thread) == before


def test_an_action_on_an_outdated_card_is_refused_and_shows_the_current_one(tmp_path, capsys,
                                                                            monkeypatch):
    thread = started(capsys, project_dir(tmp_path / "one"))
    ports = FakePorts()

    def another_client():  # back at the same gate, but with a new spec the user has not seen
        command(capsys, "resume", thread, "rework", "shorter", ports=FakePorts())

    *_, stale, chosen_again = console(
        capsys, monkeypatch, ports, *SELECT, another_client, "/resume accept", "/resume accept")

    assert "spec" in field(stale, "Stage")
    assert ports.calls.count("po/tasks") == 1, "only the second choice may act"
    assert gate(capsys, thread) == "tasks", chosen_again


def test_the_outdated_card_is_detected_under_the_owner_lock(tmp_path, capsys, monkeypatch):
    thread = started(capsys, project_dir(tmp_path / "one"))
    ports, real, raced = FakePorts(), run_control.sole_executor, []

    @contextmanager
    def beaten_to_the_lock(*args):
        if not raced:  # the other client gets the lock first and is done before this one
            raced.append(True)
            command(capsys, "resume", thread, "rework", "shorter", ports=FakePorts())
        with real(*args):
            yield

    def arm():
        monkeypatch.setattr(run_control, "sole_executor", beaten_to_the_lock)

    *_, shown = console(capsys, monkeypatch, ports, *SELECT, arm, "/resume accept")

    assert raced, "the console acted without owning the thread"
    assert ports.calls == [], shown
    assert gate(capsys, thread) == "spec"
    assert "spec" in field(shown, "Stage")


def test_nothing_is_pushed_without_an_accept_at_the_push_gate(tmp_path, capsys, monkeypatch):
    thread = started(capsys, project_dir(tmp_path / "one"))
    ports = FakePorts()

    def pushed():
        return [call for call in ports.calls if call.startswith("pr ")]

    def not_pushed_yet():
        assert gate(capsys, thread) == "push"
        assert pushed() == []

    # spec, tasks, tests, code, review lead to the push gate
    console(capsys, monkeypatch, ports, *SELECT, *["/resume accept"] * 5, not_pushed_yet,
            "/resume", "/resume yes", "/retry", not_pushed_yet, "/resume accept")

    assert len(pushed()) == 1
    assert gate(capsys, thread) == "merge"


def test_a_saved_run_of_an_unexpected_shape_does_not_close_the_console(tmp_path, capsys,
                                                                       monkeypatch):
    project = project_dir(tmp_path / "one")
    number = saved_finished("0numberx", project, request=123)
    gateless = started(capsys, project)
    read = bootstrap.saved_states

    def damaged():
        states = read()
        [waiting] = states[gateless].interrupts
        states[gateless] = states[gateless]._replace(
            interrupts=(SimpleNamespace(value={}, id=waiting.id),))
        return states

    monkeypatch.setattr(bootstrap, "saved_states", damaged)

    [listed] = console(capsys, monkeypatch, FakePorts(), "/threads")
    rows = {thread: line.split()[0] for line in listed.splitlines()
            for thread in (number, gateless) if thread[:8] in line}
    assert set(rows) == {number, gateless}, listed
    _, first, second, help_text = console(
        capsys, monkeypatch, FakePorts(), "/threads", f"/status {rows[number]}",
        f"/status {rows[gateless]}", "/help")

    assert number in first and gateless in second, first + second
    assert "/quit" in help_text


def test_ctrl_c_during_execution_keeps_the_console_and_the_saved_step(tmp_path, capsys,
                                                                      monkeypatch):
    thread = started(capsys, project_dir(tmp_path / "one"))
    ports = FakePorts()
    run_agent = ports.run_agent

    def interrupted(*args, **kwargs):
        ports.run_agent = run_agent
        raise KeyboardInterrupt

    ports.run_agent = interrupted

    *_, stopped, shown = console(capsys, monkeypatch, ports, *SELECT, "/resume accept", "/retry")

    assert "Interrupted" in stopped and "/retry" in stopped.splitlines(), stopped
    assert gate(capsys, thread) == "tasks", shown
