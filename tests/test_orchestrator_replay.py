import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from test_orchestrator_graph import ACCEPT, FakePorts, asks, reply, two_tasks

from application.agent import AgentError, ErrorCategory, Usage
from application.graph import build_graph, replay_command
from infrastructure.local_ports import AgentResult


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


# Usage per stage, provider and model (e5-plan, task 11). `usage` keeps the old per-stage total;
# `usage_detail` is {stage: [{"provider", "model", "input_tokens", "output_tokens"}]}, one entry
# per (provider, model) in order of first use. A counter is None (unknown) when any call of the
# entry did not report it: a sum with an unknown part is unknown, never a smaller number.
def profile(provider, **models):
    return {"provider": provider, "client": provider, "endpoint": None, "restrictions": "e2-v1",
            "roles": {role: {"model": model, "effort": None} for role, model in models.items()}}


CLAUDE_P = profile("claude", po="opus-x", qa="sonnet-x", developer="sonnet-x", reviewer="opus-x")
CODEX_P = profile("codex", po="gpt-x", qa="gpt-x", developer="gpt-x", reviewer="gpt-x")


def entry(provider, model, input_tokens, output_tokens):
    return {"provider": provider, "model": model, "input_tokens": input_tokens,
            "output_tokens": output_tokens}


class UsagePorts(FakePorts):
    """FakePorts whose calls report the usage scripted per (role, stage); none left: unknown."""

    def __init__(self, usages=None, **kwargs):
        super().__init__(**kwargs)
        self.usages = {key: list(value) for key, value in (usages or {}).items()}

    def run_agent(self, role, stage, context):
        result = super().run_agent(role, stage, context)
        queue = self.usages.get((role, stage))
        return AgentResult(result.output, result.tokens, queue.pop(0) if queue else Usage())


def test_a_call_saves_input_and_output_apart_with_the_provider_and_model_of_its_role():
    ports = UsagePorts({("po", "spec"): [Usage(3, 4)], ("developer", "code"): [Usage(50, 6)]})
    graph = build_graph(ports, InMemorySaver())

    state = drive(graph, CONFIG, {**START, "profile": CLAUDE_P}, {})

    assert state["usage_detail"]["spec"] == [entry("claude", "opus-x", 3, 4)]
    assert state["usage_detail"]["code"] == [entry("claude", "sonnet-x", 50, 6)]
    assert state["usage"]["spec"] == 10  # the old total stays as it was


def test_calls_of_one_stage_on_the_same_provider_and_model_are_summed_into_one_entry():
    ports = UsagePorts({("developer", "code"): [Usage(5, 6), Usage(7, 8)]},
                       verify=[(False, {}), (True, {})])
    graph = build_graph(ports, InMemorySaver())

    state = drive(graph, CONFIG, {**START, "profile": CLAUDE_P}, {})

    assert state["usage_detail"]["code"] == [entry("claude", "sonnet-x", 12, 14)]


def test_a_call_without_a_reported_counter_is_unknown_not_zero():
    ports = UsagePorts({("po", "spec"): [Usage(None, 4)], ("qa", "tests"): [Usage(0, 0)]})
    graph = build_graph(ports, InMemorySaver())

    state = drive(graph, CONFIG, {**START, "profile": CLAUDE_P}, {})

    assert state["usage_detail"]["spec"] == [entry("claude", "opus-x", None, 4)]
    assert state["usage_detail"]["tests"] == [entry("claude", "sonnet-x", 0, 0)]
    assert state["usage_detail"]["review"] == [entry("claude", "opus-x", None, None)]


def test_one_unknown_call_makes_the_sum_of_that_counter_unknown_and_keeps_the_other():
    ports = UsagePorts({("developer", "code"): [Usage(5, 6), Usage(None, 8)]},
                       verify=[(False, {}), (True, {})])
    graph = build_graph(ports, InMemorySaver())

    state = drive(graph, CONFIG, {**START, "profile": CLAUDE_P}, {})

    assert state["usage_detail"]["code"] == [entry("claude", "sonnet-x", None, 14)]


def test_calls_after_a_manual_provider_switch_are_saved_under_the_new_provider_and_model():
    failing = AgentError("claude failed", None, None, ErrorCategory.LIMIT)
    ports = UsagePorts(
        {("developer", "code"): [Usage(5, 6), Usage(9, 1)], ("po", "spec"): [Usage(3, 4)]},
        agents={("developer", "code"): [reply("developer", "code"), failing]},
        verify=[(False, {}), (True, {})])
    graph = build_graph(ports, InMemorySaver())
    paused = drive(graph, CONFIG, {**START, "profile": CLAUDE_P}, {})
    assert paused["status"] == "waiting_provider"
    assert paused["usage_detail"]["code"] == [entry("claude", "sonnet-x", 5, 6)]

    state = drive(graph, CONFIG, replay_command(paused, CODEX_P), {})

    assert state["status"] == "done"
    assert state["usage_detail"]["spec"] == [entry("claude", "opus-x", 3, 4)]
    assert state["usage_detail"]["code"] == [entry("claude", "sonnet-x", 5, 6),
                                             entry("codex", "gpt-x", 9, 1)]


def test_a_failed_call_adds_no_usage():
    failing = AgentError("claude failed", None, None, ErrorCategory.LIMIT)
    ports = UsagePorts(agents={("qa", "tests"): [failing]})
    graph = build_graph(ports, InMemorySaver())

    state = drive(graph, CONFIG, {**START, "profile": CLAUDE_P}, {})

    assert state["status"] == "waiting_provider"
    assert "tests" not in state["usage_detail"] and "spec" in state["usage_detail"]


def test_a_role_without_a_saved_model_or_a_run_without_a_profile_keeps_the_model_unknown():
    bare = profile("claude")
    state = drive(build_graph(UsagePorts({("po", "spec"): [Usage(3, 4)]}), InMemorySaver()),
                  CONFIG, {**START, "profile": bare}, {})
    assert state["usage_detail"]["spec"] == [entry("claude", None, 3, 4)]

    other = {"configurable": {"thread_id": "no-profile"}}
    state = drive(build_graph(UsagePorts({("po", "spec"): [Usage(3, 4)]}), InMemorySaver()),
                  other, START, {})
    assert state["usage_detail"]["spec"] == [entry(None, None, 3, 4)]


def test_an_escalation_keeps_the_usage_detail_of_the_attempts_made():
    ports = UsagePorts({("developer", "code"): [Usage(1, 2)] * 3}, verify=[BAD_VERIFY] * 3)
    graph = build_graph(ports, InMemorySaver())

    state = drive(graph, CONFIG, {**START, "profile": CLAUDE_P}, {})

    assert state["status"] == "escalated"
    assert state["usage_detail"]["code"] == [entry("claude", "sonnet-x", 3, 6)]


def test_a_checkpoint_with_only_the_old_totals_is_read_and_continued():
    old = {**START, "usage": {"spec": 30, "tests": 5}, "profile": CLAUDE_P}
    ports = UsagePorts({("po", "spec"): [Usage(3, 4)]})
    graph = build_graph(ports, InMemorySaver())

    state = drive(graph, CONFIG, old, {})

    assert state["status"] == "done"
    assert state["usage"]["spec"] == 40  # 30 saved + 10 of this call
    assert state["usage"]["tests"] == 15  # 5 saved + 10
    assert state["usage_detail"]["spec"] == [entry("claude", "opus-x", 3, 4)]


def test_the_usage_detail_survives_a_reopened_sqlite_checkpoint(tmp_path):
    database = str(tmp_path / "runs.sqlite")
    ports = UsagePorts({("po", "spec"): [Usage(3, 4)]}, check=[BAD_CHECK] * 3)
    with SqliteSaver.from_conn_string(database) as saver:
        state = drive(build_graph(ports, saver), CONFIG, {**START, "profile": CLAUDE_P}, {})
    assert state["status"] == "escalated"

    with SqliteSaver.from_conn_string(database) as saver:
        graph = build_graph(UsagePorts(), saver)
        assert graph.get_state(CONFIG).values["usage_detail"]["spec"] == [
            entry("claude", "opus-x", 3, 4)]
