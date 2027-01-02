"""CF-24, EC-11, EC-13, EC-17: after a lost executor the saved settings and the fate of each
operation are told truthfully, and nothing finished is done again.

Every recorded call has a state, on a line of its own after the CF-23 line:

    Call <invocation id> state: started|completed|unknown

`completed`: the client answered. `started`: a confirmed owner is still inside the call.
`unknown`: anything else, a record saved before states too.

Seam: `main` and the console with the fake adapters of the CF-21 tests. A lost executor is a
forked process that kills itself at an external boundary: the agent client, or the checkpoint
store. A new client then reads what is left.
"""
import multiprocessing
import os
import re
import signal
import sqlite3
import sys
import time
from contextlib import closing

import pytest
import test_codefab_apply_pending as apply_pending
from langgraph.checkpoint.sqlite import SqliteSaver
from test_codefab_apply_pending import (
    A,
    B,
    accept,
    ask,
    at_tests_gate,
    attempts,
    command_of,
    pending,
)
from test_codefab_invocations import identities
from test_codefab_resume import SELECT, console
from test_codefab_start import ROLES
from test_codefab_thread_card import card, field
from test_codefab_waiting_profile import all_roles, settings, shown_roles
from test_orchestrator_graph import FakePorts

from application.agent import AgentError, ErrorCategory
from infrastructure import bootstrap, run_control
from orchestrator.__main__ import main

FORK = multiprocessing.get_context("fork")  # the child keeps the fakes of this process
WAIT = 30  # seconds; only a broken run ever reaches it
STATE = re.compile(r"^Call (\S+) state: (\S+)$", re.MULTILINE)
world = apply_pending.world  # the autouse fixture of the fake adapters


def kill():
    os.kill(os.getpid(), signal.SIGKILL)  # no release, no failure record, no `finally`


def lose_executor(argv, arm=lambda: None, ports=None):
    """Another process runs the command and is killed where `arm` or `ports` says."""
    def client():
        arm()
        main(argv, ports=ports)

    process = FORK.Process(target=client)
    process.start()
    process.join(WAIT)
    if process.is_alive():
        process.kill()
    assert process.exitcode == -signal.SIGKILL, "the executor never reached the point of loss"


def states(shown):
    """The state of each listed call, in the order of the calls."""
    by_id = dict(STATE.findall(shown))
    return [by_id.get(invocation) for invocation in identities(shown)]


def next_call(world):
    return len(world.calls) + 1


def assert_not_committed_again(world):
    """The tests were committed by the lost executor; only the earlier commit is seen here."""
    assert [message for message, _ in world.ports.commits] == ["short: spec and tasks"]


# --- A switch accepted before the loss: the current and the pending profile ---


def test_a_pending_choice_of_a_lost_executor_is_applied_once(world, tmp_path, capsys,
                                                             monkeypatch):
    """Regression: passes before CF-24."""
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)

    def arm():
        def saved_then_lost():
            ask(thread, "request-1", command_of(B))
            kill()

        world.during[next_call(world)] = saved_then_lost

    lose_executor(["resume", thread, "accept"], arm)
    shown = card(capsys, thread)
    assert shown_roles(shown, "Model") == dict.fromkeys(ROLES, A), shown
    assert shown_roles(shown, "Pending model") == dict.fromkeys(ROLES, B), shown

    assert main(["retry", thread]) == 0

    assert world.developer() == [B]
    assert settings(thread) == all_roles(B)
    assert pending(thread) is None
    assert attempts(thread) == 1
    assert_not_committed_again(world)


def test_a_loss_between_saving_and_clearing_the_choice_is_recovered(world, tmp_path, capsys,
                                                                    monkeypatch):
    """Regression: passes before CF-24."""
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    ask(thread, "request-1", command_of(B))

    def arm():
        save = bootstrap.save_profile

        def saved_then_lost(*args):
            save(*args)
            kill()

        bootstrap.save_profile = saved_then_lost  # in the child only

    lose_executor(["resume", thread, "accept"], arm)
    assert settings(thread) == all_roles(B)
    assert pending(thread) == command_of(B)["profile"]

    assert main(["retry", thread]) == 0

    assert world.developer() == [B]
    assert settings(thread) == all_roles(B)
    assert pending(thread) is None
    assert_not_committed_again(world)


def paused_with_pending(world, thread, capsys, monkeypatch):
    """A provider limit pauses the run, then a choice waits; codex is what it may switch to."""
    def limit():
        raise AgentError("limit", category=ErrorCategory.LIMIT)

    world.during[next_call(world)] = limit
    accept(thread)
    capsys.readouterr()
    ask(thread, "request-1", command_of(B))
    monkeypatch.setenv("FACTORY_MODEL", "codex-a")


def test_a_provider_switch_lost_before_it_is_saved_keeps_the_pending_choice(
        world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    paused_with_pending(world, thread, capsys, monkeypatch)

    def arm():  # in the child only: lost at its first write to the checkpoint store
        SqliteSaver.put = SqliteSaver.put_writes = lambda *args, **kwargs: kill()

    lose_executor(["retry", "--provider", "codex", thread], arm)

    assert settings(thread) == all_roles(A), "the switch was never saved"
    assert pending(thread) == command_of(B)["profile"], "the accepted choice is gone"


@pytest.mark.parametrize("switch,client,model", [
    ([], "claude", B),  # the pending choice is applied before the call
    (["--provider", "codex"], "codex", "codex-a"),  # the newer switch beats the pending choice
], ids=["same provider", "switch"])
def test_a_paused_run_whose_continuation_was_lost_can_be_retried(
        world, tmp_path, capsys, monkeypatch, switch, client, model):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    paused_with_pending(world, thread, capsys, monkeypatch)

    def arm():
        world.during[next_call(world)] = kill

    lose_executor(["retry", *switch, thread], arm)
    shown = card(capsys, thread)
    assert "/retry" in shown.split(), f"no way to recover the run is offered:\n{shown}"

    assert main(["retry", thread]) == 0

    assert world.calls[-1][:3] == ("developer/code", client, model)
    assert bootstrap.saved_state(thread)["profile"]["provider"] == client
    assert pending(thread) is None


# --- The fate of an agent call ---


def test_a_call_is_started_while_it_runs_and_completed_after_it(world, tmp_path, capsys,
                                                                monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    seen = []
    world.during[next_call(world)] = lambda: seen.append(card(capsys, thread))

    accept(thread)
    capsys.readouterr()

    [running] = seen
    assert states(running) == ["completed"] * 3 + ["started"], running
    after = card(capsys, thread)
    assert states(after) == ["completed"] * 4, after


def test_a_call_of_a_lost_executor_is_unknown_and_stays_so_after_the_retry(
        world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)

    def arm():
        world.during[next_call(world)] = kill

    lose_executor(["resume", thread, "accept"], arm)
    made = list(world.calls)

    shown = card(capsys, thread)

    assert "unknown" in field(shown, "Status"), shown
    assert "/retry" in shown.split(), "the existing recovery procedure is offered"
    assert states(shown) == ["completed"] * 3 + ["unknown"], shown
    assert world.calls == made, "reading the run must not repeat the call"

    seen = []
    world.during[next_call(world)] = lambda: seen.append(card(capsys, thread))
    assert main(["retry", thread]) == 0
    capsys.readouterr()
    shown = card(capsys, thread)

    [running] = seen  # inside the retried call the lost one is not running again
    assert states(running) == ["completed"] * 3 + ["unknown", "started"], running
    assert states(shown) == ["completed"] * 3 + ["unknown", "completed"], shown


def test_a_call_that_failed_without_an_answer_is_unknown(world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)

    def broken():
        raise RuntimeError("the client broke off")

    world.during[next_call(world)] = broken
    with pytest.raises(RuntimeError):
        main(["resume", thread, "accept"])
    capsys.readouterr()

    shown = card(capsys, thread)

    assert states(shown) == ["completed"] * 3 + ["unknown"], shown


def test_a_call_recorded_before_states_is_unknown_and_new_calls_are_recorded(
        world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    store = bootstrap.runs_dir() / "control.sqlite"
    with closing(sqlite3.connect(store)) as db, db:  # the table as CF-23 wrote it
        db.execute("DROP TABLE invocations")
        db.execute("CREATE TABLE invocations (id TEXT PRIMARY KEY, thread TEXT NOT NULL, "
                   "role TEXT NOT NULL, stage TEXT NOT NULL, provider TEXT NOT NULL, "
                   "client TEXT NOT NULL, model TEXT, effort TEXT)")
        db.execute("INSERT INTO invocations VALUES ('old', ?, 'po', 'spec', 'claude', "
                   "'claude', ?, NULL)", (thread, A))

    old = card(capsys, thread)
    accept(thread)
    capsys.readouterr()
    shown = card(capsys, thread)

    assert states(old) == ["unknown"], old
    assert states(shown) == ["unknown", "completed"], shown


# --- One owner, and nothing finished is done again ---


class LostPorts(FakePorts):
    def run_agent(self, role, stage, context):
        kill()


class BrokenPorts(FakePorts):
    def run_agent(self, role, stage, context):
        raise RuntimeError("the call failed")


def test_a_card_shown_before_another_executor_was_lost_cannot_repeat_its_call(
        world, tmp_path, capsys, monkeypatch):
    """The retry of the other client saves no checkpoint and no profile, only its ownership."""
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    with pytest.raises(RuntimeError):
        main(["resume", thread, "accept"], ports=BrokenPorts())
    capsys.readouterr()
    ports = FakePorts()
    made = []

    def another_client():
        with monkeypatch.context() as patch:  # a forked process closes stdin: give it a real one
            patch.setattr(sys, "stdin", sys.__stdin__)
            lose_executor(["retry", thread], ports=LostPorts())

    *_, refused, chosen = console(
        capsys, monkeypatch, ports, *SELECT, another_client, "/retry",
        lambda: made.extend(ports.calls), "/retry")

    assert made == [], "the call of unknown fate was repeated from an older card"
    assert "choose again" in refused, refused
    assert "unknown" in field(refused, "Status"), refused
    assert "developer/code" in ports.calls, f"the new card must allow the recovery: {chosen}"
    assert run_control.activity(thread) is None


def test_recovery_does_not_repeat_a_finished_push_and_pr(world, tmp_path, capsys, monkeypatch):
    """Regression: passes before CF-24."""
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    for _ in range(4):  # gates tests, code, review and push: the PR is opened
        accept(thread)
    capsys.readouterr()
    done = list(world.ports.commits), [c for c in world.ports.calls if c.startswith("pr ")]
    assert done[1] == ["pr factory/short-001"]

    def arm():
        world.during[next_call(world)] = kill  # the call after the merge is confirmed

    lose_executor(["resume", thread, "accept"], arm)
    assert main(["retry", thread]) == 0

    assert world.stages()[-1] == "qa/acceptance"
    assert (list(world.ports.commits),
            [c for c in world.ports.calls if c.startswith("pr ")]) == done


def lose_at_the_checkpoint_after(node_goes_to):
    """In the child: killed at the checkpoint that would record the step to `node_goes_to`, once
    the writes of the node that leads there are saved."""
    put, channel = SqliteSaver.put, f"branch:to:{node_goes_to}"

    def lost(saver, config, checkpoint, metadata, new_versions):
        if channel in new_versions:
            saved = (config["configurable"]["checkpoint_id"], channel)
            while True:  # the writes are saved by another thread; `lose_executor` bounds this
                with saver.cursor(transaction=False) as cursor:
                    if cursor.execute("SELECT 1 FROM writes WHERE checkpoint_id = ? AND "
                                      "channel = ?", saved).fetchone():
                        kill()
                time.sleep(0.01)
        return put(saver, config, checkpoint, metadata, new_versions)

    SqliteSaver.put = lost


@pytest.mark.parametrize("accepted,goes_to,commits,calls,waits_at", [
    (1, "commit_code", ["001: code"], ["reviewer/review"], "review"),  # lost after the gate
    (1, "mutation", [], ["reviewer/review"], "review"),  # lost after commit_code
    (3, "wait_merge", [], [], "merge"),  # lost after open_pr
], ids=["gate", "commit", "open_pr"])
def test_a_run_lost_after_a_node_was_saved_continues_after_that_node(
        world, tmp_path, capsys, monkeypatch, accepted, goes_to, commits, calls, waits_at):
    """An ordinary run, never paused or escalated."""
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    for _ in range(accepted):
        accept(thread)
    capsys.readouterr()

    lose_executor(["resume", thread, "accept"], lambda: lose_at_the_checkpoint_after(goes_to))
    assert not bootstrap.saved_snapshot(thread).next, "lost between the writes and the checkpoint"
    before = list(world.ports.commits), list(world.ports.calls), world.stages()

    shown = card(capsys, thread)

    assert "/retry" in shown.split(), f"no way to recover the run is offered:\n{shown}"
    assert main(["retry", thread]) == 0

    # only what the lost executor had not done yet
    assert [message for message, _ in world.ports.commits[len(before[0]):]] == commits
    assert not [c for c in world.ports.calls[len(before[1]):] if c.startswith("pr ")]
    assert world.stages()[len(before[2]):] == calls
    assert bootstrap.saved_snapshot(thread).interrupts[0].value["gate"] == waits_at
