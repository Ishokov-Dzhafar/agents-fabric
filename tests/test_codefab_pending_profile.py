"""CF-20, EC-09, EC-10, EC-11: a model or effort chosen while an agent call runs is saved as
pending.

The call keeps the profile it was started with. The card, in this or another console and after a
restart of the interface, shows the current and the pending profile and where the pending one
starts to apply. The request and the time of the thread are saved together, and a request that is
delivered again changes nothing. Applying the pending profile is CF-21, cancelling it CF-22.

The command seam of the execution contract, in `infrastructure.run_control`:
    control_state(thread) -> (revision, pending profile dict or None)
    submit_control(thread, request_id, expected_revision, {"profile": dict})
        -> an object with `outcome` ("accepted", "conflict" or "refused") and `revision`

The held call is made by a `resume` in a process of its own, on the fake ports of the driver of
test_codefab_background, so it waits for the file `go` and every console here is a new one.
"""
import json
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from test_codefab_background import DRIVER, Held
from test_codefab_history import command
from test_codefab_model_options import VERSION, factory, pinned, qualify
from test_codefab_resume import SELECT, console
from test_codefab_start import ROLES, Ports
from test_codefab_thread_card import field, saved_finished
from test_codefab_waiting_profile import (
    all_roles,
    fail_next_stage,
    settings,
    shown_roles,
    start,
)
from test_orchestrator_graph import FakePorts

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from application.run_history import list_threads
from infrastructure import bootstrap, run_control
from orchestrator import __main__ as entry

CREATED = datetime(2100, 1, 1, tzinfo=UTC)  # later than the real time the held process saves
CHANGED = CREATED + timedelta(minutes=5)
BOUNDARY = "next agent call"  # where a pending profile starts to apply
WAIT = 15  # seconds; only a broken run reaches it


class Clock:
    now = CREATED

    def __call__(self):
        return self.now


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(bootstrap, "now", clock)
    return clock


@pytest.fixture(autouse=True)
def fakes(tmp_path, monkeypatch, factory_models):
    """claude-good and claude-next are qualified, claude-new is not. codex-a is qualified at the
    applied `medium` and at `high`, not at its declared `low`."""
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.delenv("FACTORY_MODEL", raising=False)
    monkeypatch.delenv("FACTORY_CALLER", raising=False)
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, **kwargs: VERSION)
    monkeypatch.setattr(bootstrap, "codex_catalog", lambda: None)  # no `codex` process
    factory(factory_models, claude=["claude-good", "claude-next", "claude-new"],
            codex_models=["codex-a"])
    pinned(tmp_path, monkeypatch, **{"codex-a": ["low", "medium", "high"]})
    qualify("claude", "claude-good")
    qualify("claude", "claude-next")
    qualify("codex", "codex-a")
    qualify("codex", "codex-a", effort="high")


@contextmanager
def held_call(tmp_path, thread):
    """`resume <thread> accept` by another process, its agent call held until the block ends or
    `release` is called."""
    tests = Path(__file__).resolve().parent
    driver = tmp_path / "executor"
    driver.write_text(DRIVER.format(python=sys.executable, root=str(tests.parent),
                                    tests=str(tests), here=str(tmp_path)))
    go, calls = tmp_path / "go", tmp_path / "calls"
    errors = tmp_path / "executor.err"
    with errors.open("w") as log:
        process = subprocess.Popen([sys.executable, str(driver), "resume", thread, "accept"],
                                   stdout=subprocess.DEVNULL, stderr=log)

    def release():
        go.touch()
        assert process.wait(timeout=WAIT) == 0, errors.read_text()

    try:
        deadline = time.monotonic() + WAIT
        while not calls.exists():
            assert process.poll() is None and time.monotonic() < deadline, errors.read_text()
            time.sleep(0.02)
        yield release
    finally:
        go.touch()
        try:
            process.wait(timeout=WAIT)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=WAIT)


def change(capsys, monkeypatch, line):
    """Type the change into a console of its own; what the line printed."""
    *_, shown = console(capsys, monkeypatch, Ports(), *SELECT, line)
    return shown


def new_card(capsys, monkeypatch):
    """The card as a console opened now shows it."""
    return console(capsys, monkeypatch, Ports(), *SELECT)[-1]


def assert_both_profiles(card, current, pending, label="Model"):
    assert shown_roles(card, label) == dict.fromkeys(ROLES, current), card
    assert shown_roles(card, f"Pending {label.lower()}") == dict.fromkeys(ROLES, pending), card
    assert BOUNDARY in card, card


def test_a_model_chosen_in_the_console_that_runs_the_call_is_pending(tmp_path, capsys,
                                                                     monkeypatch):
    start(capsys, monkeypatch, tmp_path)

    with Held(tmp_path) as terminal:
        terminal.listed()
        terminal.status("1")
        terminal.start_held("/resume accept")
        terminal.status()

        terminal.enter("/model claude-next", "the pending choice",
                       lambda: any(BOUNDARY in line for line in terminal.screen.lines()))
        own = terminal.status()
        other = new_card(capsys, monkeypatch)  # a second session, while the call is still held

        for card in (own, other):
            assert_both_profiles(card, "claude-good", "claude-next")
            assert field(card, "Status") == "running", card
        assert terminal.calls() == ["po/tasks"] and not terminal.go.exists()
        terminal.finish("Stage:")
        terminal.quit()


def test_the_pending_model_survives_a_restart_and_the_call_keeps_the_old_one(tmp_path, capsys,
                                                                             monkeypatch, clock):
    thread = start(capsys, monkeypatch, tmp_path)

    with held_call(tmp_path, thread) as release:
        assert "Pending model" not in new_card(capsys, monkeypatch)
        clock.now = CHANGED

        shown = change(capsys, monkeypatch, "/model claude-next")

        assert BOUNDARY in shown and "pending" in shown.lower(), shown
        card = new_card(capsys, monkeypatch)
        assert_both_profiles(card, "claude-good", "claude-next")
        assert field(card, "Status") == "running", card
        assert settings(thread) == all_roles("claude-good")
        assert (tmp_path / "calls").read_text().splitlines() == ["po/tasks"]
        release()

    [used] = bootstrap.saved_state(thread)["usage_detail"]["tasks"]
    assert used["model"] == "claude-good"
    assert "claude-next" in new_card(capsys, monkeypatch), "the choice must not be lost"


def test_the_request_and_the_time_of_the_thread_are_saved_together(tmp_path, capsys, monkeypatch,
                                                                   clock):
    thread = start(capsys, monkeypatch, tmp_path)
    later = saved_finished("9later00", tmp_path,
                           updated_at=(CREATED + timedelta(minutes=2)).isoformat())

    with held_call(tmp_path, thread):
        assert [run.thread for run in list_threads(bootstrap.saved_states())] == [later, thread]
        clock.now = CHANGED

        console(capsys, monkeypatch, Ports(), "/threads", "/status 2", "/model claude-next")

        states = bootstrap.saved_states()
        assert run_control.control_state(thread)[1]["roles"]["po"]["model"] == "claude-next"
        assert states[thread].values["updated_at"] == CHANGED.isoformat(timespec="microseconds")
        assert [run.thread for run in list_threads(states)] == [thread, later]


def test_an_effort_chosen_during_a_call_is_pending(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path, provider="codex")

    with held_call(tmp_path, thread):
        change(capsys, monkeypatch, "/effort high")

        card = new_card(capsys, monkeypatch)
        assert_both_profiles(card, "medium", "high", label="Effort")
        assert shown_roles(card, "Pending model") == dict.fromkeys(ROLES, "codex-a"), card
        assert settings(thread) == all_roles("codex-a", "medium")


@pytest.mark.parametrize("provider,line,reason", [
    ("claude", "/model claude-new", "qualif"), ("codex", "/effort low", "qualif")])
def test_a_refused_choice_during_a_call_is_not_saved_as_pending(tmp_path, capsys, monkeypatch,
                                                                provider, line, reason):
    thread = start(capsys, monkeypatch, tmp_path, provider=provider)

    with held_call(tmp_path, thread):
        if line.startswith("/effort"):  # the running call is admitted; `low` no longer is
            qualify("codex", "codex-a", passed=False)
        shown = change(capsys, monkeypatch, line)

        assert reason in shown.lower(), shown
        assert run_control.control_state(thread)[1] is None
        assert "Pending model" not in new_card(capsys, monkeypatch)


def test_a_newer_choice_after_the_call_leaves_no_older_pending_one(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)

    with held_call(tmp_path, thread) as release:
        change(capsys, monkeypatch, "/model claude-next")
        assert run_control.control_state(thread)[1] is not None
        release()

    change(capsys, monkeypatch, "/model claude-good")

    card = new_card(capsys, monkeypatch)
    assert shown_roles(card, "Model") == dict.fromkeys(ROLES, "claude-good"), card
    assert "claude-next" not in card, card
    assert run_control.control_state(thread)[1] is None


def command_of(model):
    roles = {role: RoleSettings(model) for role in ROLES}
    return {"profile": RunProfile("claude", "claude", "e2-v1", None, roles).to_dict()}


@pytest.fixture
def running(tmp_path, capsys, monkeypatch, clock):
    """A thread whose agent call is held; the requests below are made at CHANGED."""
    thread = start(capsys, monkeypatch, tmp_path)
    with held_call(tmp_path, thread):
        clock.now = CHANGED
        yield thread


def submit(thread, request, revision, model):
    return run_control.submit_control(thread, request, revision, command_of(model))


def saved_time(thread):
    return bootstrap.saved_states()[thread].values["updated_at"]


def test_a_request_delivered_again_is_not_a_second_change(running, clock):
    revision, pending = run_control.control_state(running)
    assert pending is None
    first = submit(running, "request-1", revision, "claude-next")
    assert first.outcome == "accepted" and first.revision > revision
    at = saved_time(running)
    clock.now = CHANGED + timedelta(minutes=1)

    again = submit(running, "request-1", revision, "claude-next")

    assert (again.outcome, again.revision) == ("accepted", first.revision)
    assert run_control.control_state(running) == (first.revision, command_of("claude-next")[
        "profile"])
    assert saved_time(running) == at == CHANGED.isoformat(timespec="microseconds")


def test_an_old_request_delivered_again_does_not_undo_a_later_choice(running):
    revision, _ = run_control.control_state(running)
    first = submit(running, "request-1", revision, "claude-next")
    second = submit(running, "request-2", first.revision, "claude-good")
    assert second.outcome == "accepted"

    submit(running, "request-1", revision, "claude-next")

    assert run_control.control_state(running) == (second.revision,
                                                  command_of("claude-good")["profile"])


@pytest.mark.parametrize("request_id,outcome", [("request-1", "refused"),
                                                ("request-2", "conflict")])
def test_a_reused_id_or_an_old_revision_changes_nothing(running, clock, request_id, outcome):
    revision, _ = run_control.control_state(running)
    submit(running, "request-1", revision, "claude-next")
    before, at = run_control.control_state(running), saved_time(running)
    clock.now = CHANGED + timedelta(minutes=1)

    result = submit(running, request_id, revision, "claude-good")

    assert result.outcome == outcome
    assert run_control.control_state(running) == before
    assert saved_time(running) == at


def test_a_choice_made_on_a_card_older_than_the_pending_one_is_refused(tmp_path, capsys,
                                                                       monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)

    with held_call(tmp_path, thread):
        def other_console():
            revision, _ = run_control.control_state(thread)
            submit(thread, "request-1", revision, "claude-next")

        *_, shown = console(capsys, monkeypatch, Ports(), *SELECT, other_console,
                            "/model claude-good")

        assert "choose again" in shown, shown
        assert run_control.control_state(thread)[1] == command_of("claude-next")["profile"]


def test_a_choice_during_a_call_is_made_on_top_of_the_pending_one(tmp_path, capsys,
                                                                  monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path, provider="codex")

    with held_call(tmp_path, thread):
        change(capsys, monkeypatch, "/effort high")
        change(capsys, monkeypatch, "/model codex-a")

        card = new_card(capsys, monkeypatch)
        assert shown_roles(card, "Pending effort") == dict.fromkeys(ROLES, "high"), card


def test_a_provider_switch_of_a_paused_run_drops_the_pending_choice(tmp_path, capsys,
                                                                    monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)
    fail_next_stage(capsys, thread, AgentError("limit", category=ErrorCategory.LIMIT))
    submit(thread, "request-1", run_control.control_state(thread)[0], "claude-next")
    monkeypatch.setenv("FACTORY_MODEL", "codex-a")

    command(capsys, "retry", "--provider", "codex", thread, ports=FakePorts())

    assert settings(thread) == all_roles("codex-a", "medium")
    assert run_control.control_state(thread)[1] is None


def test_a_choice_submitted_while_a_direct_change_is_admitted_is_not_erased(tmp_path, capsys,
                                                                            monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)
    admit = entry.changed_profile

    def admitted_while_another_console_chooses(*args):
        profile = admit(*args)
        submit(thread, "request-1", run_control.control_state(thread)[0], "claude-next")
        return profile

    monkeypatch.setattr(entry, "changed_profile", admitted_while_another_console_chooses)

    shown = change(capsys, monkeypatch, "/model claude-good")

    assert "choose again" in shown, shown
    assert run_control.control_state(thread)[1] == command_of("claude-next")["profile"]


@pytest.fixture
def mailbox(tmp_path, monkeypatch):
    """An empty control store; `submit_control` needs no saved thread."""
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "mailbox"))


@pytest.mark.parametrize("length,outcome", [
    (0, "refused"), (1, "accepted"),
    (run_control.REQUEST_ID_LIMIT, "accepted"), (run_control.REQUEST_ID_LIMIT + 1, "refused")])
def test_the_length_of_a_request_id_is_limited(mailbox, length, outcome):
    assert submit("thread", "r" * length, 0, "claude-good").outcome == outcome
    assert run_control.control_state("thread")[0] == (outcome == "accepted")


@pytest.mark.parametrize("over,outcome", [(0, "accepted"), (1, "refused")])
def test_the_size_of_a_command_is_limited(mailbox, over, outcome):
    padding = run_control.COMMAND_LIMIT - len(json.dumps(command_of("")))
    model, rest = divmod(padding, len(ROLES))
    command = command_of("m" * model)
    command["profile"]["restrictions"] += "x" * (rest + over)
    assert len(json.dumps(command)) == run_control.COMMAND_LIMIT + over

    result = run_control.submit_control("thread", "request-1", 0, command)

    assert result.outcome == outcome


def test_the_count_of_requests_of_a_thread_is_limited_with_a_reason(mailbox, monkeypatch):
    monkeypatch.setattr(run_control, "REQUESTS_LIMIT", 2)
    assert submit("thread", "request-1", 0, "claude-good").outcome == "accepted"
    assert submit("thread", "request-2", 1, "claude-next").outcome == "accepted"

    refused = submit("thread", "request-3", 2, "claude-good")

    assert (refused.outcome, refused.revision) == ("refused", 2)
    assert "limit of 2" in refused.reason
    assert run_control.control_state("thread") == (2, command_of("claude-next")["profile"])
    assert submit("thread", "request-1", 0, "claude-good").outcome == "accepted"  # redelivered
    assert submit("other", "request-3", 0, "claude-good").outcome == "accepted"


def test_the_console_says_why_the_count_limit_refused_a_choice(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)
    monkeypatch.setattr(run_control, "REQUESTS_LIMIT", 0)

    with held_call(tmp_path, thread):
        shown = change(capsys, monkeypatch, "/model claude-next")

        assert "limit of 0" in shown, shown
        assert run_control.control_state(thread)[1] is None


@pytest.mark.parametrize("shape", [
    lambda profile: {},
    lambda profile: {"other": profile},
    lambda profile: {"profile": profile, "extra": 1},
    lambda profile: {"profile": None},
    lambda profile: {"profile": {**profile, "roles": []}},
    lambda profile: {"profile": {}},
    lambda profile: [profile],
], ids=["empty", "wrong-key", "extra-key", "no-profile", "roles-list", "empty-profile", "list"])
def test_a_command_of_another_shape_is_refused(mailbox, shape):
    result = run_control.submit_control("thread", "request-1", 0,
                                        shape(command_of("claude-good")["profile"]))

    assert (result.outcome, result.revision) == ("refused", 0)
    assert run_control.control_state("thread") == (0, None)
