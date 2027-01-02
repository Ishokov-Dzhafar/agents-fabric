"""EC-11, EC-13, EC-17: one executor advances a thread, the others only read it.

The first client is a real second process running the command line. It is held inside a fake port,
so the second client acts while the first provably still executes. A thread and its project
checkout have one owner; the card calls a run active only while that owner is confirmed.
"""
import multiprocessing
import os
import sqlite3
import sys
import time
from contextlib import closing, contextmanager

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from test_codefab_history import command, project_dir, session, started
from test_codefab_thread_card import card, field
from test_orchestrator_graph import FakePorts

from infrastructure import bootstrap, logs
from orchestrator.__main__ import main

FORK = multiprocessing.get_context("fork")  # the child keeps the fakes installed by conftest
WAIT = 30  # seconds; only a broken run ever reaches it


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    return tmp_path / "runs"


class HeldPorts(FakePorts):
    """Fake ports that stop at the sandbox check or at the first agent call until released."""

    def __init__(self, hold):
        super().__init__()
        self.hold, self.entered, self.release = hold, FORK.Event(), FORK.Event()

    def _stop(self, point):
        if point == self.hold:
            self.entered.set()
            self.release.wait(WAIT)

    def check_sandbox(self, project):
        self._stop("sandbox")
        super().check_sandbox(project)

    def run_agent(self, role, stage, context):
        self._stop("agent")
        return super().run_agent(role, stage, context)


def client(argv, ports):
    sys.exit(main(argv, ports=ports))


@contextmanager
def executing(hold, *argv):
    """Another process that runs the command and is now held inside it."""
    ports = HeldPorts(hold)
    process = FORK.Process(target=client, args=(list(argv), ports))
    process.start()
    try:
        assert ports.entered.wait(WAIT), f"the first client never got to the {hold} call"
        yield process
        if process.is_alive():
            ports.release.set()
            process.join(WAIT)
            assert process.exitcode == 0, "the owner must finish its command"
    finally:
        if process.is_alive():  # set() would hang forever on a waiter that was killed
            ports.release.set()
            process.join(WAIT)
            process.kill()


def refused_as_busy(capsys, *argv):
    ports = FakePorts()
    code = main(list(argv), ports=ports)
    out, err = capsys.readouterr()
    assert (code, out, ports.calls) == (2, "", []), f"a second executor ran {argv}: {out}{err}"
    return err


@pytest.mark.parametrize("gates_passed, hold, second", [
    (1, "sandbox", ["resume", "accept"]),  # the saved state still shows the gate to both
    (0, "agent", ["retry"]),  # the saved state shows an unfinished step
], ids=["resume", "retry"])
def test_a_thread_being_executed_takes_no_second_executor(tmp_path, capsys, gates_passed, hold,
                                                          second):
    thread = started(capsys, project_dir(tmp_path / "one"))
    for _ in range(gates_passed):
        command(capsys, "resume", thread, "accept", ports=FakePorts())
    verb, *reply = second

    with executing(hold, "resume", thread, "accept"):
        err = refused_as_busy(capsys, verb, thread, *reply)
        command(capsys, "status", thread, ports=FakePorts())  # reading needs no ownership

    assert err.startswith(f"thread {thread}: "), err
    assert " refused" in (logs.folder() / "debug.log").read_text(), "the refusal is not logged"


def test_a_checkout_has_one_executor_and_other_projects_are_not_locked(tmp_path, capsys):
    one, two = project_dir(tmp_path / "one"), project_dir(tmp_path / "two")
    busy, neighbour = started(capsys, one), started(capsys, one)
    elsewhere = started(capsys, two)

    with executing("agent", "resume", busy, "accept"):
        refused_as_busy(capsys, "resume", neighbour, "accept")
        refused_as_busy(capsys, "start", str(one), "other", "export totals")
        out = command(capsys, "resume", elsewhere, "accept", ports=FakePorts())

    assert out["interrupt"]["gate"] == "tasks"
    # the refused thread is still where it was, and free once the owner is done
    out = command(capsys, "resume", neighbour, "accept", ports=FakePorts())
    assert out["interrupt"]["gate"] == "tasks"


def test_the_card_shows_a_run_with_a_confirmed_owner_as_running(tmp_path, capsys):
    thread = started(capsys, project_dir(tmp_path / "one"))

    with executing("agent", "resume", thread, "accept"):
        shown = card(capsys, thread)

    assert "running" in field(shown, "Status"), shown
    assert "waiting" in field(card(capsys, thread), "Status")  # released with the command


def test_the_card_shows_a_run_whose_owner_was_lost_as_unknown(tmp_path, capsys):
    thread = started(capsys, project_dir(tmp_path / "one"))

    with executing("agent", "resume", thread, "accept") as owner:
        owner.kill()  # no release, no failure record: the process is just gone
        owner.join(WAIT)
        shown = card(capsys, thread)

    assert "unknown" in field(shown, "Status"), shown
    assert "running" not in field(shown, "Status"), shown


def test_the_runs_are_listed_when_the_control_store_has_no_failures_yet(tmp_path, capsys,
                                                                        runs_dir):
    thread = started(capsys, project_dir(tmp_path / "one"))
    # whatever first creates the shared file, the failure times must still be readable
    with closing(sqlite3.connect(runs_dir / "control.sqlite")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS unrelated (id TEXT)")

    [shown] = session(capsys, "/threads")

    assert thread[:8] in shown, shown


@pytest.mark.parametrize("plant", ["linked folder", "open folder", "linked file", "fifo"])
def test_a_run_is_not_executed_on_an_untrusted_lock(tmp_path, capsys, runs_dir, plant):
    thread = started(capsys, project_dir(tmp_path / "one"))
    locks, outside = runs_dir / "locks", tmp_path / "outside"
    if plant == "linked folder":
        locks.rename(outside)
        locks.symlink_to(outside)
    elif plant == "open folder":
        locks.chmod(0o777)
    else:
        for lock in list(locks.iterdir()):
            lock.unlink()
            if plant == "fifo":
                os.mkfifo(lock)
            else:
                lock.symlink_to(outside)
    ports = FakePorts()

    code = main(["resume", thread, "accept"], ports=ports)

    out, err = capsys.readouterr()
    assert (code, out, ports.calls) == (2, "", []), err
    assert err.startswith(f"thread {thread}: "), err
    assert plant != "linked file" or not outside.exists(), "the link was followed"


def test_a_step_is_saved_before_the_next_one_calls_an_agent(tmp_path, capsys, monkeypatch):
    thread = started(capsys, project_dir(tmp_path / "one"))
    put = SqliteSaver.put

    def slow_put(*args):
        time.sleep(0.2)  # a background save would still be running when the next node starts
        return put(*args)

    class Looking(FakePorts):
        def run_agent(self, role, stage, context):
            self.saved.append(bootstrap.saved_states()[thread].next)
            return super().run_agent(role, stage, context)

    ports = Looking()
    ports.saved = []
    monkeypatch.setattr(SqliteSaver, "put", slow_put)

    command(capsys, "resume", thread, "accept", ports=ports)

    assert ports.saved == [("po_tasks",)]  # the running node: all steps before it are saved
