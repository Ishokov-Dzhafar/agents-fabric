"""EC-07, EC-14: a row chosen from the list opens the card of its thread.

`/threads` and `/history` number their rows, `/status N` opens the card of row N and selects the
thread, `/status` shows the selected card again, `/back` returns to the list. A card field is one
line `Label: value`; every action the thread allows now is a line starting with its command.
Runs are made by the command line on fake ports; the card is read through the console itself.
"""
import re
import time
from datetime import UTC, datetime

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from test_codefab_history import choice, command, listed, project_dir, session, started
from test_equivalent_mutants import Ports, claim
from test_orchestrator_graph import FakePorts, asks

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from application.graph import BASE_CHOICES
from infrastructure import bootstrap, interactive
from orchestrator.__main__ import main


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


@pytest.fixture
def local_time_utc_plus_3(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setenv("TZ", "XXX-03")  # POSIX form: three hours ahead of UTC, no tzdata needed
        time.tzset()
        yield
    time.tzset()


def row(output, thread):
    """The number of the thread's row in a list."""
    numbers = re.findall(rf"^\s*(\d+)\W+{thread[:8]}", output, re.MULTILINE)
    assert len(numbers) == 1, f"expected one numbered row for {thread}; output:\n{output}"
    return numbers[0]


def card(capsys, thread):
    """The card of the thread, chosen by its row in `/threads`."""
    [threads] = session(capsys, "/threads")
    # the list and the choice are typed into one console: the numbers are those of that list
    _, shown = session(capsys, "/threads", f"/status {row(threads, thread)}")
    return shown


def field(output, label):
    found = re.findall(rf"^\s*{label}:[ \t]*(.*?)\s*$", output, re.MULTILINE)
    assert len(found) == 1, f"expected one `{label}:` line; output:\n{output}"
    return found[0]


def actions(output):
    """The actions offered, as (command, word) pairs."""
    return {tuple([*line.split(), ""][:2]) for line in output.splitlines()
            if re.match(r"\s*/(resume|retry)\b", line)}


RESUME_GATE = {("/resume", "accept"), ("/resume", "rework")}


def test_the_card_of_the_chosen_row_shows_the_whole_run_and_its_current_actions(
        tmp_path, capsys, monkeypatch, local_time_utc_plus_3):
    monkeypatch.setattr(bootstrap, "now", lambda: datetime(2026, 3, 4, 12, 34, tzinfo=UTC))
    project = project_dir(tmp_path / "one")
    request = "sort invoices\nby due date \x1b]0;owned\x07 " + "and totals " * 12 + "tail"
    wanted = started(capsys, project, "short", request)
    other = started(capsys, project, "other", "export totals")

    shown = card(capsys, wanted)

    assert field(shown, "Thread") == wanted
    assert field(shown, "Project") == str(project)
    assert field(shown, "Feature") == "short"
    assert field(shown, "Request") == request.replace("\n", r"\n").replace(
        "\x1b", r"\x1b").replace("\x07", r"\x07")
    assert "\x1b" not in shown and "\x07" not in shown
    assert "waiting" in field(shown, "Status")
    assert "spec" in field(shown, "Stage")
    assert "2026-03-04 15:34" in field(shown, "Updated")
    assert field(shown, "Task") == "none"
    assert field(shown, "PR") == "none"
    assert actions(shown) == RESUME_GATE, shown
    assert other not in shown and "export totals" not in shown


def test_status_keeps_the_selected_thread_and_reads_its_state_again(tmp_path, capsys):
    ports = FakePorts()
    thread = started(capsys, project_dir(tmp_path / "one"))
    [threads] = session(capsys, "/threads")

    unselected, _, first = session(capsys, "/status", "/threads",
                                   f"/status {row(threads, thread)}")
    command(capsys, "resume", thread, "accept", ports=ports)  # from gate spec to gate tasks
    _, _, again = session(capsys, "/threads", f"/status {row(threads, thread)}", "/status")

    assert "/threads" in unselected and thread not in unselected, unselected
    assert field(first, "Stage").endswith("spec"), first
    assert field(again, "Thread") == thread
    assert field(again, "Stage").endswith("tasks"), again


def test_the_card_at_the_merge_gate_shows_the_task_and_the_pull_request(tmp_path, capsys):
    ports = FakePorts()
    out = command(capsys, "start", str(project_dir(tmp_path / "one")), "short", "sort invoices",
                  ports=ports)
    for _ in range(20):
        if out["interrupt"]["gate"] == "merge":
            break
        out = command(capsys, "resume", out["thread"], "accept", ports=ports)

    shown = card(capsys, out["thread"])

    assert "merge" in field(shown, "Stage")
    assert "001" in field(shown, "Task")
    assert field(shown, "PR") == "https://github.com/x/y/pull/001"
    assert actions(shown) == RESUME_GATE, shown


def test_questions_and_fixed_choices_show_their_answer_forms(tmp_path, capsys):
    asking = command(capsys, "start", str(project_dir(tmp_path / "one")), "short", "sort",
                     ports=FakePorts(agents={("po", "spec"): [asks("Which currency?")]}))
    off_branch = command(capsys, "start", str(project_dir(tmp_path / "two")), "short", "sort",
                         ports=FakePorts(branch="dev"))

    questions = card(capsys, asking["thread"])
    base = card(capsys, off_branch["thread"])

    assert "Which currency?" in questions
    assert actions(questions) == {("/resume", "answer")}, questions
    assert actions(base) == {("/resume", "answer")}, base
    for answer in BASE_CHOICES:
        assert re.search(rf"^\s*/resume answer {answer}\b", base, re.MULTILINE), base


def test_the_mutant_gate_shows_the_claimed_ids_and_the_decisions(tmp_path, capsys):
    ports = Ports(agents={("qa", "mutation"): [claim("m_1", "m_2")]}, mutation=[0.5, 0.9])
    out = command(capsys, "start", str(project_dir(tmp_path / "one")), "short", "sort",
                  ports=ports)
    for _ in range(40):
        if out["interrupt"]["gate"] == "equivalent":
            break
        out = command(capsys, "resume", out["thread"], "accept", ports=ports)

    shown = card(capsys, out["thread"])

    for name in ("m_1", "m_2"):
        assert f"{name}: only changes a log message" in shown, shown
    assert actions(shown) == {("/resume", "accept"), ("/resume", "reject")}, shown


@pytest.mark.parametrize("scripts, status, stage", [
    ({"po_changed": [["app.py"]]}, "escalated", "snapshot_po_spec"),
    ({"agents": {("po", "spec"): [AgentError("limit", category=ErrorCategory.LIMIT)]}},
     "waiting_provider", "po_spec"),
])
def test_a_stopped_run_shows_the_stage_it_resumes_at(tmp_path, capsys, scripts, status, stage):
    thread = command(capsys, "start", str(project_dir(tmp_path / "one")), "short", "sort",
                     ports=FakePorts(**scripts))["thread"]

    shown = card(capsys, thread)

    assert field(shown, "Status") == status
    assert field(shown, "Stage") == stage
    assert actions(shown) == {("/retry", "")}, shown


def test_a_failed_step_shows_the_time_of_the_failure_and_offers_retry(
        tmp_path, capsys, monkeypatch, local_time_utc_plus_3):
    now = [datetime(2026, 3, 4, 12, 0, tzinfo=UTC)]
    monkeypatch.setattr(bootstrap, "now", lambda: now[0])
    thread = started(capsys, project_dir(tmp_path / "one"))
    now[0] = datetime(2026, 3, 5, 8, 15, tzinfo=UTC)
    with pytest.raises(RuntimeError, match="boom"):
        main(["resume", thread, "accept"],
             ports=FakePorts(agents={("po", "tasks"): [RuntimeError("boom")]}))
    capsys.readouterr()

    shown = card(capsys, thread)

    assert "2026-03-05 11:15" in field(shown, "Updated")
    assert field(shown, "Stage") == "po_tasks"
    assert actions(shown) == {("/retry", "")}, shown


def saved_finished(thread, project, **values):
    """A finished run saved directly: older code saved no profile and no time."""
    with bootstrap.open_graph(FakePorts()) as graph:
        graph.update_state({"configurable": {"thread_id": thread}},
                           {"project": str(project), "feature": "short", "request": "sort",
                            "status": "done", **values}, as_node="gate_acceptance")
    return thread


def test_unknown_historical_model_and_effort_are_said_and_saved_ones_shown(tmp_path, capsys):
    project = project_dir(tmp_path / "one")
    old = saved_finished("0legacya", project)
    profile = RunProfile("codex", "codex", "e2-v1",
                         roles={role: RoleSettings("test-model", "high")
                                for role in ("po", "qa", "developer", "reviewer")})
    new = saved_finished("1profile", project, profile=profile.to_dict())

    unknown, known = card(capsys, old), card(capsys, new)

    assert field(unknown, "Model") == "unknown"
    assert field(unknown, "Effort") == "unknown"
    assert field(unknown, "Updated") == "unknown"
    assert field(unknown, "Status") == "done"
    assert actions(unknown) == set(), unknown
    assert "test-model" in field(known, "Model")
    assert "high" in field(known, "Effort")


def test_back_from_a_card_returns_to_the_history_with_the_same_filter_and_search(tmp_path,
                                                                                 capsys):
    one, two = project_dir(tmp_path / "one"), project_dir(tmp_path / "two")
    wanted = started(capsys, one, "short", "sort invoices")
    other = started(capsys, one, "short", "export totals")
    elsewhere = started(capsys, two, "short", "sort invoices")
    runs = (wanted, other, elsewhere)
    [projects] = session(capsys, "/projects")
    narrowed = (f"/projects {choice(projects, one)}", "/history invoices")
    _, found = session(capsys, *narrowed)

    *_, shown, back, again = session(capsys, *narrowed, f"/status {row(found, wanted)}",
                                     "/back", "/history")

    assert field(shown, "Thread") == wanted
    assert listed(back, *runs) == listed(again, *runs) == [wanted], back


def forbid_reading_every_checkpoint(monkeypatch):
    real = SqliteSaver.list

    def listed_of_one_thread(self, config, *args, **kwargs):
        assert config is not None, "the checkpoint history of all threads was read"
        return real(self, config, *args, **kwargs)

    monkeypatch.setattr(SqliteSaver, "list", listed_of_one_thread)


def test_the_list_finds_every_thread_without_reading_every_checkpoint(
        tmp_path, capsys, monkeypatch):
    project = project_dir(tmp_path / "one")
    threads = [started(capsys, project), started(capsys, project, "other")]
    forbid_reading_every_checkpoint(monkeypatch)

    [shown] = session(capsys, "/threads")

    for thread in threads:
        row(shown, thread)


def test_the_card_of_one_thread_reads_no_checkpoint_of_another(tmp_path, capsys, monkeypatch):
    project = project_dir(tmp_path / "one")
    started(capsys, project)
    started(capsys, project, "other")
    console = interactive.Console()
    console.show_threads()
    capsys.readouterr()
    real, read = SqliteSaver.get_tuple, []

    def recorded(self, config):
        read.append(config["configurable"]["thread_id"])
        return real(self, config)

    forbid_reading_every_checkpoint(monkeypatch)
    monkeypatch.setattr(SqliteSaver, "get_tuple", recorded)

    console.status("1")

    assert field(capsys.readouterr().out, "Thread") == console.selected
    assert set(read) == {console.selected}
