"""EC-03, EC-04, EC-14: `/threads` in the console lists the saved runs, one line per thread.

Runs are made by the command line on fake ports; the list is read through the console itself.
"""
import builtins
import io
import json
import re
import shutil
from pathlib import Path

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from test_orchestrator_graph import FakePorts

from infrastructure import bootstrap
from infrastructure.interactive import run_console
from orchestrator.__main__ import main


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


def command(capsys, *argv, ports):
    assert main(list(argv), ports=ports) == 0
    return json.loads(capsys.readouterr().out)


def project_dir(parent):
    """A project directory; all of them share the name `app`."""
    path = parent / "app"
    path.mkdir(parents=True)
    return path.resolve()


def threads_output(capsys):
    with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
        pipe.send_text("/threads\r/quit\r")
        assert run_console() == 0
    return capsys.readouterr().out


def details(output, thread, project, feature, request):
    """What the only line of the thread says besides its ID, project, feature and request."""
    lines = [line for line in output.splitlines() if thread[:8] in line]
    assert len(lines) == 1, f"expected one line for thread {thread}; output:\n{output}"
    rest = lines[0]
    for value in (str(project), feature, request, thread, thread[:8]):
        assert value in lines[0], f"{value!r} is missing from: {lines[0]}"
        rest = rest.replace(value, " ")
    return rest


def saved_checkpoints():
    with bootstrap.checkpoints() as saver:
        return [(saved.config, saved.checkpoint) for saved in saver.list(None)]


def test_threads_shows_only_the_latest_state_of_a_thread(tmp_path, capsys):
    project, ports = project_dir(tmp_path / "one"), FakePorts()
    thread = command(capsys, "start", str(project), "short", "sort invoices", ports=ports)["thread"]
    command(capsys, "resume", thread, "accept", ports=ports)  # from gate spec to gate tasks

    rest = details(threads_output(capsys), thread, project, "short", "sort invoices")

    assert re.search(r"\btasks\b", rest), rest
    assert not re.search(r"\bspec\b", rest), rest


def test_threads_keeps_finished_runs_and_missing_project_directories(tmp_path, capsys):
    kept, gone = project_dir(tmp_path / "one"), project_dir(tmp_path / "two")
    ports = FakePorts()
    out = command(capsys, "start", str(kept), "short", "sort invoices", ports=ports)
    finished = out["thread"]
    for _ in range(20):
        if out["status"] == "done":
            break
        out = command(capsys, "resume", finished, "accept", ports=ports)
    assert out["status"] == "done"
    waiting = command(capsys, "start", str(gone), "short", "export totals",
                      ports=FakePorts())["thread"]
    shutil.rmtree(gone)

    output = threads_output(capsys)

    done = details(output, finished, kept, "short", "sort invoices")
    missing = details(output, waiting, gone, "short", "export totals")
    assert re.search(r"\bdone\b", done), done
    assert "unavailable" not in done, done
    assert re.search(r"\bspec\b", missing), missing
    assert "unavailable" in missing, missing


def test_threads_only_reads_the_saved_history(tmp_path, capsys, monkeypatch):
    project = project_dir(tmp_path / "one")
    (project / "AGENTS.md").write_text("rules\n")
    thread = command(capsys, "start", str(project), "short", "sort invoices",
                     ports=FakePorts())["thread"]
    before = saved_checkpoints()
    touched = []

    def no_adapter(*args, **kwargs):
        touched.append("adapter")
        raise AssertionError("listing threads must not build an adapter")

    def guarded(real):
        def opened(file, *args, **kwargs):
            if isinstance(file, (str, Path)) and Path(file).is_relative_to(project):
                touched.append("project file")
                raise AssertionError("listing threads must not read project files")
            return real(file, *args, **kwargs)

        return opened

    with monkeypatch.context() as patch:
        patch.setattr(bootstrap, "local_ports", no_adapter)
        patch.setattr(bootstrap.LocalPorts, "__init__", no_adapter)
        patch.setattr(builtins, "open", guarded(builtins.open))
        patch.setattr(io, "open", guarded(io.open))
        output = threads_output(capsys)

    details(output, thread, project, "short", "sort invoices")
    assert touched == []
    assert saved_checkpoints() == before


def test_threads_escapes_control_characters_and_shortens_long_requests(tmp_path, capsys):
    project = project_dir(tmp_path / "one\x1b[2J")
    request = "sort\n\x1b]0;owned\x07\u202e " + "invoices " * 20 + "tail"
    thread = command(capsys, "start", str(project), "short", request, ports=FakePorts())["thread"]

    output = threads_output(capsys)

    assert not {"\x1b", "\x07", "\u202e"} & set(output)
    [line] = [line for line in output.splitlines() if thread in line]
    assert r"one\x1b[2J" in line
    assert r"sort\n\x1b]0;owned\x07\u202e" in line
    assert "..." in line and "tail" not in line


def test_an_unreadable_store_is_reported_and_the_console_stays_open(tmp_path, capsys):
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs" / "orchestrator.sqlite").write_bytes(b"not a database" * 100)

    with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
        pipe.send_text("/threads\r/help\r/quit\r")
        assert run_console() == 0
    output = capsys.readouterr().out

    assert "Cannot read the saved runs" in output
    assert "/quit" in output  # /help ran after the error
