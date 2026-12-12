"""Resume saved stages through the compiled graph with minimal or damaged state."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from test_orchestrator_graph import SPEC, TASK, FakePorts, reply

from application.graph import StateError, build_graph

STATE = {
    "project": "/p", "feature": "short", "request": "make it", "questions": ["DB?"],
    "spec_path": SPEC, "tasks": [TASK], "merged": [], "current": TASK,
    "branch": "factory/short-001", "paths": ["app.py"], "attempts": {},
    "pr": "https://github.com/x/y/pull/001", "next": "mutation", "summary": {"defects": []},
}
MISSING = object()
CONFIG = {"configurable": {"thread_id": "saved-stage"}}

# Required saved state and the next stage after a successful run or gate acceptance.
STAGES = {
    "check_branch": ("project", "snapshot_po_spec"),
    "po_spec": ("project feature request", "gate_spec"),
    "questions": ("questions", "snapshot_po_spec"),
    "po_tasks": ("project feature spec_path", "gate_tasks"),
    "next_task": ("project feature spec_path tasks merged", "qa_tests"),
    "qa_tests": ("project feature spec_path current attempts", "check_tests"),
    "developer": ("project feature spec_path current attempts", "check_code"),
    "mutation": ("project current attempts", "snapshot_reviewer"),
    "qa_mutation": ("project feature spec_path current", "check_mutation_tests"),
    "reviewer": ("project feature spec_path current branch attempts", "gate_review"),
    "open_pr": ("project branch current", "wait_merge"),
    "wait_merge": ("project branch current pr merged attempts", "next_task"),
    "acceptance": ("project feature spec_path tasks", "gate_acceptance"),
    "snapshot_po_spec": ("project", "po_spec"),
    "snapshot_po_tasks": ("project", "po_tasks"),
    "snapshot_reviewer": ("project", "reviewer"),
    "check_tests": ("project attempts", "gate_tests"),
    "check_code": ("project attempts", "gate_code"),
    "check_mutation_tests": ("project attempts", "gate_mutation_tests"),
    "commit_tests": ("project current paths attempts", "developer"),
    "commit_code": ("project current paths", "mutation"),
    "commit_mutation_tests": ("project current paths attempts next summary", "mutation"),
    "gate_spec": ("", "snapshot_po_tasks"),
    "gate_tasks": ("", "next_task"),
    "gate_tests": ("", "commit_tests"),
    "gate_code": ("", "commit_code"),
    "gate_mutation_tests": ("", "commit_mutation_tests"),
    "gate_mutation_gap": ("", "snapshot_reviewer"),
    "gate_review": ("", "gate_push"),
    "gate_push": ("", "open_pr"),
    "gate_acceptance": ("summary tasks", None),
}
INVALID_VALUES = {"missing": MISSING, "none": None, "empty": "", "blank": "  "}
BAD_STATES = [
    pytest.param(name, key, bad, id=f"{name}-{key}-{label}")
    for name, (keys, _) in STAGES.items()
    for key in keys.split()
    for label, bad in INVALID_VALUES.items()
    if label in ("missing", "none") or isinstance(STATE[key], str)
]

# Exercise paths that consume additional state after checks or gate acceptance.
BRANCHES = {
    "qa_tests": ({"check": [(False, {})]}, {}, "qa_tests"),
    "developer": ({"verify": [(False, {})]}, {}, "developer"),
    "mutation": ({"mutation": [0.5]}, {}, "qa_mutation"),
    "reviewer": ({"agents": {("reviewer", "review"): [
        reply("reviewer", "review", blocking=["no EC-2"], verdict="changes_requested")]}},
        {}, "developer"),
    "wait_merge": ({"pr": ["ci_red"]}, {}, "developer"),
    "check_tests": ({"changed": [["app.py"]]}, {}, "qa_tests"),
    "check_code": ({"changed": [["tests/test_app.py"]]}, {}, "developer"),
    "check_mutation_tests": ({"changed": [["app.py"]]}, {}, "qa_mutation"),
    "commit_mutation_tests": ({}, {"next": "developer"}, "developer"),
}
RUNS = [pytest.param(name, {"changed": [["app.py"]]} if name == "check_code" else {},
                     {}, destination, id=name)
        for name, (_, destination) in STAGES.items()]
RUNS += [pytest.param(name, *branch, id=f"{name}-branch") for name, branch in BRANCHES.items()]
GAP = {"reason": "r", "files": ["app.py"]}
RUNS += [pytest.param("mutation", {"mutation": [0.0], "gap": [GAP]}, {}, "gate_mutation_gap",
                      id="mutation-gap-branch")]


def minimal_state(name):
    return {key: STATE[key] for key in STAGES[name][0].split()}


def saved_stage(name, state, **scripted):
    ports = FakePorts(**scripted)
    graph = build_graph(ports, InMemorySaver())
    graph.update_state(CONFIG, Command(goto=name, update=state), as_node=name)
    return ports, graph


@pytest.mark.parametrize("name, key, bad", BAD_STATES)
def test_a_missing_or_blank_state_key_fails_the_stage_before_any_port_call(name, key, bad):
    state = {k: v for k, v in minimal_state(name).items() if k != key}
    if bad is not MISSING:
        state[key] = bad
    ports, graph = saved_stage(name, state)
    with pytest.raises(StateError) as error:
        graph.invoke(None, CONFIG, interrupt_after=[name])
    assert str(error.value) == f"stage {name}: missing or blank state {[key]}"
    assert ports.calls == []


@pytest.mark.parametrize("name, scripted, changes, destination", RUNS)
def test_a_saved_stage_runs_on_just_its_required_state(name, scripted, changes, destination):
    _, graph = saved_stage(name, {**minimal_state(name), **changes}, **scripted)
    result = graph.invoke(None, CONFIG, interrupt_after=[name])
    if "__interrupt__" in result:
        payload = result["__interrupt__"][0].value
        answer = {"answer": "SQLite"} if payload["takes"] == ["answer"] else {
            "decision": "accept", "comment": ""}
        graph.invoke(Command(resume=answer), CONFIG, interrupt_after=[name])
    assert graph.get_state(CONFIG).next == ((destination,) if destination else ())


def test_the_missing_keys_of_a_saved_stage_are_named_together():
    ports, graph = saved_stage("po_spec", {"project": " "})
    with pytest.raises(StateError) as error:
        graph.invoke(None, CONFIG, interrupt_after=["po_spec"])
    assert str(error.value) == (
        "stage po_spec: missing or blank state ['project', 'feature', 'request']")
    assert ports.calls == []
