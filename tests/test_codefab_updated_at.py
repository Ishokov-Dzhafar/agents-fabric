"""EC-05, EC-06: a saved run carries the UTC time of its latest user-visible change.

Runs are made by the command line on fake ports under a controlled clock; the time is read through
the query over the saved runs.
"""
import json
from datetime import UTC, datetime, timedelta

import pytest
from test_orchestrator_graph import FakePorts

from application.agent import AgentError, ErrorCategory
from application.run_history import list_threads
from infrastructure import bootstrap
from orchestrator.__main__ import main

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def at(minutes):
    return T0 + timedelta(minutes=minutes)


class Clock:
    """The time stands still until a test moves it."""

    now = T0

    def __call__(self):
        return self.now


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(bootstrap, "now", clock, raising=False)
    return clock


class TimedPorts(FakePorts):
    """Fake ports on which a named call takes time, and may then fail."""

    def __init__(self, clock, **scripts):
        super().__init__(**scripts)
        self.clock, self.takes_until, self.failures = clock, {}, {}

    def _spend(self, call):
        if call in self.takes_until:
            self.clock.now = self.takes_until[call]
        if call in self.failures:
            raise self.failures[call]

    def run_agent(self, role, stage, context):
        self._spend(f"{role}/{stage}")
        return super().run_agent(role, stage, context)

    def mutation_score(self, project, task):
        self._spend("mutation")
        return super().mutation_score(project, task)


def command(capsys, *argv, ports):
    assert main(list(argv), ports=ports) == 0
    return json.loads(capsys.readouterr().out)


def start(capsys, tmp_path, ports):
    return command(capsys, "start", str(tmp_path), "short", "sort invoices",
                   ports=ports)["thread"]


def summary(thread):
    [found] = [run for run in list_threads(bootstrap.saved_states()) if run.thread == thread]
    return found


def test_a_step_and_the_wait_it_ends_in_are_timed(tmp_path, capsys, clock):
    ports = TimedPorts(clock)
    thread = start(capsys, tmp_path, ports)
    created = summary(thread)

    clock.now = at(5)
    command(capsys, "resume", thread, "accept", ports=ports)

    assert created.updated_at == T0
    assert summary(thread).updated_at == at(5)


def test_the_time_is_saved_with_the_result_of_the_step(tmp_path, capsys, clock):
    ports = TimedPorts(clock)
    ports.takes_until["po/spec"] = at(3)
    thread = start(capsys, tmp_path, ports)

    with bootstrap.open_graph(ports) as graph:
        history = list(graph.get_state_history({"configurable": {"thread_id": thread}}))
    times = [(list_threads({thread: saved})[0].updated_at, "spec_path" in saved.values)
             for saved in history]

    assert {time for time, has_result in times if has_result} == {at(3)}
    assert at(3) not in {time for time, has_result in times if not has_result}


def test_steps_without_a_model_are_timed(tmp_path, capsys, clock):
    ports = TimedPorts(clock, gap=[{"gap": "no mutant covers the change"}])
    ports.takes_until["mutation"] = at(9)
    thread = start(capsys, tmp_path, ports)
    for _ in ("spec", "tasks", "tests"):
        command(capsys, "resume", thread, "accept", ports=ports)

    clock.now = at(5)
    out = command(capsys, "resume", thread, "accept", ports=ports)  # code: commit, then mutation

    assert out["interrupt"]["gate"] == "mutation_gap"
    assert summary(thread).updated_at == at(9)


def test_a_provider_pause_is_timed(tmp_path, capsys, clock):
    ports = TimedPorts(clock)
    thread = start(capsys, tmp_path, ports)
    command(capsys, "resume", thread, "accept", ports=ports)
    ports.takes_until["qa/tests"] = at(7)
    ports.failures["qa/tests"] = AgentError("limit", category=ErrorCategory.LIMIT)

    out = command(capsys, "resume", thread, "accept", ports=ports)

    assert out["status"] == "waiting_provider"
    assert summary(thread).updated_at == at(7)


def test_a_failed_step_is_timed_and_stays_timed_on_reading(tmp_path, capsys, clock):
    ports = TimedPorts(clock)
    thread = start(capsys, tmp_path, ports)
    ports.takes_until["po/tasks"] = at(4)
    ports.failures["po/tasks"] = RuntimeError("boom")

    with pytest.raises(RuntimeError):
        main(["resume", thread, "accept"], ports=ports)
    capsys.readouterr()
    clock.now = at(60)

    assert summary(thread).updated_at == at(4)
    assert summary(thread).state.startswith("unfinished at po_tasks")


def test_a_finished_run_is_timed(tmp_path, capsys, clock):
    ports = TimedPorts(clock)
    out = command(capsys, "start", str(tmp_path), "short", "sort invoices", ports=ports)
    for step in range(1, 20):
        if out["status"] == "done":
            break
        clock.now = at(step)
        out = command(capsys, "resume", out["thread"], "accept", ports=ports)

    assert out["status"] == "done"
    assert summary(out["thread"]).updated_at == clock.now > T0


def test_reading_and_technical_checkpoints_keep_the_time(tmp_path, capsys, clock):
    ports = TimedPorts(clock)
    thread = start(capsys, tmp_path, ports)
    clock.now = at(30)

    command(capsys, "status", thread, ports=ports)
    assert main(["resume", thread, "answer", "no"], ports=ports) == 2  # refused: not its gate
    capsys.readouterr()
    with bootstrap.open_graph(ports) as graph:
        graph.update_state({"configurable": {"thread_id": thread}}, None, as_node="__copy__")

    assert summary(thread).updated_at == T0
    assert summary(thread).updated_at == T0  # reading twice


def test_the_time_never_goes_back_with_the_clock(tmp_path, capsys, clock):
    ports = TimedPorts(clock)
    clock.now = at(10)
    thread = start(capsys, tmp_path, ports)

    clock.now = at(2)
    command(capsys, "resume", thread, "accept", ports=ports)

    assert summary(thread).updated_at == at(10)


def test_the_time_of_a_thread_saved_without_one_is_unknown(tmp_path, clock):
    with bootstrap.open_graph(FakePorts()) as graph:  # as older code saved it: no time in it
        graph.update_state({"configurable": {"thread_id": "legacy"}},
                           {"project": str(tmp_path), "status": "done"},
                           as_node="gate_acceptance")

    assert summary("legacy").updated_at is None


def test_polling_a_pr_that_is_still_open_keeps_the_time(tmp_path, capsys, clock):
    ports = TimedPorts(clock, pr=["open"])
    out = command(capsys, "start", str(tmp_path), "short", "sort invoices", ports=ports)
    while out["interrupt"]["gate"] != "merge":
        out = command(capsys, "resume", out["thread"], "accept", ports=ports)

    clock.now = at(30)
    command(capsys, "resume", out["thread"], "accept", ports=ports)  # asks again: still open

    assert summary(out["thread"]).updated_at == T0


def test_a_later_failure_with_a_clock_gone_back_keeps_the_latest_time(tmp_path, capsys, clock):
    ports = TimedPorts(clock)
    thread = start(capsys, tmp_path, ports)
    ports.failures["po/tasks"] = RuntimeError("boom")

    for minute, argv in ((8, ("resume", thread, "accept")), (2, ("retry", thread))):
        clock.now = at(minute)
        with pytest.raises(RuntimeError):
            main(list(argv), ports=ports)

    assert summary(thread).updated_at == at(8)


def test_an_unwritable_control_store_does_not_hide_the_failure(tmp_path, capsys, clock):
    ports = TimedPorts(clock)
    thread = start(capsys, tmp_path, ports)
    ports.failures["po/tasks"] = RuntimeError("boom")
    store = tmp_path / "runs" / "control.sqlite"
    store.unlink()  # `start` has saved its owner record there
    store.mkdir()

    with pytest.raises(RuntimeError, match="boom"):
        main(["resume", thread, "accept"], ports=ports)
