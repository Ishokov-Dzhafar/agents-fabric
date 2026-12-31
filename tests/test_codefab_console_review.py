"""Review of CF-10 (PR 130): what the console does around an action of `/resume`."""
import sys
from pathlib import Path

import pytest
from test_codefab_history import command, project_dir, started
from test_codefab_resume import SELECT, console, gate
from test_codefab_terminal import ENTER, PROMPT, Console
from test_codefab_thread_card import RESUME_GATE, actions, card, field
from test_orchestrator_graph import FakePorts, reply

from infrastructure import bootstrap, run_control

# The real console in its own process, on fake ports; its first agent call waits for `go`.
DRIVER = """#!{python}
import sys, time
from pathlib import Path
sys.path[:0] = [{root!r}, {tests!r}]
from test_orchestrator_graph import FakePorts
from infrastructure import bootstrap
from infrastructure.llm import config
import orchestrator.__main__ as entry

class Slow(FakePorts):
    def run_agent(self, role, stage, context):
        Path({busy!r}).touch()
        deadline = time.monotonic() + 20
        while not Path({go!r}).exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        return super().run_agent(role, stage, context)

bootstrap.local_ports = lambda *args, **kwargs: Slow()
bootstrap.check_cli_admission = lambda *args, **kwargs: None
config.check_cli_model = bootstrap.check_cli_model = lambda *args, **kwargs: None
entry.WORKER = [sys.executable, str(Path(__file__).resolve())]  # the worker is this file too
sys.exit(entry.main(sys.argv[1:]) if sys.argv[1:] else entry.codefab_main([]))
"""


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


def test_input_typed_while_an_action_runs_is_not_executed_at_the_next_gate(tmp_path, capsys):
    thread = started(capsys, project_dir(tmp_path / "one"))
    tests = Path(__file__).resolve().parent
    busy, go, driver = tmp_path / "busy", tmp_path / "go", tmp_path / "codefab"
    driver.write_text(DRIVER.format(python=sys.executable, root=str(tests.parent),
                                    tests=str(tests), busy=str(busy), go=str(go)))
    driver.chmod(0o700)

    with Console(driver, tmp_path) as terminal:
        def cards():
            return sum(line.startswith("Stage:") for line in terminal.screen.lines())

        def type_line(line):
            terminal.send(line)
            terminal.wait_for_input(f"{PROMPT} {line.decode()}")
            terminal.send(ENTER)

        def card_then_prompt(count):
            terminal.wait(lambda: cards() == count and terminal.screen.input_line() == PROMPT,
                          f"card number {count}, then an empty prompt", timeout=15)

        type_line(b"/threads")
        terminal.wait(lambda: any(thread[:8] in line for line in terminal.screen.lines())
                      and terminal.screen.input_line() == PROMPT, "the list, then a prompt")
        type_line(b"/status 1")
        card_then_prompt(1)
        type_line(b"/resume accept")
        terminal.wait(busy.exists, "the action running", timeout=15)
        terminal.send(b"/resume accept" + ENTER)  # before the card of the next gate exists
        terminal.wait(lambda: any("still executing" in line for line in terminal.screen.lines()),
                      "a refusal of the typed line")
        go.touch()
        terminal.wait(lambda: cards() >= 2, "the card of the next gate", timeout=15)
        terminal.settle()
        terminal.wait(lambda: terminal.screen.input_line() == PROMPT, "an empty prompt")
        terminal.quit()

    assert gate(capsys, thread) == "tasks", "\n".join(terminal.screen.lines()).rstrip()


def test_the_card_at_the_push_gate_shows_the_branch_and_the_summary_escaped(tmp_path, capsys):
    summary = "rounds to cents\x1b]0;owned\x07\n/retry"
    ports = FakePorts(agents={("reviewer", "review"): [
        reply("reviewer", "review", summary=summary)]})
    out = command(capsys, "start", str(project_dir(tmp_path / "one")), "short", "sort",
                  ports=ports)
    for _ in range(20):
        if out["interrupt"]["gate"] == "push":
            break
        out = command(capsys, "resume", out["thread"], "accept", ports=ports)
    assert out["interrupt"]["gate"] == "push"

    shown = card(capsys, out["thread"])

    assert field(shown, "Branch") == out["interrupt"]["branch"]
    assert "rounds to cents" in shown, shown
    assert "\x1b" not in shown and "\x07" not in shown
    assert r"\x1b" in shown or r"\u001b" in shown, shown
    assert actions(shown) == RESUME_GATE, shown


def test_the_card_of_a_gate_with_checked_paths_shows_them_escaped(tmp_path, capsys):
    ports = FakePorts(changed=[["tests/test_rounding\x1b[2J.py"]])
    out = command(capsys, "start", str(project_dir(tmp_path / "one")), "short", "sort",
                  ports=ports)
    for _ in range(20):
        if out["interrupt"]["gate"] == "tests":
            break
        out = command(capsys, "resume", out["thread"], "accept", ports=ports)
    assert out["interrupt"]["paths"] == ["tests/test_rounding\x1b[2J.py"]

    shown = card(capsys, out["thread"])

    assert "tests/test_rounding" in shown, shown
    assert "\x1b" not in shown
    assert actions(shown) == RESUME_GATE, shown


def test_a_second_ctrl_c_while_the_card_is_read_again_keeps_the_console(tmp_path, capsys,
                                                                        monkeypatch):
    started(capsys, project_dir(tmp_path / "one"))
    ports, read, pressed = FakePorts(), bootstrap.saved_states, []

    def second_ctrl_c():
        pressed.append(True)
        monkeypatch.setattr(bootstrap, "saved_states", read)
        raise KeyboardInterrupt

    def first_ctrl_c(*args, **kwargs):
        monkeypatch.setattr(bootstrap, "saved_states", second_ctrl_c)
        raise KeyboardInterrupt

    ports.run_agent = first_ctrl_c

    try:
        *_, help_text = console(capsys, monkeypatch, ports, *SELECT, "/resume accept", "/help")
    except KeyboardInterrupt:  # caught: pytest would end the whole session on it
        pytest.fail("the second Ctrl+C closed the console")

    assert pressed, "the card was not read again"
    assert "/quit" in help_text


def test_the_note_of_an_interrupt_does_not_deny_that_a_test_container_runs(tmp_path, capsys,
                                                                           monkeypatch):
    started(capsys, project_dir(tmp_path / "one"))
    ports = FakePorts()

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    ports.run_agent = interrupted

    *_, stopped = console(capsys, monkeypatch, ports, *SELECT, "/resume accept")

    assert "Interrupted" in stopped, stopped
    assert "nothing runs in the background" not in stopped, stopped
    assert "container" in stopped.lower(), stopped


def logged_errors(logs_dir):
    return "".join(path.read_text() for path in logs_dir.rglob("errors.log"))


def broken_activity(*args):
    raise RuntimeError("secret-detail")


def test_an_unexpected_error_is_logged_and_not_called_a_damaged_run(tmp_path, capsys,
                                                                    monkeypatch, logs_dir):
    started(capsys, project_dir(tmp_path / "one"))

    def arm():
        monkeypatch.setattr(run_control, "activity", broken_activity)

    *_, shown, help_text = console(
        capsys, monkeypatch, FakePorts(), "/threads", arm, "/status 1", "/help")

    assert "damaged" not in shown, shown
    assert "log" in shown.lower(), shown
    assert "unhandled_error" in logged_errors(logs_dir)
    assert "secret-detail" not in shown + logged_errors(logs_dir)
    assert "/quit" in help_text


def test_an_error_after_an_applied_action_does_not_say_the_action_failed(tmp_path, capsys,
                                                                         monkeypatch, logs_dir):
    thread = started(capsys, project_dir(tmp_path / "one"))

    def arm():
        monkeypatch.setattr(run_control, "activity", broken_activity)

    *_, shown = console(capsys, monkeypatch, FakePorts(), *SELECT, arm, "/resume accept")

    assert gate(capsys, thread) == "tasks", "the action was applied"
    assert "/resume failed" not in shown and "damaged" not in shown, shown
    assert "log" in shown.lower(), shown
    assert "unhandled_error" in logged_errors(logs_dir)


def test_a_pasted_second_line_does_not_approve_the_gate_it_has_not_shown(tmp_path, capsys):
    thread = started(capsys, project_dir(tmp_path / "one"))
    tests = Path(__file__).resolve().parent
    go, driver = tmp_path / "go", tmp_path / "codefab"
    go.touch()  # the agent does not wait here
    driver.write_text(DRIVER.format(python=sys.executable, root=str(tests.parent),
                                    tests=str(tests), busy=str(tmp_path / "busy"), go=str(go)))
    driver.chmod(0o700)

    with Console(driver, tmp_path) as terminal:
        def prompt_after(what, condition):
            terminal.wait(lambda: condition() and terminal.screen.input_line() == PROMPT,
                          f"{what}, then an empty prompt", timeout=15)

        def cards():
            return sum(line.startswith("Stage:") for line in terminal.screen.lines())

        terminal.send(b"/threads" + ENTER)
        prompt_after("the list", lambda: any(thread[:8] in line for line
                                             in terminal.screen.lines()))
        terminal.send(b"/status 1" + ENTER)
        prompt_after("the card", lambda: cards() == 1)
        terminal.send((b"/resume accept" + ENTER) * 2)  # one write, as a paste arrives
        prompt_after("the card of the next gate", lambda: cards() >= 2)
        terminal.settle()
        terminal.quit()

    assert gate(capsys, thread) == "tasks", "\n".join(terminal.screen.lines()).rstrip()
