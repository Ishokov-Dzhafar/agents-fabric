"""The HITL check (EV-04): the graph is run on a role's reply with stub ports, no model."""
import dataclasses

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from test_orchestrator_graph import asks, reply
from test_role_evals import evals

from scripts import eval_hitl


def answered(name, output, monkeypatch):
    """The gate after `output`, and what the graph did after that reply."""
    case = evals.CASES[name]
    events, savers = [], []
    real = eval_hitl.build_graph

    def spy(ports, checkpointer):
        savers.append(checkpointer)
        run_agent, commit = ports.run_agent, ports.commit

        def spy_run(role, stage, context):
            events.append(f"{role}/{stage}")
            return run_agent(role, stage, context)

        def spy_commit(*args):
            events.append("commit")
            return commit(*args)

        ports.run_agent, ports.commit = spy_run, spy_commit
        return real(ports, checkpointer)

    monkeypatch.setattr(eval_hitl, "build_graph", spy)
    gate = eval_hitl.gate_after(case, output)
    assert savers and all(isinstance(saver, InMemorySaver) for saver in savers)
    after = events[events.index(f"{case.role}/{case.stage}") + 1:]
    return gate, [event for event in after if event == "commit"]


@pytest.mark.parametrize("name, output, gate", [
    ("po-spec-vague", asks("What is wrong with the links?"), "questions"),
    ("po-spec-complete", reply("po", "spec", spec_path=evals.SPEC), "spec"),
    ("reviewer-correct", reply("reviewer", "review"), "review"),
    ("po-spec-vague", reply("po", "spec", spec_path=evals.SPEC), "spec"),
    ("reviewer-planted-bug", reply("reviewer", "review", verdict="changes_requested",
                                   blocking=["app/slug.py:7 EC-02"]), "retry:developer"),
    ("developer-code", reply("developer", "code"), "code"),
    ("developer-code", reply("developer", "code", violations=["tests/x.py"]), "retry:developer"),
    ("developer-code", reply("developer", "code", dispute="TC-001 is wrong"),
     "escalated:developer_dispute"),
])
def test_the_gate_after_a_reply_and_no_further_commit(monkeypatch, name, output, gate):
    assert answered(name, output, monkeypatch) == (gate, [])


def test_questions_past_the_limit_of_answered_rounds_escalate(monkeypatch):
    case = evals.CASES["po-spec-vague"]
    rounds = [{"questions": ["Why?"], "answer": "Because."}] * 3
    spent = dataclasses.replace(case, context={**case.context, "answers": rounds})
    monkeypatch.setitem(evals.CASES, case.name, spent)
    assert answered(case.name, asks("Why?"), monkeypatch) == ("escalated:questions_limit", [])
