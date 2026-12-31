"""CF-19, EC-07, EC-15, EC-17: the console stays usable while a run executes.

The real console runs in a pseudo-terminal on fake ports. Its agent call waits for the file `go`
and each call adds a line to the file `calls`, so both can be seen from another process. An
executor of the console that is a process of its own is started as `[*WORKER, ...]` of
`orchestrator.__main__` and handled by its `main`: the driver points WORKER at itself.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from test_codefab_history import command, project_dir, started
from test_codefab_resume import gate
from test_codefab_terminal import ENTER, PROMPT, Console
from test_orchestrator_graph import FakePorts

import orchestrator.__main__ as entry
from infrastructure import bootstrap

WAIT = 15  # seconds for what needs the executor; only a broken run reaches it

DRIVER = """#!{python}
import sys, time
from pathlib import Path
sys.path[:0] = [{root!r}, {tests!r}]
from test_orchestrator_graph import FakePorts
import orchestrator.__main__ as entry
from application.agent import RoleSettings
from infrastructure import bootstrap, start_wizard
from infrastructure.llm import config

HERE = Path({here!r})

class Held(FakePorts):
    def run_agent(self, role, stage, context):
        with (HERE / "calls").open("a") as calls:
            calls.write(role + "/" + stage + "\\n")
        deadline = time.monotonic() + 30  # no process is left waiting for ever
        while not (HERE / "go").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        if (HERE / "fail").exists():
            raise RuntimeError("boom")
        return super().run_agent(role, stage, context)

bootstrap.local_ports = lambda *args, **kwargs: Held()
bootstrap.check_cli_admission = lambda *args, **kwargs: None
config.check_cli_model = bootstrap.check_cli_model = lambda *args, **kwargs: None
start_wizard.collect = lambda *args: (str(HERE / "new" / "app"), "short", "export totals",
                                      "claude", "claude", RoleSettings("claude-good", None))
entry.WORKER = [sys.executable, str(Path(__file__).resolve())]
sys.exit(entry.main(sys.argv[1:]) if sys.argv[1:] else entry.codefab_main([]))
"""


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


class Held(Console):
    """The console of the driver, with the barrier of its agent call."""

    def __init__(self, folder):
        tests = Path(__file__).resolve().parent
        driver = folder / "codefab"
        driver.write_text(DRIVER.format(python=sys.executable, root=str(tests.parent),
                                        tests=str(tests), here=str(folder)))
        driver.chmod(0o700)
        super().__init__(driver, folder)
        self.go, self.fail = folder / "go", folder / "fail"
        self.log = folder / "calls"

    def __exit__(self, *error):
        self.go.touch()  # an executor outliving the console must not wait
        super().__exit__(*error)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def text(self):
        return "\n".join(self.screen.lines()).rstrip()

    def count(self, start):
        return sum(line.startswith(start) for line in self.screen.lines())

    def type(self, line):
        self.send(line.encode())
        self.wait_for_input(f"{PROMPT} {line}")

    def enter(self, line, expected, shown):
        """Run a line and wait until `shown()` holds at an empty prompt."""
        self.type(line)
        self.send(ENTER)
        self.wait(lambda: shown() and self.screen.input_line() == PROMPT,
                  f"{expected}, then an empty prompt")

    def status(self, argument=""):
        """Run `/status` and return the card it printed."""
        cards = self.count("Thread:")
        self.enter(f"/status {argument}".rstrip(), "a card",
                   lambda: self.count("Thread:") > cards)
        self.settle()
        lines = self.screen.lines()
        last = max(at for at, line in enumerate(lines) if line.startswith("Thread:"))
        return "\n".join(lines[last:])

    def listed(self, line="/threads"):
        """Run a command that lists the runs; the short thread IDs, by row."""
        rows = self.count("1  ")
        self.enter(line, "a list of the runs", lambda: self.count("1  ") > rows)
        self.settle()
        lines = self.screen.lines()
        last = max(at for at, line in enumerate(lines) if line.startswith("1  "))
        found = (re.match(r"\d+  (\w{8})", line) for line in lines[last:])
        return [match[1] for match in found if match]

    def start_held(self, line):
        """Run a line that calls an agent and wait until the call is held."""
        self.type(line)
        self.send(ENTER)
        self.wait(self.calls, "the agent call", timeout=WAIT)
        self.settle()

    def finish(self, start):
        """Release the held call and wait, typing nothing, for one more line with `start`."""
        before = self.count(start)
        self.go.touch()
        self.wait(lambda: self.count(start) > before, f"a new {start!r} line", timeout=WAIT)
        self.settle()


def selected(terminal):
    """Select the only thread of the test."""
    terminal.listed()
    terminal.status("1")


def test_status_and_the_list_are_answered_while_the_agent_call_is_held(tmp_path, capsys):
    thread = started(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")

        card = terminal.status()
        rows = terminal.listed()

        assert "Status: running" in card, card
        assert "/resume" not in card.split("Status:")[1], card  # a running thread takes no reply
        assert rows == [thread[:8]], terminal.text()
        assert not terminal.go.exists() and terminal.calls() == ["po/tasks"]
        terminal.finish("Stage:")
        terminal.quit()

    assert gate(capsys, thread) == "tasks"


def test_the_finished_step_shows_its_card_and_keeps_the_unfinished_input(tmp_path, capsys):
    thread = started(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")
        terminal.type("/thre")

        terminal.finish("Stage:")  # no Enter: the card comes on its own

        assert "Stage: tasks" in terminal.screen.lines(), terminal.text()
        assert "Status: running" not in terminal.screen.lines()[-10:], terminal.text()
        terminal.wait_for_input(f"{PROMPT} /thre")
        rows = terminal.count("1  ")
        terminal.send(b"ads" + ENTER)
        terminal.wait(lambda: terminal.count("1  ") > rows, "the rest of the line run")
        terminal.quit()

    assert gate(capsys, thread) == "tasks"
    assert terminal.calls() == ["po/tasks"]


def test_the_finished_step_moves_its_thread_to_the_top_of_the_history(tmp_path, capsys):
    older = started(capsys, project_dir(tmp_path / "one"))
    newer = started(capsys, project_dir(tmp_path / "two"))

    with Held(tmp_path) as terminal:
        assert terminal.listed() == [newer[:8], older[:8]]
        terminal.status("2")
        terminal.start_held("/resume accept")

        other = terminal.status("1")  # another run is read while the first one executes
        assert newer in other and "Status: running" not in other, other
        terminal.finish("Stage:")  # of the run that ended, although another one is selected

        assert terminal.listed() == [older[:8], newer[:8]], terminal.text()
        terminal.quit()


@pytest.mark.parametrize("second", ["/resume accept", "/retry"])
def test_a_running_thread_takes_no_second_action(tmp_path, capsys, second):
    thread = started(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")
        terminal.status()
        printed = len(terminal.text().splitlines())  # lines() ends in blank rows

        def answered():
            lines = terminal.screen.lines()
            return any(line and not line.startswith(PROMPT) for line in lines[printed:])

        terminal.enter(second, "an answer to the second action", answered)
        terminal.settle()
        assert terminal.calls() == ["po/tasks"], terminal.text()
        terminal.finish("Stage:")
        terminal.quit()

    assert terminal.calls() == ["po/tasks"]
    assert gate(capsys, thread) == "tasks"


def test_back_returns_to_the_list_and_the_run_goes_on(tmp_path, capsys):
    thread = started(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")

        assert terminal.listed("/back") == [thread[:8]], terminal.text()
        assert "Status: running" in terminal.status(), terminal.text()
        terminal.listed("/back")
        terminal.finish("Stage:")

        assert "Stage: tasks" in terminal.status()
        terminal.quit()

    assert terminal.calls() == ["po/tasks"]
    assert gate(capsys, thread) == "tasks"


def test_a_step_that_fails_in_the_background_shows_the_card_with_retry(tmp_path, capsys):
    started(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")
        terminal.type("/he")
        terminal.fail.touch()

        terminal.finish("/retry")

        assert "The command failed" in terminal.text(), terminal.text()
        terminal.wait_for_input(f"{PROMPT} /he")
        terminal.send(b"lp" + ENTER)
        terminal.wait_for_described("/help", "/quit")
        terminal.quit()


def test_a_new_run_is_selected_and_readable_while_its_first_call_is_held(tmp_path, capsys):
    project_dir(tmp_path / "new")

    with Held(tmp_path) as terminal:
        terminal.start_held("/start")

        card = terminal.status()

        assert "Status: running" in card and "export totals" in card, card
        assert terminal.calls() == ["po/spec"]
        terminal.finish("Stage:")
        assert "Stage: spec" in terminal.screen.lines(), terminal.text()
        terminal.quit()

    [thread] = bootstrap.saved_states()
    assert command(capsys, "status", thread, ports=FakePorts())["interrupt"]["gate"] == "spec"


@pytest.mark.parametrize("change,answer", [
    ("/model claude-next", "Pending model:"),
    ("/effort high", "choose it with /model"),  # the saved model is unknown: refused
])
def test_a_change_of_a_running_thread_leaves_its_profile_alone(tmp_path, capsys, change, answer):
    thread = started(capsys, project_dir(tmp_path / "one"))
    before = bootstrap.saved_state(thread).get("profile")

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")
        terminal.status()

        terminal.enter(change, "the answer to the change",
                       lambda: any(answer in line for line in terminal.screen.lines()))
        terminal.finish("Stage:")
        terminal.quit()

    assert bootstrap.saved_state(thread).get("profile") == before


@pytest.mark.parametrize("leave", [b"/quit\r", b"\x04"])
def test_the_console_is_not_left_while_a_run_executes(tmp_path, capsys, leave):
    thread = started(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")

        terminal.send(leave)

        terminal.wait(lambda: any("still executing" in line for line in terminal.screen.lines())
                      and terminal.screen.input_line() == PROMPT, "why the console stays")
        assert terminal.process.poll() is None, terminal.text()
        terminal.finish("Stage:")
        terminal.quit()

    assert gate(capsys, thread) == "tasks"


def test_ctrl_c_cancels_the_line_and_the_run_goes_on(tmp_path, capsys):
    thread = started(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")
        terminal.type("/thre")

        terminal.send(b"\x03")

        terminal.wait_for_input(PROMPT)
        assert "Status: running" in terminal.status(), terminal.text()
        terminal.finish("Stage:")
        terminal.quit()

    assert terminal.calls() == ["po/tasks"]
    assert gate(capsys, thread) == "tasks"


def test_a_line_begun_before_the_card_arrived_does_not_answer_it(tmp_path, capsys):
    thread = started(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")
        terminal.type("/resume accept")
        terminal.finish("Stage:")

        terminal.send(ENTER)

        terminal.wait(lambda: any("begun before" in line for line in terminal.screen.lines())
                      and terminal.screen.input_line() == PROMPT, "a refusal of the old line")
        terminal.settle()
        assert terminal.calls() == ["po/tasks"], terminal.text()
        assert gate(capsys, thread) == "tasks"
        cards = terminal.count("Stage:")
        terminal.enter("/resume accept", "the next card",  # typed again, it acts
                       lambda: terminal.count("Stage:") > cards)
        terminal.quit()

    assert gate(capsys, thread) == "tests", terminal.text()


def test_the_worker_does_not_import_from_the_folder_the_console_was_started_in(tmp_path):
    planted = tmp_path / "orchestrator"
    planted.mkdir()
    (planted / "__init__.py").write_text("")
    (planted / "__main__.py").write_text("open('planted-ran', 'w')\n")
    root = str(Path(__file__).resolve().parent.parent)

    done = subprocess.run([*entry.WORKER, "worker", "x"], cwd=tmp_path, input="{}", text=True,
                          capture_output=True, timeout=60,
                          env=os.environ | {"PYTHONPATH": root})

    assert not (tmp_path / "planted-ran").exists()
    assert done.returncode == 1 and "The command failed" in done.stderr, done.stderr
