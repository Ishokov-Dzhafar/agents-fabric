"""Startup branding and terminal appearance through the public installed console."""
import fcntl
import hashlib
import os
import pty
import select
import signal
import struct
import subprocess
import sys
import termios
import threading
import time
from pathlib import Path

import pytest
import test_codefab_entrypoint as entrypoint
import test_codefab_terminal as vt
from prompt_toolkit.application.current import create_app_session
from prompt_toolkit.input import create_input
from prompt_toolkit.output.defaults import create_output
from test_codefab_terminal import Console

installed_codefab = entrypoint.installed_codefab
PIXEL_LOGO_MARKS = (
    "         ▗▄▟▙▄▖",
    "      ▄▟█▀▀▘ ▀▀██▄▖",
    "    ██▖     ▐███▀▀     ▀██▄▄██▝██▄▟█▛▝██▄▟██▝▜█▄▄▙▖▐██ ██▄▄██▐██▄▄██▘",
)


def test_startup_shows_the_official_logo_as_unicode_pixels(installed_codefab, tmp_path):
    with Console(installed_codefab, tmp_path) as terminal:
        lines = ["".join(row).rstrip() for row in terminal.screen.cells]
        assert lines[2] == PIXEL_LOGO_MARKS[0]
        assert lines[3] == PIXEL_LOGO_MARKS[1]
        assert lines[7] == PIXEL_LOGO_MARKS[2]
        rendered = "\n".join("".join(row[:72]) for row in terminal.screen.cells[:12])
        assert hashlib.sha256(rendered.encode()).hexdigest() == (
            "19b51216609e0dd221313a08ff73b6d99a8b2879c6fc57465d673d6f51cef2fd")
        assert lines[12] == "Codefab. Type /help for the commands, /quit to exit."
        assert not any("+----+" in line or "/ CF /|" in line for line in lines)
        assert sum("Codefab" in line for line in lines) == 1
        terminal.quit()


def test_ascii_output_encoding_uses_the_plain_wordmark(installed_codefab, tmp_path):
    with Console(installed_codefab, tmp_path, {"PYTHONIOENCODING": "ascii"}) as terminal:
        lines = terminal.screen.lines()
        assert "Codefab" in lines
        assert not any("+----+" in line or "▗▄▟▙▄▖" in line for line in lines)
        terminal.quit()


class ColorScreen(vt.Screen):
    """The PTY's visible cells, including SGR foreground/background and terminal defaults."""

    def __init__(self, reply):
        super().__init__(reply)
        self.default_fg, self.default_bg = "#f2e9e4", "#315a77"
        self.foreground, self.background = self.default_fg, self.default_bg
        self.colors = [[(self.foreground, self.background)] * self.columns for _ in range(vt.ROWS)]
        self.cursor_visible, self.reverse = True, False
        self.discarded = []
        self.feed(b"Previous shell output\r\n")
        self.feed(b"\x1b[30;1HPrevious footer below cursor\x1b[2;1H")
        self.feed(f"\x1b[{vt.ROWS};1HBottom shell row\x1b[2;1H".encode())

    def write(self, character):
        self.colors[self.row][self.column] = ((self.background, self.foreground) if self.reverse
                                             else (self.foreground, self.background))
        super().write(character)

    def line_feed(self):
        if self.row == vt.ROWS - 1:
            self.colors.pop(0)
            self.colors.append([(self.foreground, self.background)] * self.columns)
        super().line_feed()

    def resize(self, columns):
        self.colors = [(row + [(self.default_fg, self.default_bg)] * columns)[:columns]
                       for row in self.colors]
        super().resize(columns)

    def control(self, private, parameters, final):
        values = [int(value or 0) for value in parameters.split(";")]
        if private == "?" and parameters == "25":
            self.cursor_visible = final == "h"
        if not private and final == "m":
            self.attributes(values)
        if not private and final in {"J", "K"}:
            if final == "J" and values[0] == 2:
                self.discarded.extend("".join(row).rstrip() for row in self.cells
                                      if "".join(row).strip())
                self.colors = [[(self.foreground, self.background)] * self.columns
                               for _ in range(vt.ROWS)]
            else:
                self.colors[self.row][self.column:] = [
                    (self.foreground, self.background)] * (self.columns - self.column)
                if final == "J":
                    for row in range(self.row + 1, vt.ROWS):
                        self.colors[row] = [(self.foreground, self.background)] * self.columns
        super().control(private, parameters, final)

    def attributes(self, values):
        index = 0
        while index < len(values):
            code = values[index]
            if code == 0:
                self.foreground, self.background = self.default_fg, self.default_bg
                self.reverse = False
            elif code == 7:
                self.reverse = True
            elif code == 27:
                self.reverse = False
            elif code == 39:
                self.foreground = self.default_fg
            elif code == 49:
                self.background = self.default_bg
            elif code in {38, 48} and values[index + 1] == 2:
                color = "#" + "".join(f"{value:02x}" for value in values[index + 2:index + 5])
                if code == 38:
                    self.foreground = color
                else:
                    self.background = color
                index += 4
            index += 1


@pytest.fixture
def styled_terminal(installed_codefab, tmp_path, monkeypatch):
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr(vt, "Screen", ColorScreen)
    with vt.Console(installed_codefab, tmp_path) as terminal:
        yield terminal


def test_palette_fills_the_viewport_and_restores_terminal_defaults(styled_terminal):
    terminal = styled_terminal
    assert all(background == "#161b22" for row in terminal.screen.colors for _, background in row)
    assert terminal.screen.foreground == "#e6edf3"
    assert "Previous shell output" in [line.rstrip() for line in terminal.screen.scrollback]
    assert "Previous footer below cursor" in [line.rstrip()
                                              for line in terminal.screen.scrollback]

    assert "Bottom shell row" in [line.rstrip() for line in terminal.screen.scrollback]

    terminal.send(b"/help" + vt.ENTER)
    terminal.wait_for_described("/model", "/quit")
    terminal.wait_for_input(vt.PROMPT)
    assert all(background == "#161b22" for row in terminal.screen.colors for _, background in row)
    terminal.quit()
    terminal.settle()

    assert terminal.screen.foreground == terminal.screen.default_fg
    assert terminal.screen.background == terminal.screen.default_bg
    assert all(background == terminal.screen.default_bg
               for row in terminal.screen.colors for _, background in row)
    assert terminal.screen.cursor_visible
    assert any("/model" in line for line in terminal.screen.scrollback)
    assert b"\x1b]10;" not in terminal.output and b"\x1b]11;" not in terminal.output


def test_resize_preserves_input_and_transcript_with_a_fully_painted_viewport(styled_terminal):
    terminal = styled_terminal
    assert any(foreground == "#06b6d4" for row in terminal.screen.colors for foreground, _ in row)
    assert any(foreground == "#9da7b3" for row in terminal.screen.colors for foreground, _ in row)
    terminal.send(b"draft input")
    terminal.wait_for_input(vt.PROMPT + " draft input")

    for columns in (60, 120):
        terminal.resize(columns)
        terminal.wait_for_input(vt.PROMPT + " draft input")
        assert all(background == "#161b22"
                   for row in terminal.screen.colors for _, background in row)
    assert any("Codefab" in line for line in terminal.screen.scrollback)
    terminal.send(b"\x03")
    terminal.wait_for_input(vt.PROMPT)
    terminal.quit()


def test_eof_restores_default_viewport_and_cursor(styled_terminal):
    terminal = styled_terminal
    terminal.send(b"\x04")
    terminal.wait(lambda: terminal.process.poll() is not None, "exit on EOF")
    terminal.settle()

    assert terminal.process.returncode == 0
    assert terminal.screen.background == terminal.screen.default_bg
    assert terminal.screen.foreground == terminal.screen.default_fg
    assert terminal.screen.cursor_visible
    assert all(background == terminal.screen.default_bg
               for row in terminal.screen.colors for _, background in row)


class PlainConsole(vt.Console):
    def wait_for_input(self, expected):
        self.wait(lambda: any(line.strip() == expected for line in self.screen.lines()),
                  f"visible prompt {expected!r}")


@pytest.mark.parametrize("environment", [
    {"TERM": "dumb"}, {"TERM": "unknown"}, {"TERM": "dumb", "NO_COLOR": "1"},
    {"TERM": "dumb", "PROMPT_TOOLKIT_COLOR_DEPTH": "DEPTH_1_BIT"},
])
def test_plain_terminals_keep_default_colors_without_escape_sequences(installed_codefab, tmp_path,
                                                                      monkeypatch, environment):
    monkeypatch.setattr(vt, "Screen", ColorScreen)
    with PlainConsole(installed_codefab, tmp_path, environment) as terminal:
        terminal.quit()
        terminal.settle()
        assert b"\x1b" not in terminal.output
        assert all(background == terminal.screen.default_bg
                   for row in terminal.screen.colors for _, background in row)


@pytest.mark.parametrize("environment", [{"COLORTERM": "truecolor"}, {"NO_COLOR": "1"},
                                          {"TERM": "dumb"}])
def test_narrow_terminal_shows_the_compact_wordmark(installed_codefab, tmp_path, monkeypatch,
                                                    environment):
    monkeypatch.setattr(vt, "COLUMNS", 20)
    with PlainConsole(installed_codefab, tmp_path, environment) as terminal:
        assert "Codefab" in terminal.screen.lines()
        assert not any("/ CF /|" in line for line in terminal.screen.lines())
        terminal.quit()


def test_terminal_output_failure_still_restores_colors_and_cursor(tmp_path):
    driver = tmp_path / "faulty-console.py"
    driver.write_text(f"""import sys
sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})
from orchestrator.__main__ import codefab_main

class FailingOutput:
    encoding = "utf-8"
    failed = False

    def fileno(self):
        return sys.__stdout__.fileno()

    def isatty(self):
        return True

    def write(self, text):
        if not self.failed and "Codefab" in text:
            self.failed = True
            raise OSError("simulated terminal output failure")
        return sys.__stdout__.write(text)

    def flush(self):
        sys.__stdout__.flush()

sys.stdout = FailingOutput()
try:
    codefab_main([])
except OSError:
    sys.exit(3)
""")
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", vt.ROWS, vt.COLUMNS, 0, 0))
    screen = ColorScreen(lambda data: os.write(master, data))
    try:
        with subprocess.Popen([sys.executable, str(driver)], stdin=slave, stdout=slave,
                              stderr=slave, cwd=tmp_path, env=os.environ | {
                                  "TERM": "xterm-256color", "COLORTERM": "truecolor"}) as process:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if select.select([master], [], [], 0.05)[0]:
                    data = os.read(master, 65536)
                    screen.feed(data)
                elif process.poll() is not None:
                    break
            assert process.wait(timeout=2) == 3
    finally:
        os.close(master)
        os.close(slave)

    assert screen.background == screen.default_bg
    assert screen.foreground == screen.default_fg
    assert screen.cursor_visible
    assert all(background == screen.default_bg for row in screen.colors for _, background in row)


@pytest.mark.parametrize("environment", [
    {"NO_COLOR": "1"}, {"NO_COLOR": ""}, {"PROMPT_TOOLKIT_COLOR_DEPTH": "DEPTH_1_BIT"},
    {"TERM": "vt100"}, {"TERM": "linux"},
])
def test_unstyled_terminal_retains_cursor_editing_and_history(installed_codefab, tmp_path,
                                                                monkeypatch, environment):
    monkeypatch.setattr(vt, "Screen", ColorScreen)
    with vt.Console(installed_codefab, tmp_path, environment) as terminal:
        terminal.send(b"ac" + b"\x1b[D" + b"b")
        terminal.wait_for_input(vt.PROMPT + " abc")
        terminal.send(vt.ENTER)
        terminal.wait_for_input(vt.PROMPT)
        terminal.send(vt.UP)
        terminal.wait_for_input(vt.PROMPT + " abc")
        assert all(background == terminal.screen.default_bg
                   for row in terminal.screen.colors for _, background in row)
        terminal.send(b"\x03")
        terminal.wait_for_input(vt.PROMPT)
        terminal.quit()
        terminal.settle()
        assert b"\x1b[2J" not in terminal.output


@pytest.mark.parametrize("environment, columns, themed, logo", [
    ({"COLORTERM": "truecolor"}, 100, True, PIXEL_LOGO_MARKS),
    ({"COLORTERM": "truecolor"}, 20, True, ("Codefab",)),
    ({"COLORTERM": "truecolor"}, 72, True, PIXEL_LOGO_MARKS),
    ({"COLORTERM": "truecolor"}, 71, True, ("Codefab",)),
    ({"COLORTERM": "truecolor", "PYTHONIOENCODING": "ascii"}, 100, True, ("Codefab",)),
    ({"NO_COLOR": "1"}, 100, False, ("Codefab",)),
    ({"NO_COLOR": ""}, 100, False, ("Codefab",)),
    ({"TERM": "unknown"}, 20, False, ("Codefab",)),
    ({"TERM": "vt100"}, 100, False, ("Codefab",)),
    ({"PROMPT_TOOLKIT_COLOR_DEPTH": "DEPTH_1_BIT"}, 100, False, ("Codefab",)),
])
def test_public_entrypoint_uses_and_restores_the_real_terminal(monkeypatch, environment, columns,
                                                              themed, logo):
    from orchestrator.__main__ import codefab_main

    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", vt.ROWS, columns, 0, 0))
    monkeypatch.setattr(vt, "COLUMNS", columns)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("PROMPT_TOOLKIT_COLOR_DEPTH", raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    screen = ColorScreen(lambda data: os.write(master, data))
    stopped, errors, phases = threading.Event(), [], []

    def observe():
        deadline, resized, saved_rows = time.monotonic() + 10, False, None
        try:
            while not stopped.is_set():
                assert time.monotonic() < deadline, "the public console did not finish"
                if select.select([master], [], [], 0.05)[0]:
                    screen.feed(os.read(master, 65536))
                prompt = any(line.strip() == vt.PROMPT for line in screen.lines())
                if prompt and not phases:
                    phases.append("prompt")
                    shown = ["".join(row).rstrip() for row in screen.cells]
                    assert all(line in shown for line in logo)
                    assert not any("+----+" in line or "/ CF /|" in line for line in shown)
                    assert sum("Codefab" in line for line in shown) == 1
                    assert ("Type /help for the commands, /quit to exit."
                            in "".join(line.rstrip() for line in shown))
                    if logo == PIXEL_LOGO_MARKS:
                        assert shown[12] == "Codefab. Type /help for the commands, /quit to exit."
                    expected = "#161b22" if themed else screen.default_bg
                    assert all(background == expected
                               for row in screen.colors for _, background in row)
                    if themed:
                        assert shown[0] == ("" if logo == PIXEL_LOGO_MARKS else "Codefab")
                        assert any(foreground == "#06b6d4"
                                   for row in screen.colors for foreground, _ in row)
                        assert any(foreground == "#9da7b3"
                                   for row in screen.colors for foreground, _ in row)
                        fcntl.ioctl(slave, termios.TIOCSWINSZ,
                                    struct.pack("HHHH", vt.ROWS, columns + 20, 0, 0))
                        screen.resize(columns + 20)
                        os.kill(os.getpid(), signal.SIGWINCH)
                        resized = True
                    else:
                        os.write(master, b"/quit\r")
                        phases.append("quit")
                if (resized and screen.input_line() == vt.PROMPT and
                        all(background == "#161b22"
                            for row in screen.colors for _, background in row)):
                    saved_rows = len(screen.scrollback)
                    os.write(master, b"draft")
                    phases.append("editing")
                    resized = False
                if phases[-1:] == ["editing"] and screen.input_line() == vt.PROMPT + " draft":
                    assert len(screen.scrollback) == saved_rows
                    os.write(master, b"\x15/quit\r")
                    phases.append("quit")
        except BaseException as exc:
            errors.append(exc)
            os.write(master, b"\x15/quit\r")
            while not stopped.is_set():
                if select.select([master], [], [], 0.05)[0]:
                    screen.feed(os.read(master, 65536))

    peer = threading.Thread(target=observe)
    input_stream = os.fdopen(os.dup(slave), "r")
    output_stream = os.fdopen(os.dup(slave), "w", buffering=1,
                              encoding=environment.get("PYTHONIOENCODING", "utf-8"))
    terminal_input = create_input(input_stream)
    try:
        monkeypatch.setattr(sys, "stdin", input_stream)
        monkeypatch.setattr(sys, "stdout", output_stream)
        with create_app_session(input=terminal_input, output=create_output(output_stream)):
            peer.start()
            try:
                assert codefab_main([]) == 0
            finally:
                stopped.set()
                peer.join(timeout=2)
        while select.select([master], [], [], 0.05)[0]:
            screen.feed(os.read(master, 65536))
        assert not peer.is_alive()
        if errors:
            raise errors[0]
        assert phases == (["prompt", "editing", "quit"] if themed else ["prompt", "quit"])
        assert screen.background == screen.default_bg
        assert screen.foreground == screen.default_fg
        assert all(background == screen.default_bg
                   for row in screen.colors for _, background in row)
        assert not screen.discarded
        if themed:
            assert (screen.row, screen.column) == (0, 0)
            assert any("Codefab" in line for line in screen.scrollback)
            assert "Bottom shell row" in [line.rstrip() for line in screen.scrollback]
    finally:
        terminal_input.close()
        input_stream.close()
        output_stream.close()
        os.close(master)
        os.close(slave)


def test_completion_menu_uses_the_palette_and_a_readable_selected_row(styled_terminal):
    terminal = styled_terminal
    terminal.send(b"/")
    terminal.wait_for_described("/help", "/start")
    terminal.send(vt.DOWN)
    terminal.wait_for_input(vt.PROMPT + " /help")

    backgrounds = {background for row in terminal.screen.colors for _, background in row}
    assert backgrounds <= {"#161b22", "#06b6d4"}
    assert any((foreground, background) == ("#161b22", "#06b6d4")
               for row in terminal.screen.colors for foreground, background in row)
    terminal.send(vt.ESCAPE)
    terminal.wait_for_input(vt.PROMPT)
    terminal.quit()
