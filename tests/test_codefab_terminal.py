"""EC-02: slash commands of the installed console, seen through a controlled terminal.

Input is bytes written to a pseudo-terminal. Output is the screen those bytes produce, rebuilt
from the subset of VT100 sequences that prompt_toolkit emits.
"""
import codecs
import fcntl
import os
import pty
import re
import select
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
                if self.column >= COLUMNS:
                    self.column = 0
                    self.line_feed()
                self.cells[self.row][self.column] = character
                self.column += 1
            position += 1
        self.pending = text[position:]

    def line_feed(self):
        if self.row < ROWS - 1:
            self.row += 1
        else:
            self.scrollback.append("".join(self.cells.pop(0)))
            self.cells.append([" "] * COLUMNS)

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
            self.column = min(self.column + count, COLUMNS - 1)
        elif final == "D":
            self.column = max(min(self.column, COLUMNS - 1) - count, 0)
        elif final == "G":
            self.column = min(count, COLUMNS) - 1
        elif final in "Hf":
            self.row = min(count, ROWS) - 1
            self.column = min((values[1:] or [1])[0] or 1, COLUMNS) - 1
        elif final == "K":
            self.cells[self.row][self.column:] = [" "] * (COLUMNS - self.column)
        elif final == "J":
            if values[0] == 0:
                self.cells[self.row][self.column:] = [" "] * (COLUMNS - self.column)
                for row in range(self.row + 1, ROWS):
                    self.cells[row] = [" "] * COLUMNS
            else:
                self.cells = [[" "] * COLUMNS for _ in range(ROWS)]
        elif final == "n" and values[0] == 6:
            self.reply(f"\x1b[{self.row + 1};{min(self.column, COLUMNS - 1) + 1}R".encode())

    def lines(self):
        return [line.rstrip() for line in self.scrollback + ["".join(row) for row in self.cells]]

    def input_line(self):
        """The line holding the cursor, where the user's typing appears."""
        return "".join(self.cells[self.row]).rstrip()


class Console:
    def __init__(self, executable, directory):
        self.executable, self.directory = executable, directory

    def __enter__(self):
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLUMNS, 0, 0))
        environment = os.environ | {"TERM": "xterm-256color", "PYTHONPATH": ""}
        self.process = subprocess.Popen([str(self.executable)], stdin=slave, stdout=slave,
                                        stderr=slave, cwd=self.directory, env=environment)
        os.close(slave)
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
