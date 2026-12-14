"""UT-6c review items: the CLI words of the `equivalent` gate, and what is recorded about it."""
import json
from types import SimpleNamespace

import pytest
from test_equivalent_mutants import Ports, claim
from test_orchestrator_graph import ACCEPT, TASK, reply, run

from infrastructure import local_ports
from infrastructure.local_ports import LocalPorts
from orchestrator.__main__ import main, matches_usage


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


def out_of(capsys):
    return json.loads(capsys.readouterr().out)


def to_equivalent_gate(capsys, ports):
    """Start a thread and accept gates until the equivalent gate waits. Returns the thread."""
    assert main(["start", "/p", "short", "make it"], ports=ports) == 0
    out = out_of(capsys)
    thread = out["thread"]
    for _ in range(40):
        if out["interrupt"]["gate"] == "equivalent":
            return thread
        assert main(["resume", thread, "accept"], ports=ports) == 0
        out = out_of(capsys)
    raise AssertionError("no equivalent gate")


def claiming(*ids, mutation=(0.5, 0.9)):
    return Ports(agents={("qa", "mutation"): [claim(*ids)]}, mutation=list(mutation))


# ---- B1: the words ------------------------------------------------------------------------


@pytest.mark.parametrize("args", [
    ["resume", "t", "reject"],
    ["resume", "t", "reject", "it", "changes", "the", "output"],
    ["resume", "t", "reject", "m_1"],
    ["resume", "t", "accept", "m_1"],
    ["resume", "t", "accept", "m_1", "m_3"],
])
def test_the_usage_knows_reject_and_accept_with_ids(args):
    assert matches_usage(args)


@pytest.mark.parametrize("args", [
    ["resume", " ", "reject"],
    ["resume", " ", "reject", "why"],
    ["resume", "t", "accept", " "],
])
def test_the_usage_still_refuses_what_is_not_a_form(args):
    assert not matches_usage(args)


def test_reject_leaves_the_claim_a_survivor(capsys):
    ports = claiming("m_1", mutation=(0.5, 0.9))
    thread = to_equivalent_gate(capsys, ports)
    assert main(["resume", thread, "reject"], ports=ports) == 0
    capsys.readouterr()
    assert ports.mutation_tasks[-1]["equivalent"] == []
    assert ports.calls.count("mutation") == 2


def test_accept_with_ids_approves_exactly_those(capsys):
    ports = claiming("m_1", "m_2", "m_3")
    thread = to_equivalent_gate(capsys, ports)
    assert main(["resume", thread, "accept", "m_1", "m_3"], ports=ports) == 0
    capsys.readouterr()
    assert ports.mutation_tasks[-1]["equivalent"] == ["m_1", "m_3"]


def test_plain_accept_approves_all_claims(capsys):
    ports = claiming("m_1", "m_2")
    thread = to_equivalent_gate(capsys, ports)
    assert main(["resume", thread, "accept"], ports=ports) == 0
    capsys.readouterr()
    assert ports.mutation_tasks[-1]["equivalent"] == ["m_1", "m_2"]


@pytest.mark.parametrize("words", [
    ["accept", "m_9"],
    ["accept", "m_1", "m_9"],
    ["accept", "m_1", "m_1"],
    ["accept", "M_1"],
])
def test_accept_with_ids_the_claims_do_not_have_is_refused_and_changes_nothing(capsys, words):
    ports = claiming("m_1", "m_2")
    thread = to_equivalent_gate(capsys, ports)
    assert main(["status", thread], ports=ports) == 0
    waiting = out_of(capsys)
    calls = list(ports.calls)
    assert main(["resume", thread, *words], ports=ports) == 2
    err = capsys.readouterr().err
    assert "Nothing changed" in err and thread in err
    assert main(["status", thread], ports=ports) == 0
    assert out_of(capsys) == waiting
    assert ports.calls == calls


def test_accept_with_exactly_the_claimed_ids_in_any_order_is_taken(capsys):
    ports = claiming("m_1", "m_2")
    thread = to_equivalent_gate(capsys, ports)
    assert main(["resume", thread, "accept", "m_2", "m_1"], ports=ports) == 0
    capsys.readouterr()
    assert ports.mutation_tasks[-1]["equivalent"] == ["m_1", "m_2"]


def test_reject_with_a_comment_sends_it_to_the_next_qa_attempt_and_clears_it_after(capsys):
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim(), claim()]},
                  mutation=[0.5, 0.5, 0.5, 0.9])
    thread = to_equivalent_gate(capsys, ports)
    assert main(["resume", thread, "reject", "it", "changes", "the", "output"],
                ports=ports) == 0
    capsys.readouterr()
    # attempt 2 waits at the mutation_tests gate; accepting it lets attempt 3 run
    assert main(["resume", thread, "accept"], ports=ports) == 0
    capsys.readouterr()
    comments = [c["comment"] for c in ports.contexts["qa/mutation"]]
    assert comments[0] is None
    assert comments[1] == "it changes the output"
    assert not comments[2]


def test_a_plain_reject_gives_the_next_qa_attempt_no_comment(capsys):
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim()]},
                  mutation=[0.5, 0.5, 0.9])
    thread = to_equivalent_gate(capsys, ports)
    assert main(["resume", thread, "reject"], ports=ports) == 0
    capsys.readouterr()
    assert not ports.contexts["qa/mutation"][1]["comment"]


def test_reject_with_words_at_another_gate_is_still_refused(capsys):
    ports = claiming("m_1")
    assert main(["start", "/p", "short", "make it"], ports=ports) == 0
    thread = out_of(capsys)["thread"]
    assert main(["resume", thread, "reject", "because"], ports=ports) == 2
    assert "gate spec takes only" in capsys.readouterr().err


def test_rework_at_the_equivalent_gate_is_refused_with_the_takes_message_not_a_crash(capsys):
    ports = claiming("m_1")
    thread = to_equivalent_gate(capsys, ports)
    assert main(["resume", thread, "rework", "no"], ports=ports) == 2
    err = capsys.readouterr().err
    assert "gate equivalent takes only" in err and "reject" in err
    assert "Nothing changed" in err
    assert main(["status", thread], ports=ports) == 0
    assert out_of(capsys)["interrupt"]["gate"] == "equivalent"


def test_reject_at_another_gate_is_refused_with_its_own_takes_message(capsys):
    ports = claiming("m_1")
    assert main(["start", "/p", "short", "make it"], ports=ports) == 0
    thread = out_of(capsys)["thread"]
    assert main(["resume", thread, "reject"], ports=ports) == 2
    err = capsys.readouterr().err
    assert "gate spec takes only accept | rework [comment]" in err


def test_other_gates_keep_their_words(capsys):
    ports = claiming("m_1")
    assert main(["start", "/p", "short", "make it"], ports=ports) == 0
    thread = out_of(capsys)["thread"]
    assert main(["resume", thread, "accept"], ports=ports) == 0
    assert out_of(capsys)["interrupt"]["gate"] == "tasks"
    assert main(["resume", thread, "rework", "split", "it"], ports=ports) == 0
    assert out_of(capsys)["interrupt"]["gate"] == "tasks"
    assert ports.contexts["po/tasks"][1]["comment"] == "split it"


# ---- L2 -----------------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["accept", 5, ["accept"], [], 1.5])
def test_a_resume_value_that_is_no_object_asks_the_equivalent_gate_again(value):
    ports = claiming("m_1")
    state, gates = run(ports, {"equivalent": [value, ACCEPT]})
    assert gates.count("equivalent") == 2
    assert state["status"] == "done"


# ---- M2: what is recorded -----------------------------------------------------------------


def debug_lines(logs_dir):
    text = (logs_dir / "debug.log").read_text(encoding="utf-8")
    return [line.split(" orchestrator: ", 1)[1] for line in text.splitlines()
            if " orchestrator: " in line]


def test_the_approval_is_logged_as_a_number_only(capsys, logs_dir):
    ports = claiming("m_1", "m_2", "m_3")
    thread = to_equivalent_gate(capsys, ports)
    assert main(["resume", thread, "accept", "m_1", "m_3"], ports=ports) == 0
    capsys.readouterr()
    lines = debug_lines(logs_dir)
    assert "equivalent_approved count=2" in lines
    assert not [m for m in lines if "only changes a log message" in m]


def test_a_plain_accept_logs_the_number_of_all_claims(capsys, logs_dir):
    ports = claiming("m_1", "m_2")
    thread = to_equivalent_gate(capsys, ports)
    assert main(["resume", thread, "accept"], ports=ports) == 0
    capsys.readouterr()
    assert "equivalent_approved count=2" in debug_lines(logs_dir)


def test_the_reviewer_gets_the_approved_equivalents_with_their_reasons():
    ports = claiming("m_1", "m_3")
    run(ports, {"equivalent": [{"decision": "accept", "ids": ["m_1"]}]})
    (context,) = ports.contexts["reviewer/review"]
    assert context["equivalent_mutants"] == [
        {"id": "m_1", "reason": "m_1: only changes a log message"}]


def test_the_reviewer_gets_an_empty_list_when_nothing_was_approved():
    ports = Ports(mutation=[0.9])
    run(ports)
    assert ports.contexts["reviewer/review"][0]["equivalent_mutants"] == []


def test_the_pr_port_gets_the_approved_equivalents_when_there_are_some():
    opened = []

    class Recording(Ports):
        def open_pr(self, project, branch, task, base=None):
            opened.append(task)
            return super().open_pr(project, branch, task, base)

    run(claiming_with(Recording, "m_2"))
    assert opened[0]["equivalent_mutants"] == [
        {"id": "m_2", "reason": "m_2: only changes a log message"}]


def test_the_pr_port_gets_the_task_with_only_the_reviews_when_nothing_was_approved():
    opened = []

    class Recording(Ports):
        def open_pr(self, project, branch, task, base=None):
            opened.append(task)
            return super().open_pr(project, branch, task, base)

    run(Recording(mutation=[0.9]))
    assert opened == [{**TASK, "reviews": [reply("reviewer", "review")]}]


def claiming_with(cls, *ids):
    return cls(agents={("qa", "mutation"): [claim(*ids)]}, mutation=[0.5, 0.9])


def test_the_pr_body_lists_the_approved_equivalents(monkeypatch):
    calls = []

    def run(cmd, cwd=None, check=True, timeout=None):
        calls.append(cmd)
        if cmd[0] == "gh" and cmd[2] == "view":
            return SimpleNamespace(returncode=1, stdout="")
        return SimpleNamespace(returncode=0, stdout="https://github.com/x/y/pull/1\n")

    monkeypatch.setattr(local_ports, "run", run)
    task = {"id": "001", "path": "tasks/001-a.md",
            "equivalent_mutants": [{"id": "app.m_1__mutmut_1", "reason": "log text only"}]}
    LocalPorts().open_pr("/p", "factory/x-001", task)
    (create,) = [c for c in calls if c[:3] == ["gh", "pr", "create"]]
    body = create[create.index("--body") + 1]
    assert body.startswith("Task: tasks/001-a.md")
    assert "app.m_1__mutmut_1" in body and "log text only" in body


def test_the_pr_body_without_equivalents_is_unchanged(monkeypatch):
    calls = []

    def run(cmd, cwd=None, check=True, timeout=None):
        calls.append(cmd)
        if cmd[0] == "gh" and cmd[2] == "view":
            return SimpleNamespace(returncode=1, stdout="")
        return SimpleNamespace(returncode=0, stdout="https://github.com/x/y/pull/1\n")

    monkeypatch.setattr(local_ports, "run", run)
    LocalPorts().open_pr("/p", "factory/x-001", {"id": "001", "path": "tasks/001-a.md"})
    (create,) = [c for c in calls if c[:3] == ["gh", "pr", "create"]]
    assert create[create.index("--body") + 1] == "Task: tasks/001-a.md"


# ---- M1: approvals are valid only for the code they were approved against ------------------


def approved_then(agents, **kwargs):
    base = {("qa", "mutation"): [claim("m_1")]}
    return Ports(agents={**base, **agents}, **kwargs)


def test_approvals_are_cleared_when_qa_tests_send_the_task_through_the_developer():
    ports = approved_then({}, mutation=[0.5, 0.5, 0.9],
                          verify=[(True, {}), (True, {}), (False, {"failed": 1}), (True, {})])
    run(ports)
    assert [t["equivalent"] for t in ports.mutation_tasks] == [[], ["m_1"], []]


def test_approvals_are_cleared_when_the_reviewer_sends_the_task_back_to_the_developer():
    blocking = reply("reviewer", "review", verdict="changes_requested", blocking=["a.py:1 EC-01"])
    ports = approved_then({("reviewer", "review"): [blocking]}, mutation=[0.5, 0.9, 0.9])
    run(ports)
    assert [t["equivalent"] for t in ports.mutation_tasks] == [[], ["m_1"], []]
    # the reviewer saw them the first time, but not after the code changed
    assert ports.contexts["reviewer/review"][0]["equivalent_mutants"] == [
        {"id": "m_1", "reason": "m_1: only changes a log message"}]
    assert ports.contexts["reviewer/review"][1]["equivalent_mutants"] == []


def test_approvals_are_cleared_when_the_human_reworks_the_code():
    rework = {"decision": "rework", "comment": "again"}
    ports = approved_then({}, mutation=[0.5, 0.9, 0.9])
    run(ports, {"push": [rework]})
    assert [t["equivalent"] for t in ports.mutation_tasks] == [[], ["m_1"], []]


def test_a_pending_claim_does_not_survive_a_pass_through_the_developer():
    ports = approved_then({("qa", "mutation"): [claim("m_1"), claim()]},
                          mutation=[0.5, 0.5, 0.9],
                          verify=[(True, {}), (False, {"failed": 1}), (True, {}), (True, {})])
    _, gates = run(ports)
    assert gates.count("equivalent") == 0  # round one's claim died with the detour
    assert all(t["equivalent"] == [] for t in ports.mutation_tasks)


def test_the_survivors_are_asked_for_with_the_cleared_approvals_too():
    ports = approved_then({}, mutation=[0.5, 0.5, 0.5, 0.9],
                          verify=[(True, {}), (True, {}), (False, {"failed": 1}), (True, {}),
                                  (True, {})])
    run(ports)
    assert [t["equivalent"] for t in ports.survivor_tasks] == [[], ["m_1"], []]


# ---- M-B: the count of dishonoured approvals is logged ------------------------------------------


def accept_to_the_end(capsys, ports, thread):
    for _ in range(40):
        assert main(["resume", thread, "accept"], ports=ports) == 0
        out = out_of(capsys)
        if out["status"] != "running":
            return out
    raise AssertionError("stuck")


def test_dishonoured_approvals_are_logged_as_a_count_only(capsys, logs_dir):
    ports = claiming("m_1", "m_2", mutation=(0.5, 0.9))
    ports.queues["honoured"] = [[], ["m_1"]]
    thread = to_equivalent_gate(capsys, ports)
    accept_to_the_end(capsys, ports, thread)
    lines = debug_lines(logs_dir)
    assert "equivalent_dishonoured count=1" in lines
    assert not [m for m in lines if "m_2" in m]


def test_no_dishonoured_line_when_every_approval_is_honoured(capsys, logs_dir):
    ports = claiming("m_1", "m_2")
    thread = to_equivalent_gate(capsys, ports)
    accept_to_the_end(capsys, ports, thread)
    assert not [m for m in debug_lines(logs_dir) if m.startswith("equivalent_dishonoured")]


# ---- L-B: reasons cannot ping or link in the PR body ---------------------------------------------

NASTY = "@x [a](http://b) #1 org/repo#9 <b>"


def pr_body(monkeypatch, reason):
    calls = []

    def run(cmd, cwd=None, check=True, timeout=None):
        calls.append(cmd)
        if cmd[0] == "gh" and cmd[2] == "view":
            return SimpleNamespace(returncode=1, stdout="")
        return SimpleNamespace(returncode=0, stdout="https://github.com/x/y/pull/1\n")

    monkeypatch.setattr(local_ports, "run", run)
    task = {"id": "001", "path": "tasks/001-a.md",
            "equivalent_mutants": [{"id": "app.m_1__mutmut_1", "reason": reason}]}
    LocalPorts().open_pr("/p", "factory/x-001", task)
    (create,) = [c for c in calls if c[:3] == ["gh", "pr", "create"]]
    return create[create.index("--body") + 1]


def test_a_reason_is_rendered_as_code_so_it_cannot_ping_or_link(monkeypatch):
    assert f"`{NASTY}`" in pr_body(monkeypatch, NASTY)


def test_backticks_inside_a_reason_cannot_end_the_code_span(monkeypatch):
    body = pr_body(monkeypatch, "a `b` ``c`` @x")
    (line,) = [m for m in body.splitlines() if "app.m_1__mutmut_1" in m]
    reason = line.split(": ", 1)[1]
    assert reason.startswith("`") and reason.endswith("`")
    assert "`" not in reason[1:-1]
    assert "@x" in reason
