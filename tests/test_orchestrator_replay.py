import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from test_orchestrator_graph import ACCEPT, FakePorts, asks, reply, two_tasks

from application.graph import build_graph, replay_command


def drive(graph, config, step, replies):
    """Run the graph to its end (or an escalation), answering gates from `replies`."""
    gates = 0
    result = graph.invoke(step, config)
    while "__interrupt__" in result:
        gate = result["__interrupt__"][0].value["gate"]
        gates += 1
        assert gates < 60, f"stuck at gate {gate}"
        queue = replies.get(gate)
        result = graph.invoke(Command(resume=queue.pop(0) if queue else ACCEPT), config)
    return result


START = {"project": "/p", "feature": "short", "request": "make it"}
CONFIG = {"configurable": {"thread_id": "t"}}


def test_replay_of_exhausted_qa_mutation_reruns_mutation_and_gives_qa_the_new_report():
    ports = FakePorts(
        agents={("po", "spec"): [asks("Which DB?")], ("po", "tasks"): [two_tasks()]},
        mutation=[0.9, 0.1, 0.1, 0.1, 0.1, 0.3, 0.9])
    graph = build_graph(ports, InMemorySaver())
    replies = {"questions": [{"answer": "SQLite"}]}
    state = drive(graph, CONFIG, START, replies)
    assert state["status"] == "escalated" and "qa_mutation" in state["reason"]
    assert state["merged"] == ["001"]

    state = drive(graph, CONFIG, replay_command(state), replies)

    assert state["status"] == "done"
    assert state["merged"] == ["001", "002"]
    assert state["answers"] == [{"questions": ["Which DB?"], "answer": "SQLite"}]
    assert ports.contexts["qa/mutation"][3]["report"]["mutation_score"] == 0.3
    assert ports.contexts["qa/mutation"][3]["report"]["survivors"]


BAD_CHECK = (False, {"error": "already green"})
BAD_VERIFY = (False, {"passed": 0, "failed": 2})
TIMES_ASKED = [asks("Q1?"), asks("Q2?"), asks("Q3?"), asks("Q4?")]
ANSWER = {"answer": "yes"}

# Every escalation of the graph: the ports that cause it, as the existing escalation tests do.
ESCALATIONS = {
    "po_questions": ({"agents": {("po", "spec"): TIMES_ASKED}}, "question"),
    "po_spec_stray_files": ({"po_changed": [["stray.py"]]}, "po changed"),
    "po_tasks_stray_files": ({"po_changed": [[], ["stray.py"]]}, "po changed"),
    "qa_tests_exhausted": ({"check": [BAD_CHECK] * 3}, "qa_tests"),
    "developer_exhausted": ({"verify": [BAD_VERIFY] * 3}, "developer"),
    "developer_dispute": ({"agents": {("developer", "code"): [
        reply("developer", "code", dispute="test_x is wrong")]}}, "test_x is wrong"),
    "developer_dependency": ({"agents": {("developer", "code"): [
        reply("developer", "code", dependency="httpx")]}}, "httpx"),
    "qa_mutation_exhausted": ({"mutation": [0.1] * 4}, "qa_mutation"),
    "reviewer_stray_files": ({"reviewer_changed": [["stray.py"]]}, "reviewer changed"),
    "pr_closed": ({"pr": ["closed"]}, "closed"),
}
QUESTION_ANSWERS = {"questions": [ANSWER] * 3}


@pytest.mark.parametrize("name", ESCALATIONS)
def test_every_escalation_names_a_node_that_continues_the_thread(name):
    scripted, why = ESCALATIONS[name]
    ports = FakePorts(**scripted)
    graph = build_graph(ports, InMemorySaver())
    state = drive(graph, CONFIG, START, QUESTION_ANSWERS)
    assert state["status"] == "escalated" and why in state["reason"]
    assert state["resume_at"] in graph.get_graph().nodes

    state = drive(graph, CONFIG, replay_command(state), QUESTION_ANSWERS)  # the cause is gone

    assert state["status"] == "done"


@pytest.mark.parametrize("scripted, role_stage, runs", [
    ({"check": [BAD_CHECK] * 20}, "qa/tests", 6),
    ({"verify": [BAD_VERIFY] * 20}, "developer/code", 6),
    ({"mutation": [0.1] * 20}, "qa/mutation", 6),
])
def test_replay_without_a_fix_escalates_again_after_three_more_attempts(scripted, role_stage,
                                                                         runs):
    ports = FakePorts(**scripted)
    graph = build_graph(ports, InMemorySaver())
    state = drive(graph, CONFIG, START, {})
    state = drive(graph, CONFIG, replay_command(state), {})
    assert state["status"] == "escalated"
    assert ports.calls.count(role_stage) == runs


def test_replay_with_no_task_ready_escalates_again_with_the_same_reason():
    tasks = [{"id": "001", "path": "tasks/001-a.md", "blocked_by": ["009"]}]
    ports = FakePorts(agents={("po", "tasks"): [reply("po", "tasks", tasks=tasks)]})
    graph = build_graph(ports, InMemorySaver())
    first = drive(graph, CONFIG, START, {})
    again = drive(graph, CONFIG, replay_command(first), {})
    assert again["status"] == "escalated" and again["reason"] == first["reason"]
    assert again["resume_at"] == "next_task"


CODEX_PROFILE = {"provider": "codex", "client": "codex", "endpoint": None,
                 "restrictions": "e2-v1", "roles": {"po": {"model": "m", "effort": "high"}}}


def test_the_run_profile_survives_an_escalation_and_a_reopened_sqlite_checkpoint(tmp_path):
    database = str(tmp_path / "runs.sqlite")
    ports = FakePorts(check=[BAD_CHECK] * 3)
    with SqliteSaver.from_conn_string(database) as saver:
        state = drive(build_graph(ports, saver), CONFIG, {**START, "profile": CODEX_PROFILE}, {})
    assert state["status"] == "escalated"

    with SqliteSaver.from_conn_string(database) as saver:
        graph = build_graph(FakePorts(), saver)
        assert graph.get_state(CONFIG).values["profile"] == CODEX_PROFILE
        state = drive(graph, CONFIG, replay_command(graph.get_state(CONFIG).values), {})

    assert state["status"] == "done"
    assert state["profile"] == CODEX_PROFILE
