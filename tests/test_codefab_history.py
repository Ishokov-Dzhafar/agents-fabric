"""EC-03, EC-04, EC-14: `/threads` in the console lists the saved runs, one line per thread.

Runs are made by the command line on fake ports; the list is read through the console itself.
"""
import builtins
import io
import json
import re
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from test_orchestrator_graph import FakePorts, reply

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


# CF-08: /projects chooses the project filter of this console, /history applies it with a search.


def session(capsys, *commands):
    """What each command printed, all of them typed into one console."""
    mark = "/mark"  # not a command: the console says so, which separates the outputs
    with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
        pipe.send_text("".join(f"{line}\r{mark}\r" for line in commands) + "/quit\r")
        assert run_console() == 0
    return capsys.readouterr().out.split(f"{mark} is unavailable\n")[:len(commands)]


def choice(projects_output, entry):
    """The number /projects offers for a project path or for `All projects`."""
    row = re.compile(rf"^\s*(\d+)\s+{re.escape(str(entry))}(\s|$)", re.MULTILINE)
    numbers = [match[1] for match in row.finditer(projects_output)]
    assert len(numbers) == 1, f"expected one choice for {entry}; output:\n{projects_output}"
    return numbers[0]


def listed(output, *threads):
    """Which of the threads the list shows, in its order."""
    return [thread for line in output.splitlines() for thread in threads if thread in line]


def started(capsys, project, feature="short", request="sort invoices"):
    spec = reply("po", "spec", spec_path=f"docs/factory/{feature}/spec.md")
    ports = FakePorts(agents={("po", "spec"): [spec]})
    return command(capsys, "start", str(project), feature, request, ports=ports)["thread"]


def test_a_chosen_project_filters_the_history_until_all_projects(tmp_path, capsys):
    one, two = project_dir(tmp_path / "one"), project_dir(tmp_path / "two")
    first, second = started(capsys, one), started(capsys, two)
    third = started(capsys, two)

    [projects] = session(capsys, "/projects")
    chosen = choice(projects, two)  # listed once, though it has two runs
    choice(projects, one)
    _, filtered, _, unfiltered = session(
        capsys, f"/projects {chosen}", "/history",
        f"/projects {choice(projects, 'All projects')}", "/history")

    assert sorted(listed(filtered, first, second, third)) == sorted([second, third]), filtered
    assert sorted(listed(unfiltered, first, second, third)) == sorted([first, second, third])


def test_search_by_feature_or_request_combines_with_the_project_filter(tmp_path, capsys):
    one, two = project_dir(tmp_path / "one"), project_dir(tmp_path / "two")
    by_feature = started(capsys, one, "invoices", "sort rows")
    by_request = started(capsys, one, "short", "export Invoices")
    other = started(capsys, one, "short", "export totals")
    elsewhere = started(capsys, two, "invoices", "sort invoices")
    runs = (by_feature, by_request, other, elsewhere)
    [projects] = session(capsys, "/projects")

    _, found, cleared = session(capsys, f"/projects {choice(projects, one)}",
                                "/history invoices", "/history --clear")

    assert sorted(listed(found, *runs)) == sorted([by_feature, by_request]), found
    assert sorted(listed(cleared, *runs)) == sorted([by_feature, by_request, other]), cleared


def test_history_shows_the_latest_change_first(tmp_path, capsys, monkeypatch):
    start_of_day = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    now = [start_of_day]
    monkeypatch.setattr(bootstrap, "now", lambda: now[0])
    project = project_dir(tmp_path / "one")
    oldest, middle, latest = sorted(started(capsys, project) for _ in range(3))

    for minute, thread in enumerate((oldest, middle, latest), 1):  # against the order of IDs
        now[0] = start_of_day + timedelta(minutes=minute)
        command(capsys, "resume", thread, "accept", ports=FakePorts())
    [output] = session(capsys, "/history")

    assert listed(output, oldest, middle, latest) == [latest, middle, oldest], output


def test_history_orders_equal_times_by_id_and_puts_unknown_times_last(tmp_path, capsys,
                                                                      monkeypatch):
    monkeypatch.setattr(bootstrap, "now", lambda: datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    project = project_dir(tmp_path / "one")
    timed = sorted(started(capsys, project) for _ in range(3))
    unknown = ["0legacya", "0legacyb"]  # before every other ID
    with bootstrap.open_graph(FakePorts()) as graph:  # as older code saved them: no time
        for thread in reversed(unknown):
            graph.update_state({"configurable": {"thread_id": thread}},
                               {"project": str(project), "feature": "short",
                                "request": "sort invoices", "status": "done"},
                               as_node="gate_acceptance")

    [output] = session(capsys, "/history")

    assert listed(output, *timed, *unknown) == timed + unknown, output


def test_filter_and_search_last_while_the_console_is_open_and_explain_no_result(tmp_path,
                                                                               capsys):
    one, two = project_dir(tmp_path / "one"), project_dir(tmp_path / "two")
    wanted = started(capsys, one, "short", "sort invoices")
    other = started(capsys, one, "short", "export totals")
    elsewhere = started(capsys, two, "short", "sort invoices")
    runs = (wanted, other, elsewhere)
    [projects] = session(capsys, "/projects")

    _, first, _, again, nothing = session(
        capsys, f"/projects {choice(projects, one)}", "/history invoices", "/help", "/history",
        "/history payroll")
    [new_console] = session(capsys, "/history")

    assert listed(first, *runs) == listed(again, *runs) == [wanted], again
    assert listed(nothing, *runs) == [], nothing
    assert str(one) in nothing and "payroll" in nothing, nothing
    assert sorted(listed(new_console, *runs)) == sorted(runs), new_console
