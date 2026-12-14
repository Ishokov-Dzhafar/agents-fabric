"""What the log says about mutation, QA attempts and escalations, read from debug.log."""
import json
import re

import pytest
from test_orchestrator_graph import GREEN, RED, FakePorts, QaChanges, reply, two_tasks
from test_orchestrator_mutation import canned, make_project, stats
from test_orchestrator_replay import ESCALATIONS

from infrastructure import container
from infrastructure.local_ports import LocalPorts
from orchestrator.__main__ import main


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


def debug(logs_dir):
    return (logs_dir / "debug.log").read_text(encoding="utf-8")


def lines(logs_dir):
    """The message of each log line (what follows `orchestrator: `)."""
    return [line.split(" orchestrator: ", 1)[1] for line in debug(logs_dir).splitlines()]


def drive(capsys, ports):
    """Start a thread and accept every gate (answer every question) until it ends."""
    assert main(["start", "/p", "short", "make it"], ports=ports) == 0
    out = json.loads(capsys.readouterr().out)
    thread = out["thread"]
    for _ in range(60):
        if out["status"] != "running":
            return out
        gate = out["interrupt"]["gate"]
        reply_words = ["answer", "yes"] if gate == "questions" else ["accept"]
        assert main(["resume", thread, *reply_words], ports=ports) == 0
        out = json.loads(capsys.readouterr().out)
    raise AssertionError("stuck")


CODES = {
    "po_questions": ("po_spec", "questions_limit"),
    "po_spec_stray_files": ("po_spec", "forbidden_files"),
    "po_tasks_stray_files": ("po_tasks", "forbidden_files"),
    "qa_tests_exhausted": ("qa_tests", "attempts_exhausted"),
    "developer_exhausted": ("developer", "attempts_exhausted"),
    "developer_dispute": ("developer", "developer_dispute"),
    "developer_dependency": ("developer", "developer_dependency"),
    "qa_mutation_exhausted": ("qa_mutation", "attempts_exhausted"),
    "reviewer_stray_files": ("reviewer", "forbidden_files"),
    "pr_closed": ("wait_merge", "pr_closed"),
}


@pytest.mark.parametrize("name", ESCALATIONS)
def test_every_escalation_logs_its_node_and_a_reason_code_but_no_free_text(
        capsys, logs_dir, name):
    scripted, _ = ESCALATIONS[name]
    out = drive(capsys, FakePorts(**scripted))
    assert out["status"] == "escalated"
    node, code = CODES[name]
    escalated = [m for m in lines(logs_dir) if m.startswith("escalated")]
    assert len(escalated) == 1
    assert re.fullmatch(rf"escalated node={node} reason={code} attempts=\d+( score=\S+)?"
                        r"( survivors=\d+)?", escalated[0])
    for free_text in ("stray.py", "test_x is wrong", "httpx"):
        assert free_text not in debug(logs_dir)


def test_no_task_ready_logs_its_code(capsys, logs_dir):
    tasks = [{"id": "001", "path": "tasks/001-a.md", "blocked_by": ["009"]}]
    out = drive(capsys, FakePorts(agents={("po", "tasks"): [reply("po", "tasks", tasks=tasks)]}))
    assert out["status"] == "escalated"
    assert "escalated node=next_task reason=no_task_ready attempts=0" in lines(logs_dir)


TESTS, CODE, NOTHING = ["tests/test_app.py"], ["app.py"], []


def test_qa_writing_nothing_logs_wrote_zero_and_the_check_outcome(capsys, logs_dir):
    ports = FakePorts(mutation=[0.1, 0.9], changed=[TESTS, CODE, NOTHING])
    assert drive(capsys, ports)["status"] == "done"
    text = lines(logs_dir)
    assert ("mutation_check outcome=nothing_written paths=0 attempt=1 wrote=0") in text
    assert "mutation_check outcome=ok paths=1 attempt=2 wrote=1" in text


def test_qa_touching_other_files_logs_forbidden_paths_with_their_count(capsys, logs_dir):
    ports = FakePorts(mutation=[0.1, 0.9], changed=[TESTS, CODE, ["tests/test_app.py", "app.py"]])
    assert drive(capsys, ports)["status"] == "done"
    assert "mutation_check outcome=forbidden_paths paths=2 attempt=1 wrote=2" in lines(logs_dir)


class NoSurvivors(FakePorts):
    def surviving_mutants(self, project, task):
        return []


@pytest.mark.parametrize("ports, seen", [(FakePorts, 1), (NoSurvivors, 0)])
def test_qa_attempt_logs_how_many_survivors_its_report_held(capsys, logs_dir, ports, seen):
    assert drive(capsys, ports(mutation=[0.1, 0.9]))["status"] == "done"
    assert f"agent_attempt role=qa stage=mutation attempt=1 survivors_seen={seen}" in lines(
        logs_dir)


def test_other_attempts_log_only_the_attempt_and_the_first_run_of_mutation_is_attempt_zero(
        capsys, logs_dir):
    ports = FakePorts(mutation=[0.1, 0.1, 0.9])
    assert drive(capsys, ports)["status"] == "done"
    text = lines(logs_dir)
    assert "agent_attempt role=qa stage=tests attempt=1" in text
    assert "agent_attempt role=developer stage=code attempt=1" in text
    assert not [m for m in text if m.startswith("agent_attempt role=po")]
    assert [task["attempt"] for task in ports.mutation_tasks] == [0, 1, 2]


def test_an_exhausted_qa_mutation_logs_the_last_score_and_the_survivors_left(capsys, logs_dir):
    drive(capsys, FakePorts(mutation=[0.1, 0.2, 0.3, 0.456]))
    assert "escalated node=qa_mutation reason=attempts_exhausted attempts=3 score=0.46 " \
           "survivors=1" in lines(logs_dir)


def test_an_exhausted_mutation_check_logs_the_score_of_the_report_qa_had(capsys, logs_dir):
    ports = FakePorts(mutation=[0.1, 0.2, 0.3, 0.4], changed=[TESTS, CODE] + [NOTHING] * 3)
    drive(capsys, ports)
    assert "escalated node=qa_mutation reason=attempts_exhausted attempts=3 score=0.1 " \
           "survivors=1" in lines(logs_dir)


class MutmutPorts(FakePorts):
    """Fake git and agents, but the real mutation score and survivors, from a fake container."""

    def __init__(self, monkeypatch, project, runner):
        monkeypatch.setattr(container, "run_container", runner)
        super().__init__(changed=[TESTS, ["app/api/routes/tasks.py"]])
        self.project, self.real = str(project), LocalPorts()

    def mutation_score(self, project, task):
        return self.real.mutation_score(self.project, task)

    def surviving_mutants(self, project, task):
        return self.real.surviving_mutants(self.project, task)

    def honoured_equivalents(self, project, task):
        return self.real.honoured_equivalents(self.project, task)


def test_the_last_lines_after_an_escalation_name_the_stage_the_cause_and_the_numbers(
        capsys, logs_dir, tmp_path, monkeypatch):
    results = "".join(f"    app.m_{i}__mutmut_1: {status}\n" for i, status in enumerate(
        ["survived"] * 3 + ["no tests"] + ["killed"] * 9))
    runner = canned(stats(killed=9, survived=3, no_tests=1), results)
    ports = MutmutPorts(monkeypatch, make_project(tmp_path), runner)
    assert drive(capsys, ports)["status"] == "escalated"
    last = lines(logs_dir)[-30:]
    wanted = ["mutation ran=13 killed=9 survived=3 no_tests=1 crashed=0 score=0.69 threshold=0.8 "
              "attempt=3 survivors=4 approved=0",
              "mutants survived_ids=app.m_0__mutmut_1,app.m_1__mutmut_1,app.m_2__mutmut_1 "
              "no_tests_ids=app.m_3__mutmut_1",
              "escalated node=qa_mutation reason=attempts_exhausted attempts=3 score=0.69 "
              "survivors=4",
              "result status=escalated"]
    positions = [len(last) - 1 - last[::-1].index(line) for line in wanted]
    assert positions == sorted(positions)


def claude_ports(monkeypatch, usage):
    """LocalPorts running the Claude adapter on a canned reply carrying `usage`."""
    from infrastructure.llm import claude

    reply = {"subtype": "success", "result": json.dumps(reply_of_po()), "usage": usage}
    monkeypatch.setattr(claude, "run", lambda cmd, **kwargs: type(
        "Done", (), {"stdout": json.dumps(reply)})())
    return LocalPorts()


def reply_of_po():
    return reply("po", "spec")


def test_an_agent_call_logs_its_input_and_output_tokens_apart_with_the_cache_counted_once(
        monkeypatch, tmp_path, logs_dir):
    from infrastructure import logs

    usage = {"input_tokens": 3, "output_tokens": 4, "cache_read_input_tokens": 100,
             "cache_creation_input_tokens": 20}
    with logs.to_files():
        claude_ports(monkeypatch, usage).run_agent("po", "spec", {"project": str(tmp_path)})
    done = [m for m in lines(logs_dir) if m.startswith("agent_done")]
    assert len(done) == 1
    assert "input_tokens=123" in done[0].split() and "output_tokens=4" in done[0].split()


def test_an_agent_call_without_a_reported_counter_logs_no_value_for_it_not_zero(
        monkeypatch, tmp_path, logs_dir):
    from infrastructure import logs

    with logs.to_files():
        claude_ports(monkeypatch, {"output_tokens": 4}).run_agent(
            "po", "spec", {"project": str(tmp_path)})
    done = [m for m in lines(logs_dir) if m.startswith("agent_done")][0]
    assert "output_tokens=4" in done.split()
    assert "input_tokens" not in done


def test_task_skipped_is_in_the_closed_log_vocabulary():
    from infrastructure import logs
    assert "task_skipped" in logs.EVENTS
    assert "no_new_tests" in logs.ENUMS["reason"]


def test_a_skipped_task_logs_one_closed_word_event_and_no_free_text(capsys, logs_dir):
    ports = QaChanges({2: []}, check=[RED, GREEN], agents={("po", "tasks"): [two_tasks()]})
    assert drive(capsys, ports)["status"] == "done"
    skipped = [m for m in lines(logs_dir) if m.startswith("task_skipped")]
    assert skipped == ["task_skipped reason=no_new_tests"]
    assert not [m for m in lines(logs_dir) if m.startswith("escalated")]


def test_no_task_skipped_event_when_the_tests_were_red(capsys, logs_dir):
    assert drive(capsys, FakePorts())["status"] == "done"
    assert not [m for m in lines(logs_dir) if m.startswith("task_skipped")]


def test_the_development_doc_names_the_skip_event_and_the_flag():
    from pathlib import Path
    text = (Path(__file__).parent.parent / "docs" / "development.md").read_text(encoding="utf-8")
    assert "task_skipped" in text and "no_new_tests" in text and "already_green" in text
