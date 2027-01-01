"""EC-02, EC-15: commands and safe input of the installed console, seen through a terminal.

Input is bytes written to a pseudo-terminal. Output is the screen those bytes produce, rebuilt
from the subset of VT100 sequences that prompt_toolkit emits.
"""
import codecs
import fcntl
import os
import pty
import re
import select
import signal
import struct
import subprocess
import termios
import time

import pytest
import test_codefab_entrypoint as entrypoint

installed_codefab = entrypoint.installed_codefab

ROWS, COLUMNS = 40, 100
PROMPT = "codefab>"
COMMANDS = ("/help", "/projects", "/threads", "/history", "/start", "/resume", "/retry",
            "/status", "/retrieval", "/model", "/effort", "/back", "/quit")
UNFINISHED = tuple(name for name in COMMANDS
                   if name not in ("/help", "/projects", "/threads", "/history", "/start",
                                   "/resume", "/retry", "/status", "/retrieval", "/model",
                                   "/effort", "/back", "/quit"))
ESCAPE, TAB, ENTER, UP, DOWN = b"\x1b", b"\t", b"\r", b"\x1b[A", b"\x1b[B"
SEQUENCE = re.compile(r"\x1b\[([?>=]?)([0-9;]*)([ -/]*)([@-~])|\x1b\][^\x07]*\x07|\x1b[^\[\]]")


class Screen:
    def __init__(self, reply):
        self.reply = reply
        self.scrollback = []
        self.columns = COLUMNS
        self.cells = [[" "] * COLUMNS for _ in range(ROWS)]
        self.row = self.column = 0
        self.pending = ""
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")

    def feed(self, data):
        text = self.pending + self.decoder.decode(data)
        position = 0
        while position < len(text):
            character = text[position]
            if character == "\x1b":
                match = SEQUENCE.match(text, position)
                if not match:
                    break  # the rest of the sequence is still on its way
                if match[4]:
                    self.control(match[1], match[2], match[4])
                position = match.end()
                continue
            if character == "\r":
                self.column = 0
            elif character == "\n":
                self.line_feed()
            elif character == "\b":
                self.column = max(self.column - 1, 0)
            elif character >= " ":
                if self.column >= self.columns:
                    self.column = 0
                    self.line_feed()
                self.write(character)
                self.column += 1
            position += 1
        self.pending = text[position:]

    def write(self, character):
        self.cells[self.row][self.column] = character

    def resize(self, columns):
        self.cells = [(row + [" "] * columns)[:columns] for row in self.cells]
        self.columns = columns
        self.column = min(self.column, columns - 1)

    def line_feed(self):
        if self.row < ROWS - 1:
            self.row += 1
        else:
            self.scrollback.append("".join(self.cells.pop(0)))
            self.cells.append([" "] * self.columns)

    def control(self, private, parameters, final):
        if private:
            return
        values = [int(value or 0) for value in parameters.split(";")]
        count = values[0] or 1
        if final == "A":
            self.row = max(self.row - count, 0)
        elif final == "B":
            self.row = min(self.row + count, ROWS - 1)
        elif final == "C":
            self.column = min(self.column + count, self.columns - 1)
        elif final == "D":
            self.column = max(min(self.column, self.columns - 1) - count, 0)
        elif final == "G":
            self.column = min(count, self.columns) - 1
        elif final in "Hf":
            self.row = min(count, ROWS) - 1
            self.column = min((values[1:] or [1])[0] or 1, self.columns) - 1
        elif final == "K":
            self.cells[self.row][self.column:] = [" "] * (self.columns - self.column)
        elif final == "J":
            if values[0] == 0:
                self.cells[self.row][self.column:] = [" "] * (self.columns - self.column)
                for row in range(self.row + 1, ROWS):
                    self.cells[row] = [" "] * self.columns
            else:
                self.cells = [[" "] * self.columns for _ in range(ROWS)]
        elif final == "n" and values[0] == 6:
            self.reply(f"\x1b[{self.row + 1};{min(self.column, self.columns - 1) + 1}R".encode())

    def lines(self):
        return [line.rstrip() for line in self.scrollback + ["".join(row) for row in self.cells]]

    def input_line(self):
        """The line holding the cursor, where the user's typing appears."""
        return "".join(self.cells[self.row]).rstrip()


class Console:
    def __init__(self, executable, directory, environment=None):
        self.executable, self.directory = executable, directory
        self.environment = environment or {}

    def __enter__(self):
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLUMNS, 0, 0))
        environment = (os.environ | {"TERM": "xterm-256color", "PYTHONPATH": ""}
                       | self.environment)
        self.process = subprocess.Popen([str(self.executable)], stdin=slave, stdout=slave,
                                        stderr=slave, cwd=self.directory, env=environment)
        os.close(slave)
        self.output = b""  # every byte the console wrote, also what the screen does not show
        self.screen = Screen(lambda data: os.write(self.master, data))
        try:
            self.wait_for_input(PROMPT)
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()
        os.close(self.master)

    def read(self, timeout):
        if not select.select([self.master], [], [], timeout)[0]:
            return False
        try:
            data = os.read(self.master, 65536)
        except OSError:
            data = b""
        self.output += data
        self.screen.feed(data)
        return bool(data)

    def wait(self, condition, expected, timeout=5):
        deadline = time.monotonic() + timeout
        while not condition():
            shown = "\n".join(self.screen.lines()).rstrip()
            assert time.monotonic() < deadline, f"expected {expected}; screen:\n{shown}"
            self.read(0.05)

    def settle(self):
        """Read until the terminal is quiet, before asserting that nothing happened."""
        while self.read(0.3):
            pass

    def send(self, keys):
        os.write(self.master, keys)

    def resize(self, columns):
        """Change the width of the terminal and tell the console, as a terminal emulator does."""
        self.settle()
        fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, columns, 0, 0))
        self.screen.resize(columns)
        self.process.send_signal(signal.SIGWINCH)  # the pty is not its controlling terminal
        self.settle()

    def wait_for_input(self, expected):
        self.wait(lambda: self.screen.input_line() == expected, f"input line {expected!r}")

    def rows_describing(self, command):
        """Menu or help rows: the command followed on the same row by a description."""
        row = re.compile(rf"^\s*{command}\s+[^\W\d_]")
        return [line for line in self.screen.lines() if row.match(line)]

    def wait_for_described(self, *commands):
        self.wait(lambda: all(self.rows_describing(name) for name in commands),
                  f"{', '.join(commands)} with descriptions")

    def unavailable(self, command):
        return [line for line in self.screen.lines()
                if re.search(rf"{command}\b", line) and "unavailable" in line.lower()]

    def wait_for_unavailable(self, command):
        self.wait(lambda: self.unavailable(command) and self.screen.input_line() == PROMPT,
                  f"a message that {command} is unavailable, then an empty prompt")

    def retrieval_offers(self):
        return [line for line in self.screen.lines() if line.startswith("/retrieval index")]

    def wait_for_retrieval_offer(self):
        self.wait(lambda: self.retrieval_offers() and self.screen.input_line() == PROMPT,
                  "the retrieval operations, then an empty prompt")

    def quit(self):
        self.send(b"/quit" + ENTER)
        deadline = time.monotonic() + 5
        while self.process.poll() is None and time.monotonic() < deadline:
            self.read(0.05)
        assert self.process.poll() == 0, "\n".join(self.screen.lines()).rstrip()


@pytest.fixture
def console(installed_codefab, tmp_path):
    with Console(installed_codefab, tmp_path) as opened:
        yield opened


def test_slash_shows_commands_with_descriptions(console):
    console.send(b"/")
    console.wait(lambda: sum(bool(console.rows_describing(name)) for name in COMMANDS) >= 5,
                 "a menu of commands with descriptions after '/'")
    console.send(b"st")
    console.wait_for_described("/start", "/status")
    console.wait(lambda: not console.rows_describing("/help"), "/help filtered out by '/st'")


def test_tab_completes_a_command(console):
    console.send(b"/retri")
    console.wait_for_described("/retrieval")
    console.send(TAB)
    console.wait_for_input(f"{PROMPT} /retrieval")
    console.send(ENTER)
    console.wait_for_retrieval_offer()
    console.quit()


def test_arrows_and_enter_select_a_command(console):
    console.send(b"/ret")
    console.wait_for_described("/retry", "/retrieval")
    choices = {f"{PROMPT} /retry", f"{PROMPT} /retrieval"}
    console.send(DOWN)
    console.wait(lambda: console.screen.input_line() in choices, "the first choice highlighted")
    first = console.screen.input_line()
    second = (choices - {first}).pop()
    console.send(DOWN)
    console.wait_for_input(second)
    console.send(UP)
    console.wait_for_input(first)
    console.send(DOWN)
    console.wait_for_input(second)
    console.send(ENTER)
    assert second.endswith("/retrieval")
    console.wait_for_retrieval_offer()
    console.quit()


def test_escape_cancels_the_input_without_running_it(console):
    console.send(b"/retry")
    console.wait_for_input(f"{PROMPT} /retry")
    console.send(ESCAPE)
    console.wait_for_input(PROMPT)
    console.wait(lambda: not console.rows_describing("/retry"), "the menu closed by Escape")
    console.settle()
    assert not console.unavailable("/retry")
    console.quit()


def test_history_recalls_a_command_without_running_it(console):
    console.send(b"/retrieval" + ENTER)
    console.wait_for_retrieval_offer()
    console.send(UP)
    console.wait_for_input(f"{PROMPT} /retrieval")
    console.settle()
    assert len(console.retrieval_offers()) == 1
    console.send(ESCAPE)
    console.wait_for_input(PROMPT)
    console.quit()


def test_help_lists_every_command_with_a_description(console):
    console.send(b"/help" + ENTER)
    console.wait_for_described(*COMMANDS)
    console.wait_for_input(PROMPT)
    console.quit()


def test_unfinished_commands_say_they_are_unavailable(console):
    for command in UNFINISHED:
        console.send(command.encode() + ENTER)
        console.wait_for_unavailable(command)
    console.quit()


# EC-15 (CF-26). Alt/Option keys reach the console as sequences that start with Escape.
@pytest.mark.parametrize("keys", [
    pytest.param(b"\x1bb", id="alt-b"),  # Option+Left of the macOS Terminal
    pytest.param(b"\x1bf", id="alt-f"),  # Option+Right
    pytest.param(b"\x1b\x7f", id="alt-backspace"),
    pytest.param(b"\x1b[1;3D", id="alt-left"),
    pytest.param(b"\x1b\x1b[D", id="escape-prefixed-left"),
    pytest.param(b"\x1bx", id="alt-x"),  # Alt keys without a binding of their own
    pytest.param(b"\x1bz", id="alt-z"),
])
def test_an_alt_key_does_not_cancel_the_typed_line(console, keys):
    console.send(b"/history alpha beta")
    console.wait_for_input(f"{PROMPT} /history alpha beta")

    console.send(keys)
    console.settle()
    console.send(b"Z")  # it appears once the keys before it are processed

    console.wait(lambda: "Z" in console.screen.input_line(), "the typed Z")
    assert console.screen.input_line().startswith(f"{PROMPT} /history alpha"), \
        console.screen.input_line()


HOSTILE = b"\x1b]0;owned\x07\x1b[666m"


def test_a_pasted_unknown_command_cannot_drive_the_terminal(console):
    console.send(b"\x1b[200~/x" + HOSTILE + b"\x1b[201~")  # a bracketed paste
    console.settle()
    console.send(ENTER)

    console.wait_for_unavailable("/x")

    assert b"\x1b]0;owned" not in console.output and b"\x1b[666m" not in console.output
    console.quit()


# Regression tests from here on: these criteria of EC-15 held before CF-26.
def test_a_narrower_terminal_keeps_the_typed_line(console):
    console.send(b"/history alpha")
    console.wait_for_input(f"{PROMPT} /history alpha")

    console.resize(30)

    console.wait_for_input(f"{PROMPT} /history alpha")
    console.send(ENTER)
    console.wait(lambda: 'search "alpha"' in "".join(console.screen.lines())  # wrapped
                 and console.screen.input_line() == PROMPT, "the search, then a prompt")
    console.quit()


def test_progress_in_a_narrowed_terminal_keeps_input_id_status_and_navigation(
        tmp_path, capsys, monkeypatch):
    from test_codefab_background import Held, selected  # it imports this module
    from test_codefab_history import project_dir, started

    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    thread = started(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.start_held("/resume accept")
        terminal.type("/stat")
        terminal.resize(40)

        terminal.finish("Stage:")  # the card arrives above the prompt

        terminal.wait_for_input(f"{PROMPT} /stat")
        cards = terminal.count("Thread:")
        terminal.send(b"us" + ENTER)
        terminal.wait(lambda: terminal.count("Thread:") > cards
                      and terminal.screen.input_line() == PROMPT, "a new card, then a prompt")
        terminal.settle()
        lines = terminal.screen.lines()
        last = max(at for at, line in enumerate(lines) if line.startswith("Thread:"))
        shown = "".join(lines[last:])  # a long line is wrapped
        assert f"Thread: {thread}" in shown and "Status:" in shown, terminal.text()
        assert "/resume accept" in shown, terminal.text()
        terminal.quit()


@pytest.mark.parametrize("cancel", [ESCAPE, b"\x03"], ids=["escape", "ctrl-c"])
def test_a_cancelled_command_takes_no_action(tmp_path, capsys, monkeypatch, cancel):
    from test_codefab_background import Held, selected
    from test_codefab_history import project_dir, started
    from test_codefab_resume import gate

    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    thread = started(capsys, project_dir(tmp_path / "one"))

    with Held(tmp_path) as terminal:
        selected(terminal)
        terminal.type("/resume accept")

        terminal.send(cancel)
        terminal.wait_for_input(PROMPT)
        terminal.send(ENTER)
        terminal.settle()

        assert terminal.calls() == []
        terminal.quit()

    assert gate(capsys, thread) == "spec"


def test_a_new_console_has_no_history_of_an_earlier_one(installed_codefab, tmp_path):
    with Console(installed_codefab, tmp_path) as first:
        first.send(b"/history alpha" + ENTER)
        first.wait(lambda: any("No runs" in line for line in first.screen.lines()), "the search")
        first.wait_for_input(PROMPT)
        first.quit()

    with Console(installed_codefab, tmp_path) as second:
        second.send(UP)
        second.settle()

        assert second.screen.input_line() == PROMPT
        second.quit()


def test_the_card_shows_the_request_and_the_questions_escaped(tmp_path, capsys, monkeypatch):
    from test_codefab_history import command, project_dir
    from test_codefab_thread_card import card
    from test_orchestrator_graph import FakePorts, asks

    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    hostile = HOSTILE.decode() + "\x9b2J\u202e"
    ports = FakePorts(agents={("po", "spec"): [asks("which db" + hostile)]})
    out = command(capsys, "start", str(project_dir(tmp_path / "one")), "short", "sort" + hostile,
                  ports=ports)

    shown = card(capsys, out["thread"])

    assert "which db" in shown and "sort" in shown, shown
    assert not {"\x1b", "\x07", "\x9b", "\u202e"} & set(shown), ascii(shown)


def test_the_summary_of_a_new_run_shows_the_request_and_the_path_escaped(console, tmp_path):
    project = tmp_path / "app\x1b[666m"
    project.mkdir()
    steps = (("Project", str(project)), ("Feature", "short"), ("Request", "sort"),
             ("Provider", "claude"), ("Client", "claude"), ("Model", "claude-any"),
             ("Effort", "high"))

    console.send(b"/start" + ENTER)
    for step, answer in steps:
        console.wait(lambda: console.screen.input_line().startswith(step), f"the {step} step")
        hostile = HOSTILE if step in ("Project", "Request") else b""
        text = b"sort" + hostile if step == "Request" else answer.encode()
        console.send(b"\x1b[200~" + text + b"\x1b[201~" + ENTER)
    console.wait(lambda: console.screen.input_line().startswith("Start"), "the summary")

    assert b"\x1b]0;owned" not in console.output and b"\x1b[666m" not in console.output
    console.send(b"no" + ENTER)
    console.wait_for_input(PROMPT)
    console.quit()
