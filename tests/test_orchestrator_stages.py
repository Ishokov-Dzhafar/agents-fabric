"""What every stage declares, checked on whatever build_graph registers: a new stage is covered
as soon as it is added."""
import inspect
from unittest.mock import patch

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph
from test_orchestrator_graph import SPEC, TASK, FakePorts, reply

import orchestrator.graph as graph

# A value for every key that some stage needs.
STATE = {
    "project": "/p", "feature": "short", "request": "make it", "questions": ["DB?"],
    "spec_path": SPEC, "tasks": [TASK], "merged": [], "current": TASK,
    "branch": "factory/short-001", "paths": ["app.py"], "attempts": {},
    "pr": "https://github.com/x/y/pull/001", "next": "mutation", "summary": {"defects": []},
}
MISSING = object()


def registered_nodes(**scripted):
    """A new FakePorts(**scripted) and every node build_graph registers with it, by name."""
    ports, nodes = FakePorts(**scripted), {}

    class Recording(StateGraph):
        def add_node(self, name, node, *args, **kwargs):
            nodes[name] = node
            return super().add_node(name, node, *args, **kwargs)

    with patch.object(graph, "StateGraph", Recording):
        graph.build_graph(ports, InMemorySaver())
    return ports, nodes


NODES = registered_nodes()[1]
NAMES = list(NODES)
BAD_STATES = [(name, key, bad) for name, node in NODES.items()
              for key in getattr(node, "needs", ())
              for bad in (MISSING, None, *(["", "  "] if isinstance(STATE[key], str) else []))]


# Branches that read more of the state than the first path does: FakePorts arguments and changes
# to the state that make the stage take them. A new stage gets the first path automatically.
BRANCHES = {
    "qa_tests": ({"check": [(False, {})]}, {}),
    "developer": ({"verify": [(False, {})]}, {}),
    "mutation": ({"mutation": [0.5]}, {}),
    "reviewer": ({"agents": {("reviewer", "review"): [
        reply("reviewer", "review", blocking=["no EC-2"], verdict="changes_requested")]}}, {}),
    "wait_merge": ({"pr": ["ci_red"]}, {}),
    "check_tests": ({"changed": [["app.py"]]}, {}),
    "check_code": ({"changed": [["tests/test_app.py"]]}, {}),
    "check_mutation_tests": ({"changed": [["app.py"]]}, {}),
    "commit_mutation_tests": ({}, {"next": "developer"}),
}
RUNS = [pytest.param(name, {}, {}, id=name) for name in NAMES]
RUNS += [pytest.param(name, *branch, id=f"{name}-branch") for name, branch in BRANCHES.items()]


def needs_of(name):
    return {key: STATE[key] for key in NODES[name].needs}


@pytest.mark.parametrize("name", NAMES)
def test_every_stage_declares_the_state_it_needs(name):
    assert isinstance(NODES[name].needs, tuple)
    assert set(NODES[name].needs) <= STATE.keys()


@pytest.mark.parametrize("name", NAMES)
def test_every_stage_that_waits_declares_the_words_it_takes(name):
    node = NODES[name]
    waits = "interrupt(" in inspect.getsource(inspect.unwrap(node))
    assert (node.takes is not None) == waits
    assert not waits or (node.takes and set(node.takes) <= {"accept", "rework", "answer"})


@pytest.mark.parametrize("name, key, bad", BAD_STATES)
def test_a_missing_or_blank_state_key_fails_the_stage_before_any_port_call(name, key, bad):
    ports, nodes = registered_nodes()
    state = {k: v for k, v in needs_of(name).items() if k != key}
    if bad is not MISSING:
        state[key] = bad
    with pytest.raises(graph.StateError) as error:
        nodes[name](state)
    assert str(error.value) == f"stage {name}: missing or blank state {[key]}"
    assert ports.calls == []


def answer_the_wait(payload):
    """What a human would send: the first word the gate lists."""
    word = payload["takes"][0]
    return {"answer": "SQLite"} if word == "answer" else {"decision": word, "comment": ""}


@pytest.mark.parametrize("name, scripted, changes", RUNS)
def test_a_stage_runs_on_just_the_state_it_declares(name, scripted, changes):
    """Any error fails: a state key read but not declared is a KeyError here, and a stage that
    waits is answered, so the code after its wait runs too."""
    _, nodes = registered_nodes(**scripted)
    state = {**needs_of(name), **changes}
    with patch.object(graph, "interrupt", answer_the_wait):
        nodes[name](state)


def test_the_keys_of_a_stage_are_named_together():
    _, nodes = registered_nodes()
    with pytest.raises(graph.StateError) as error:
        nodes["po_spec"]({"project": " "})
    assert str(error.value) == (
        "stage po_spec: missing or blank state ['project', 'feature', 'request']")


def test_a_stage_is_named_as_it_is_registered():
    assert [node.__name__ for node in NODES.values()] == NAMES
