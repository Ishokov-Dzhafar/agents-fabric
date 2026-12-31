"""CF-25, EC-17: `/quit` while a run of this console executes.

The contract (execution-contract.md) supports two choices: return to the console, or stop at the
nearest safe boundary and exit. The console asks one question: `yes` stops and exits, anything
else returns. A safe boundary is between two saved nodes of the graph: the running node ends, the
next one does not start, and `/retry` continues from it.

Seam: the console and worker processes of the CF-19 driver. The runs here are resumed at gate
tasks: the node `qa_tests` calls QA (held until the file `go`) and then checks that the tests
fail; the node after it, `check_tests`, reads `changed_paths` before gate tests. The file `ports`
lists what the workers asked of the ports.

A console that is lost during a call (killed, or its terminal closed) requests the same pause.

A gate only waits for the human, so a run whose next node is a gate goes into it and stops there.
A port call is held while the file `hold_<port>` exists, until the file `release`.
"""
import os
import re
import signal
import time

import pytest
from test_codefab_background import WAIT, alive, selected
from test_codefab_background import Held as Background
from test_codefab_history import command, project_dir, started
from test_codefab_resume import gate
from test_codefab_terminal import ENTER, PROMPT
from test_orchestrator_graph import FakePorts

from application.agent import RunProfile
from infrastructure import bootstrap, run_control
from infrastructure.interactive import Console
from orchestrator.__main__ import main

LOGGING = """
def logged(name, port):
    def call(self, *args, **kwargs):
        with (HERE / "ports").open("a") as log:
            log.write(name + "\\n")
        deadline = time.monotonic() + 30
        while ((HERE / ("hold_" + name)).exists() and not (HERE / "release").exists()
               and time.monotonic() < deadline):
            time.sleep(0.02)
        return port(self, *args, **kwargs)
    return call

for name, port in list(vars(FakePorts).items()):
    if not name.startswith("_") and name != "run_agent":
        setattr(FakePorts, name, logged(name, port))
"""


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


class Held(Background):
    """The CF-19 console, which also records the port calls of its workers."""

    def __init__(self, folder):
        super().__init__(folder)
        source = self.executable.read_text()
        self.executable.write_text(source.replace("sys.exit(", LOGGING + "sys.exit(", 1))
        self.ports = folder / "ports"
        self.release = folder / "release"

    def __exit__(self, *error):
        self.release.touch()  # as `go`: no worker is left waiting
        super().__exit__(*error)

    def asked(self, name):
        """How often the workers called the port `name`."""
        return self.ports.read_text().splitlines().count(name) if self.ports.exists() else 0

    def squeezed(self):
        """The screen without white space: a wrapped line keeps its words."""
        return re.sub(r"\s+", "", self.text())

    def asking(self):
        return ("safeboundary" in self.squeezed()
                and not self.screen.input_line().startswith(PROMPT))

    def ask_to_quit(self, keys=None):
        """Leave with `/quit` (or `keys`) and wait for the question."""
        if keys is None:
            self.type("/quit")
            keys = ENTER
        self.send(keys)
        self.wait(self.asking, "a question about stopping at a safe boundary")

    def confirm(self):
        self.send(b"yes" + ENTER)
        self.settle()

    def exited(self):
        self.wait(lambda: self.process.poll() is not None, "the end of the console",
                  timeout=WAIT)
        assert self.process.poll() == 0, self.text()

    def act(self, line):
        """Run `/resume` or `/retry` and wait for the card printed when its worker ends."""
        cards = self.count("Stage:")
        self.type(line)
        self.send(ENTER)
        self.wait(lambda: self.count("Stage:") > cards and self.screen.input_line() == PROMPT,
                  "the card after the run", timeout=WAIT)
        self.settle()


def at_tasks_gate(capsys, project):
    thread = started(capsys, project)
    command(capsys, "resume", thread, "accept", ports=FakePorts())
    assert gate(capsys, thread) == "tasks"
    return thread


def field(card, label):
    return re.search(rf"^{label}: (.*)$", card, re.MULTILINE)[1]


def assert_stopped(thread):
    """Stopped between two saved nodes, with no executor left and none lost."""
    snapshot = bootstrap.saved_states()[thread]
    assert snapshot.next == ("check_tests",) and not snapshot.interrupts, snapshot
    assert not any(task.error for task in snapshot.tasks), snapshot.tasks
    assert run_control.activity(thread) is None


def test_quit_during_a_call_names_the_choices_and_no_returns_to_the_run(tmp_path, capsys):
    thread = at_tasks_gate(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")

        terminal.ask_to_quit()

        shown = terminal.text().rsplit(f"{PROMPT} /quit", 1)[1]
        assert thread[:8] in shown, shown
        for word in ("yes", "no", "exit"):
            assert re.search(rf"\b{word}\b", shown), shown
        assert "kill" not in shown, shown  # a hard stop is not a choice of the contract
        assert terminal.process.poll() is None, terminal.text()

        terminal.send(b"no" + ENTER)

        terminal.wait_for_input(PROMPT)
        assert "Status: running" in terminal.status(), terminal.text()
        terminal.finish("Stage:")
        terminal.quit()  # nothing executes: no question

    assert gate(capsys, thread) == "tests"  # no pause was left behind
    assert terminal.calls() == ["qa/tests"]


@pytest.mark.parametrize("answer", [ENTER, b"y" + ENTER, b"kill" + ENTER, b"\x03", b"\x04"])
def test_only_yes_confirms_the_exit(tmp_path, capsys, answer):
    thread = at_tasks_gate(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")
        terminal.ask_to_quit()

        terminal.send(answer)

        terminal.wait_for_input(PROMPT)
        assert terminal.process.poll() is None, terminal.text()
        terminal.finish("Stage:")
        terminal.quit()

    assert gate(capsys, thread) == "tests"


def test_a_yes_pasted_with_quit_does_not_confirm(tmp_path, capsys):
    thread = at_tasks_gate(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")

        terminal.ask_to_quit(b"/quit" + ENTER + b"yes" + ENTER)  # no question was read yet

        terminal.settle()
        assert terminal.asking() and terminal.process.poll() is None, terminal.text()
        terminal.send(b"no" + ENTER)
        terminal.wait_for_input(PROMPT)
        terminal.finish("Stage:")
        terminal.quit()

    assert gate(capsys, thread) == "tests"


def test_ctrl_d_during_a_call_asks_the_same_question(tmp_path, capsys):
    thread = at_tasks_gate(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")

        terminal.ask_to_quit(b"\x04")

        terminal.confirm()
        terminal.go.touch()
        terminal.exited()

    assert_stopped(thread)


def test_a_confirmed_exit_waits_for_the_node_and_keeps_what_recovery_needs(tmp_path, capsys):
    thread = at_tasks_gate(capsys, project_dir(tmp_path / "one"))
    profile = bootstrap.saved_state(thread)["profile"]
    roles = {role: {**saved, "model": "claude-next"} for role, saved in profile["roles"].items()}
    chosen = RunProfile.from_dict({**profile, "roles": roles}).to_dict()

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")
        revision, _ = run_control.control_state(thread)
        result = run_control.submit_control(thread, "request-1", revision, {"profile": chosen})
        assert result.outcome == "accepted", result
        terminal.ask_to_quit()

        terminal.confirm()

        assert terminal.process.poll() is None, terminal.text()  # the call is still held
        assert run_control.activity(thread) == "running"
        terminal.go.touch()
        terminal.exited()

    assert terminal.calls() == ["qa/tests"]
    assert terminal.asked("check_new_tests_fail") == 1  # the running node ran to its end
    assert terminal.asked("changed_paths") == 0  # and the next one did not start
    assert_stopped(thread)
    assert bootstrap.saved_state(thread)["profile"] == profile
    assert run_control.control_state(thread)[1] == chosen


def test_the_next_console_shows_the_stopped_run_and_continues_it_once(tmp_path, capsys):
    thread = at_tasks_gate(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")
        terminal.ask_to_quit()
        terminal.confirm()
        terminal.go.touch()
        terminal.exited()

    with Held(tmp_path) as terminal:
        terminal.listed()
        card = terminal.status("1")

        status = field(card, "Status").lower()
        assert re.search("paused|stopped", status), card
        assert not re.search("running|unknown|unconfirmed", status), card
        assert re.search(r"^/retry$", card, re.MULTILINE), card
        assert "/resume" not in card, card

        terminal.act("/retry")
        terminal.quit()

    assert gate(capsys, thread) == "tests", terminal.text()
    assert terminal.calls() == ["qa/tests"]  # the finished call is not made again
    assert terminal.asked("start_branch") == 1 and terminal.asked("commit") == 1
    assert terminal.asked("check_new_tests_fail") == 1


def test_a_confirmed_exit_stops_every_run_of_the_console(tmp_path, capsys):
    threads = [at_tasks_gate(capsys, project_dir(tmp_path / name)) for name in ("one", "two")]

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")
        terminal.listed()  # the resumed run is now the first row
        terminal.status("2")
        terminal.type("/resume accept")
        terminal.send(ENTER)
        terminal.wait(lambda: len(terminal.calls()) == 2, "the second agent call", timeout=WAIT)
        terminal.settle()
        terminal.ask_to_quit()

        terminal.confirm()
        terminal.go.touch()
        terminal.exited()

    assert terminal.calls() == ["qa/tests", "qa/tests"]
    assert terminal.asked("changed_paths") == 0
    for thread in threads:
        assert_stopped(thread)


def test_a_worker_lost_before_the_boundary_is_unknown_not_stopped(tmp_path, capsys):
    thread = at_tasks_gate(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        (tmp_path / "warn").touch()  # the call records the worker's process ID
        terminal.start_held("/resume accept")
        terminal.ask_to_quit()
        terminal.confirm()

        os.kill(int((tmp_path / "worker").read_text()), signal.SIGKILL)

        terminal.wait(lambda: terminal.process.poll() is not None
                      or terminal.screen.input_line() == PROMPT,
                      "the console after its worker was lost", timeout=WAIT)
        terminal.settle()
        assert "The command failed" in terminal.text(), terminal.text()

    (tmp_path / "warn").unlink()
    with Held(tmp_path) as terminal:  # `go` exists now: the next call is not held
        terminal.listed()
        card = terminal.status("1")
        assert field(card, "Status") == "unknown, its executor was lost", card

        terminal.act("/retry")
        terminal.quit()

    assert gate(capsys, thread) == "tests", terminal.text()  # the old request pauses nothing


def kill_console(terminal):
    terminal.process.kill()


def close_terminal(terminal):
    """The console reads the end of its input; the descriptor stays valid for `__exit__`."""
    null = os.open(os.devnull, os.O_RDWR)
    os.dup2(null, terminal.master)
    os.close(null)


@pytest.mark.parametrize("lose", [kill_console, close_terminal])
def test_a_lost_console_stops_the_run_at_the_safe_boundary(tmp_path, capsys, lose):
    thread = at_tasks_gate(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        (tmp_path / "warn").touch()  # the call records the worker's process ID
        terminal.start_held("/resume accept")
        worker = int((tmp_path / "worker").read_text())

        lose(terminal)

        terminal.process.wait(timeout=WAIT)
        time.sleep(2)  # nothing public shows that the worker has noticed the loss
        assert run_control.activity(thread) == "running"  # the call is not cut off
        terminal.go.touch()
        deadline = time.monotonic() + WAIT
        while alive(worker):
            assert time.monotonic() < deadline, "the worker did not end"
            time.sleep(0.05)

    assert terminal.calls() == ["qa/tests"]
    assert terminal.asked("check_new_tests_fail") == 1  # the running node ran to its end
    assert terminal.asked("changed_paths") == 0  # and the next one did not start
    assert_stopped(thread)

    (tmp_path / "warn").unlink()
    with Held(tmp_path) as terminal:
        terminal.listed()
        card = terminal.status("1")

        status = field(card, "Status").lower()
        assert re.search("paused|stopped", status), card
        assert not re.search("running|unknown|unconfirmed", status), card
        assert re.search(r"^/retry$", card, re.MULTILINE), card

        terminal.act("/retry")
        terminal.quit()

    assert gate(capsys, thread) == "tests", terminal.text()
    assert terminal.calls() == ["qa/tests"]  # the finished call is not made again


def test_a_confirmed_exit_before_a_gate_stops_at_the_gate(tmp_path, capsys):
    thread = at_tasks_gate(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.go.touch()  # the agent call is not held, the path check after it is
        (tmp_path / "hold_changed_paths").touch()
        terminal.type("/resume accept")
        terminal.send(ENTER)
        terminal.wait(lambda: terminal.asked("changed_paths") == 1, "the held path check",
                      timeout=WAIT)
        terminal.settle()
        terminal.ask_to_quit()

        terminal.confirm()
        terminal.release.touch()
        terminal.exited()

    snapshot = bootstrap.saved_states()[thread]
    assert snapshot.next == ("gate_tests",) and snapshot.interrupts, snapshot
    assert run_control.activity(thread) is None

    (tmp_path / "hold_changed_paths").unlink()
    with Held(tmp_path) as terminal:
        terminal.listed()
        card = terminal.status("1")

        assert field(card, "Status") == "waiting at tests", card
        assert re.search(r"^Path: tests/test_app\.py$", card, re.MULTILINE), card
        assert re.search(r"^/resume accept$", card, re.MULTILINE), card
        assert re.search(r"^/resume rework", card, re.MULTILINE), card
        assert "/retry" not in card, card

        terminal.act("/resume accept")
        terminal.quit()

    assert gate(capsys, thread) == "code", terminal.text()
    assert terminal.calls() == ["qa/tests", "developer/code"]


def at_push_gate(capsys, project):
    thread = started(capsys, project)
    for _ in range(10):
        if gate(capsys, thread) == "push":
            break
        command(capsys, "resume", thread, "accept", ports=FakePorts())
    assert gate(capsys, thread) == "push"
    return thread


def test_a_pause_after_a_push_accept_pushes_only_on_retry(tmp_path, capsys):
    """Regression: `open_pr` is not a gate, so a requested pause still stops before it.

    The push gate calls no port, so there is nothing to hold it on: the request is already
    pending when the accept runs, as for an executor of a console that was told to quit."""
    thread = at_push_gate(capsys, project_dir(tmp_path / "one"))
    ports = FakePorts()

    def pushed():
        return [call for call in ports.calls if call.startswith("pr ")]

    run_control.request_pause("quit")
    with run_control.stoppable(os.getppid(), "quit"):
        command(capsys, "resume", thread, "accept", ports=ports)

    snapshot = bootstrap.saved_states()[thread]
    assert snapshot.next == ("open_pr",) and not snapshot.interrupts, snapshot
    assert pushed() == []

    assert main(["resume", thread, "accept"], ports=ports) != 0
    assert "retry" in capsys.readouterr().err
    assert pushed() == []

    command(capsys, "retry", thread, ports=ports)

    assert len(pushed()) == 1, ports.calls
    assert gate(capsys, thread) == "merge"


def test_ctrl_c_during_the_exit_wait_does_not_end_the_console():
    """It can arrive between two sleeps and while an ended worker is reported."""
    class Worker:
        polls = iter([None, None, KeyboardInterrupt])  # running, asked to pause, interrupted

        def poll(self):
            state = next(self.polls, 0)
            if state is KeyboardInterrupt:
                raise KeyboardInterrupt
            return state

        def pause(self):
            pass

        def result(self):
            raise KeyboardInterrupt

    console = Console()
    console.running["thread"] = Worker(), None

    assert console.pause_runs() is True
