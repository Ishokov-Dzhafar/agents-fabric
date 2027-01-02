import json
from collections import defaultdict

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from application.agent import AgentError, ErrorCategory
from application.graph import SANDBOX_STAGES, build_graph, replay_command
from application.ports import BranchSwitchError, SandboxError
from domain.replies import ReplyError
from infrastructure.local_ports import AgentResult

TASK = {"id": "001", "path": "tasks/001-shorten.md", "blocked_by": []}
SPEC = "docs/factory/short/spec.md"
DEFAULTS = {
    ("po", "spec"): {"questions": [], "spec_path": SPEC},
    ("po", "tasks"): {"tasks": [TASK]},
    ("qa", "tests"): {},
    ("qa", "mutation"): {"equivalent": []},
    ("qa", "acceptance"): {"defects": []},
    ("developer", "code"): {"dispute": None, "dependency": None},
    ("reviewer", "review"): {"verdict": "approve", "blocking": [], "non_blocking": []},
}


def reply(role, stage, **changes):
    """A valid reply of (role, stage) with some values changed."""
    return {"summary": "done", **DEFAULTS[(role, stage)], **changes}


def asks(*questions):
    return reply("po", "spec", questions=list(questions), spec_path=None)


def two_tasks(first_blocked_by=()):
    return reply("po", "tasks", tasks=[
        {"id": "001", "path": "tasks/001-a.md", "blocked_by": list(first_blocked_by)},
        {"id": "002", "path": "tasks/002-b.md", "blocked_by": []}])


class FakePorts:
    """Scripted ports: each queue is consumed in order, then the happy default is used."""

    def __init__(self, agents=None, check=(), verify=(), mutation=(), pr=(), changed=(),
                 invalid=(), po_changed=(), reviewer_changed=(), tree=None, branch=None, switch=(),
                 gap=()):
        self.agents = {key: list(value) for key, value in (agents or {}).items()}
        self.queues = {"check": list(check), "verify": list(verify),
                       "mutation": list(mutation), "pr": list(pr), "changed": list(changed),
                       "honoured": [], "switch": list(switch), "gap": list(gap),
                       "po": list(po_changed), "reviewer": list(reviewer_changed)}
        self.snapshotted = set()
        self.tree = dict(tree or {})  # what snapshot() sees: {path: content hash}
        self.calls = []
        self.sandbox_checks = []
        self.commits = []
        self.contexts = defaultdict(list)
        self.last_role = None
        self.mutation_tasks = []
        self.gap_asked = []
        self.invalid = set(invalid)
        self.branch = branch  # the project's checked-out branch if it is not the default one
        self.bases, self.diff_bases, self.pr_bases = [], [], []
        self.switched = []
        self.verify_stages = []

    def check_sandbox(self, project):
        self.sandbox_checks.append(project)

    def _next(self, name, default):
        queue = self.queues[name]
        item = queue.pop(0) if queue else default
        if isinstance(item, Exception):  # a scripted failure of the port
            raise item
        return item

    def _write(self, role):
        """The next scripted writes of a PO or Reviewer run. "-path": it leaves the snapshot
        (removed or restored); "!path": a committed file is deleted (listed without a hash)."""
        for path in self._next(role, []) if role in ("po", "reviewer") else []:
            if path.startswith("-"):
                del self.tree[path[1:]]
            elif path.startswith("!"):
                self.tree[path[1:]] = None
            else:
                self.tree[path] = f"written by call {len(self.calls)}"

    def snapshot(self, project):
        self.calls.append("snapshot")
        self.snapshotted.add(project)
        return dict(self.tree)

    def run_agent(self, role, stage, context):
        self.calls.append(f"{role}/{stage}")
        self.contexts[f"{role}/{stage}"].append(context)
        self.last_role = role
        self._write(role)
        queue = self.agents.get((role, stage))
        output = queue.pop(0) if queue else reply(role, stage)
        if isinstance(output, Exception):  # a scripted failure of the call
            raise output
        return AgentResult(output=output, tokens=10)

    def invalid_files(self, project, paths):
        return [path for path in paths if path in self.invalid]

    def check_new_tests_fail(self, project, task):
        self.calls.append("check")
        return self._next("check", (True, {"failed": 1}))

    def verify_code(self, project, task, stage):
        self.calls.append("verify")
        self.verify_stages.append(stage)
        return self._next("verify", (True, {"passed": 1}))

    def acceptance_report(self, project):
        return {"passed": 1, "failed": 0, "failures": []}

    def mutation_score(self, project, task):
        self.calls.append("mutation")
        self.mutation_tasks.append(task)
        return self._next("mutation", 0.9)

    def surviving_mutants(self, project, task):
        self.calls.append("survivors")
        return [{"name": "m_1", "path": "app/m.py", "line": 3, "fragment": "-a\n+b"}]

    def mutation_gap(self, project, task):
        """The scripted gap of the last mutation run (None: mutmut mutated the changed code)."""
        self.gap_asked.append(task)
        return self._next("gap", None)

    def honoured_equivalents(self, project, task):
        """The approved names the last mutation run honoured: all of them unless scripted."""
        scripted = self.queues.get("honoured")
        return scripted.pop(0) if scripted else list(task.get("equivalent", []))

    def off_default_branch(self, project):
        return self.branch

    def switch_to_default(self, project):
        self.calls.append("switch_to_default")
        self.switched.append(project)
        self._next("switch", None)  # a scripted failure raises
        self.branch = None

    def start_branch(self, project, name, base=None):
        self.calls.append(f"branch {name}")
        self.bases.append(base)

    def switch_branch(self, project, name):
        self.calls.append(f"switch {name}")

    def changed_paths(self, project):
        self.calls.append("changed_paths")
        default = ["app.py"] if self.last_role == "developer" else ["tests/test_app.py"]
        return self._next("changed", default)

    def branch_diff(self, project, branch, base=None):
        self.calls.append("branch_diff")
        self.diff_bases.append(base)
        self.diffed = (project, branch)
        return {"changed_files": ["app.py"], "diff": "+x = 1"}

    def commit(self, project, message, paths):
        self.calls.append(f"commit {message}")
        self.commits.append((message, paths))

    def open_pr(self, project, branch, task, base=None):
        self.calls.append(f"pr {branch}")
        self.pr_bases.append(base)
        return f"https://github.com/x/y/pull/{task['id']}"

    def pr_status(self, project, branch):
        self.calls.append("pr_status")
        return self._next("pr", "merged")


ACCEPT = {"decision": "accept", "comment": ""}


def run(ports, replies=None):
    """Run to the end. replies maps a gate name to a list of resume values; default accept."""
    replies = {key: list(value) for key, value in (replies or {}).items()}
    graph = build_graph(ports, InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}
    gates = []
    ports.payloads = []
    result = graph.invoke({"project": "/p", "feature": "short", "request": "make it"}, config)
    while "__interrupt__" in result:
        payload = result["__interrupt__"][0].value
        gate = payload.get("gate")
        gates.append(gate)
        assert len(gates) < 50, f"stuck at a gate: {gates[-3:]}"
        ports.payloads.append(payload)
        queue = replies.get(gate)
        result = graph.invoke(Command(resume=queue.pop(0) if queue else ACCEPT), config)
    return result, gates


def count(ports, call):
    return ports.calls.count(call)


def test_happy_path_single_task_done():
    ports = FakePorts()
    state, gates = run(ports)
    assert state["status"] == "done"
    assert gates == ["spec", "tasks", "tests", "code", "review", "push", "merge", "acceptance"]
    assert state["merged"] == ["001"]
    assert "branch factory/short-001" in ports.calls
    assert ports.calls.index("commit 001: tests") < ports.calls.index("commit 001: code")
    assert "pr factory/short-001" in ports.calls


def test_po_questions_loop_until_spec():
    ports = FakePorts(agents={("po", "spec"): [asks("Which DB?")]})
    state, gates = run(ports, {"questions": [{"answer": "SQLite"}]})
    assert gates[:2] == ["questions", "spec"]
    assert count(ports, "po/spec") == 2
    assert ports.contexts["po/spec"][1]["answers"] == [
        {"questions": ["Which DB?"], "answer": "SQLite"}]
    assert state["status"] == "done"


def test_reply_without_an_answer_asks_the_questions_again():
    ports = FakePorts(agents={("po", "spec"): [asks("Which DB?")]})
    state, gates = run(ports, {"questions": [ACCEPT, {"answer": "SQLite"}]})
    assert gates[:3] == ["questions", "questions", "spec"]
    assert count(ports, "po/spec") == 2
    assert ports.contexts["po/spec"][1]["answers"] == [
        {"questions": ["Which DB?"], "answer": "SQLite"}]
    assert state["status"] == "done"


def test_po_questions_after_three_answered_rounds_escalate():
    ports = FakePorts(agents={("po", "spec"): [asks("Q1?"), asks("Q2?"), asks("Q3?"), asks("Q4?")]})
    answer = {"answer": "yes"}
    state, gates = run(ports, {"questions": [answer, answer, answer]})
    assert state["status"] == "escalated"
    assert "question" in state["reason"]
    assert gates == ["questions"] * 3
    assert count(ports, "po/spec") == 4


def test_po_may_ask_in_three_rounds_and_then_write_the_spec():
    ports = FakePorts(agents={("po", "spec"): [asks("Q1?"), asks("Q2?"), asks("Q3?")]})
    answer = {"answer": "yes"}
    state, gates = run(ports, {"questions": [answer, answer, answer]})
    assert state["status"] == "done"
    assert gates[:4] == ["questions"] * 3 + ["spec"]


def test_rework_reruns_only_that_stage_without_attempt_cost():
    ports = FakePorts()
    rework = {"decision": "rework", "comment": "rename it"}
    state, _ = run(ports, {"code": [rework, rework, rework]})
    assert state["status"] == "done"
    assert count(ports, "developer/code") == 4
    assert count(ports, "qa/tests") == 1
    assert ports.contexts["developer/code"][1]["comment"] == "rename it"
    assert ports.contexts["developer/code"][0].get("comment") is None


def test_agent_node_not_rerun_when_gate_resumes():
    ports = FakePorts()
    run(ports)
    assert count(ports, "po/spec") == 1
    assert count(ports, "po/tasks") == 1
    assert count(ports, "qa/tests") == 1
    assert count(ports, "developer/code") == 1
    assert count(ports, "reviewer/review") == 1
    assert count(ports, "qa/acceptance") == 1


def test_qa_attempts_exhausted_escalates():
    bad = (False, {"error": "already green"})
    ports = FakePorts(check=[bad, bad, bad])
    state, gates = run(ports)
    assert state["status"] == "escalated"
    assert "qa_tests" in state["reason"]
    assert count(ports, "qa/tests") == 3
    assert ports.contexts["qa/tests"][1]["report"] == {"error": "already green"}
    assert "tests" not in gates


def test_developer_three_failed_verifies_escalates():
    bad = (False, {"passed": 0, "failed": 2})
    ports = FakePorts(verify=[bad, bad, bad])
    state, _ = run(ports)
    assert state["status"] == "escalated"
    assert "developer" in state["reason"]
    assert count(ports, "developer/code") == 3
    assert ports.contexts["developer/code"][1]["report"] == {"passed": 0, "failed": 2}


def test_developer_context_has_no_qa_report():
    ports = FakePorts(check=[(False, {"source": "def test_x(): ..."}), (True, {"failed": 1})])
    run(ports)
    assert ports.contexts["developer/code"][0].get("report") is None


def test_dispute_escalates_without_attempt_cost():
    ports = FakePorts(agents={("developer", "code"): [
        reply("developer", "code", dispute="test_x is wrong")]})
    state, _ = run(ports)
    assert state["status"] == "escalated"
    assert "test_x is wrong" in state["reason"]
    assert state["attempts"]["developer"] == 1
    assert count(ports, "verify") == 0


def test_dependency_escalates():
    ports = FakePorts(agents={("developer", "code"): [
        reply("developer", "code", dependency="httpx")]})
    state, _ = run(ports)
    assert state["status"] == "escalated"
    assert "httpx" in state["reason"]


def test_low_mutation_goes_to_qa_then_back_to_mutation():
    ports = FakePorts(mutation=[0.5, 0.9])
    state, gates = run(ports)
    assert state["status"] == "done"
    assert count(ports, "qa/mutation") == 1
    assert count(ports, "mutation") == 2
    assert count(ports, "developer/code") == 1
    assert "mutation_tests" in gates
    assert "commit 001: mutation tests" in ports.calls


def test_the_code_check_is_told_which_stage_it_serves():
    ports = FakePorts(mutation=[0.5, 0.9])
    run(ports)
    assert ports.verify_stages == ["developer", "qa_mutation"]


def test_mutation_test_failing_on_code_goes_to_developer():
    ports = FakePorts(mutation=[0.5, 0.9],
                      verify=[(True, {}), (False, {"failed": 1}), (True, {})])
    state, _ = run(ports)
    assert state["status"] == "done"
    assert count(ports, "developer/code") == 2
    assert state["attempts"]["developer"] == 2


def test_mutation_attempts_exhausted_escalates():
    ports = FakePorts(mutation=[0.1, 0.1, 0.1, 0.1])
    state, _ = run(ports)
    assert state["status"] == "escalated"
    assert "qa_mutation" in state["reason"]
    assert count(ports, "qa/mutation") == 3


def test_reviewer_blocking_costs_developer_attempt():
    ports = FakePorts(agents={("reviewer", "review"): [
        reply("reviewer", "review", blocking=["no EC-2"], verdict="changes_requested")]})
    state, _ = run(ports)
    assert state["status"] == "done"
    assert count(ports, "developer/code") == 2
    assert state["attempts"]["developer"] == 2
    assert ports.contexts["developer/code"][1]["report"] == {"blocking": ["no EC-2"]}


def test_ci_red_goes_to_developer():
    ports = FakePorts(pr=["ci_red", "merged"])
    state, gates = run(ports)
    assert state["status"] == "done"
    assert count(ports, "developer/code") == 2
    assert gates.count("merge") == 2


def test_open_pr_waits_again():
    ports = FakePorts(pr=["open", "merged"])
    state, gates = run(ports)
    assert state["status"] == "done"
    assert gates.count("merge") == 2
    assert count(ports, "developer/code") == 1


REWORK = {"decision": "rework", "comment": "rename it"}


def test_rework_on_the_pr_returns_to_the_developer_on_the_task_branch():
    ports = FakePorts(pr=["open", "merged"])
    state, gates = run(ports, {"merge": [REWORK]})
    assert state["status"] == "done"
    assert gates.count("merge") == 2
    first, second = ports.contexts["developer/code"]
    assert (first.get("comment"), second["comment"], second["report"]) == (None, "rename it", None)
    assert state["attempts"]["developer"] == 1
    again = ports.calls[ports.calls.index("pr_status"):]
    assert again.index("switch factory/short-001") < again.index("developer/code")
    for check in ("verify", "mutation", "reviewer/review", "pr factory/short-001"):
        assert count(ports, check) == 2
    assert count(ports, "branch factory/short-001") == 1


@pytest.mark.parametrize("status, done", [("merged", "done"), ("closed", "escalated")])
def test_rework_of_a_finished_pr_does_what_accept_does(status, done):
    ports = FakePorts(pr=[status])
    state, _ = run(ports, {"merge": [REWORK]})
    assert state["status"] == done
    assert count(ports, "developer/code") == 1
    assert not [call for call in ports.calls if call.startswith("switch")]


def test_rework_of_a_red_pr_gives_the_developer_the_ci_report():
    ports = FakePorts(pr=["ci_red", "merged"])
    state, _ = run(ports, {"merge": [REWORK]})
    assert state["status"] == "done"
    context = ports.contexts["developer/code"][1]
    assert context["comment"] == "rename it"
    assert context["report"] == {"ci": "red", "pr": "https://github.com/x/y/pull/001"}
    assert state["attempts"]["developer"] == 1


def test_rework_on_the_pr_works_after_the_last_developer_attempt():
    ports = FakePorts(verify=[(False, {}), (False, {})], pr=["open", "merged"])
    state, _ = run(ports, {"merge": [REWORK]})
    assert state["status"] == "done"
    assert count(ports, "developer/code") == 4
    assert state["attempts"]["developer"] == 3


def test_closed_pr_escalates():
    ports = FakePorts(pr=["closed"])
    state, _ = run(ports)
    assert state["status"] == "escalated"
    assert "closed" in state["reason"]


def test_tasks_run_in_blocked_by_order():
    ports = FakePorts(agents={("po", "tasks"): [two_tasks(first_blocked_by=["002"])]})
    state, _ = run(ports)
    assert state["status"] == "done"
    branches = [call for call in ports.calls if call.startswith("branch ")]
    assert branches == ["branch factory/short-002", "branch factory/short-001"]
    assert state["merged"] == ["002", "001"]


def test_unsatisfiable_blocked_by_escalates():
    tasks = [{"id": "001", "path": "tasks/001-a.md", "blocked_by": ["009"]}]
    ports = FakePorts(agents={("po", "tasks"): [reply("po", "tasks", tasks=tasks)]})
    state, _ = run(ports)
    assert state["status"] == "escalated"


def test_acceptance_defects_become_new_tasks():
    defect = {"path": "tasks/002-bug.md", "blocked_by": []}
    ports = FakePorts(agents={("qa", "acceptance"): [
        reply("qa", "acceptance", defects=[defect])]})
    state, gates = run(ports)
    assert state["status"] == "done"
    assert [task["id"] for task in state["tasks"]] == ["001", "002"]
    assert state["merged"] == ["001", "002"]
    assert "branch factory/short-002" in ports.calls
    assert gates.count("acceptance") == 2


def test_attempts_reset_per_task():
    bad = (False, {})
    ports = FakePorts(agents={("po", "tasks"): [two_tasks()]},
                      verify=[bad, bad, (True, {}), bad, bad, (True, {})])
    state, _ = run(ports)
    assert state["status"] == "done"


def test_usage_accumulated_per_stage():
    ports = FakePorts(verify=[(False, {}), (True, {})])
    state, _ = run(ports)
    assert state["usage"]["code"] == 20
    assert state["usage"]["spec"] == 10
    assert state["usage"]["review"] == 10


def test_commits_stage_exactly_the_checked_paths_once():
    ports = FakePorts()
    run(ports)
    assert ports.commits == [
        ("short: spec and tasks", [SPEC, "tasks/001-shorten.md"]),
        ("001: tests", ["tests/test_app.py"]),
        ("001: code", ["app.py"]),
    ]
    assert count(ports, "changed_paths") == 2


def test_spec_and_tasks_committed_after_branch_of_first_task():
    ports = FakePorts()
    run(ports)
    assert ports.calls.index("branch factory/short-001") < ports.calls.index(
        "commit short: spec and tasks")


def test_qa_changing_non_test_path_is_a_new_qa_attempt():
    ports = FakePorts(changed=[["tests/test_app.py", "app.py"]])
    state, _ = run(ports)
    assert state["status"] == "done"
    assert count(ports, "qa/tests") == 2
    assert ports.contexts["qa/tests"][1]["report"] == {"offending_paths": ["app.py"]}
    assert ("001: tests", ["tests/test_app.py"]) in ports.commits


def test_developer_changing_test_or_protected_path_is_a_new_attempt():
    ports = FakePorts(changed=[["tests/test_app.py"], ["app.py", "tests/conftest.py",
                                                      "pyproject.toml"]])
    state, _ = run(ports)
    assert state["status"] == "done"
    assert count(ports, "developer/code") == 2
    assert ports.contexts["developer/code"][1]["report"] == {
        "offending_paths": ["tests/conftest.py", "pyproject.toml"]}
    assert state["attempts"]["developer"] == 2


def test_empty_change_set_at_commit_is_a_violation():
    ports = FakePorts(changed=[["tests/test_app.py"], []])
    state, _ = run(ports)
    assert state["status"] == "done"
    assert count(ports, "developer/code") == 2
    assert ports.contexts["developer/code"][1]["report"]["offending_paths"] == []
    assert "error" in ports.contexts["developer/code"][1]["report"]


def test_mutation_tests_changing_non_test_path_is_a_new_qa_attempt():
    ports = FakePorts(mutation=[0.5, 0.9],
                      changed=[["tests/test_app.py"], ["app.py"], ["app.py"],
                               ["tests/test_more.py"]])
    state, _ = run(ports)
    assert state["status"] == "done"
    assert count(ports, "qa/mutation") == 2
    assert ("001: mutation tests", ["tests/test_more.py"]) in ports.commits


def test_developer_workspace_violations_fail_the_attempt():
    ports = FakePorts(agents={("developer", "code"): [
        reply("developer", "code", violations=["tests/test_app.py"])]})
    state, _ = run(ports)
    assert state["status"] == "done"
    assert count(ports, "developer/code") == 2
    assert ports.contexts["developer/code"][1]["report"] == {
        "violations": ["tests/test_app.py"]}


def test_push_gate_rework_goes_to_developer_without_attempt_cost():
    ports = FakePorts()
    state, gates = run(ports, {"push": [{"decision": "rework", "comment": "split it"}]})
    assert state["status"] == "done"
    assert count(ports, "developer/code") == 2
    assert state["attempts"]["developer"] == 1
    assert ports.contexts["developer/code"][1]["comment"] == "split it"
    assert gates.count("push") == 2


def drive_to(ports, gate):
    """Accept every gate up to `gate`. Returns (resume, the gate waiting after the resume)."""
    graph = build_graph(ports, InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}

    def waiting(step):
        return graph.invoke(step, config)["__interrupt__"][0].value["gate"]

    def resume(value):
        return waiting(Command(resume=value))

    current = waiting({"project": "/p", "feature": "short", "request": "r"})
    for _ in range(50):
        if current == gate:
            return resume
        current = resume(ACCEPT)
    raise AssertionError(f"gate {gate} not reached")


def test_nothing_is_pushed_before_push_gate_accept():
    ports = FakePorts()
    resume = drive_to(ports, "push")
    assert not any(call.startswith("pr ") for call in ports.calls)
    resume(ACCEPT)
    assert "pr factory/short-001" in ports.calls


@pytest.mark.parametrize("typo", [{"decision": "rewrok"}, {"decision": "reject"},
                                  {"decision": "Accept"}, {"answer": "x"}])
def test_only_exact_accept_or_rework_leaves_a_gate(typo):
    ports = FakePorts()
    resume = drive_to(ports, "spec")
    assert resume(typo) == "spec"
    assert count(ports, "po/spec") == 1
    assert resume(ACCEPT) == "tasks"


def test_misspelled_reply_at_push_gate_opens_no_pr():
    ports = FakePorts()
    resume = drive_to(ports, "push")
    assert resume({"decision": "rewrok", "comment": "split it"}) == "push"
    assert not any(call.startswith("pr ") for call in ports.calls)
    assert resume(ACCEPT) == "merge"
    assert "pr factory/short-001" in ports.calls


def test_defect_task_files_are_committed_on_their_branch():
    defect = {"path": "tasks/002-bug.md", "blocked_by": []}
    ports = FakePorts(agents={("qa", "acceptance"): [
        reply("qa", "acceptance", defects=[defect])]})
    run(ports)
    assert ("short: spec and tasks", ["tasks/002-bug.md"]) in ports.commits


def test_path_check_runs_before_the_gate():
    ports = FakePorts(changed=[["tests/test_app.py", "app.py"]])
    _, gates = run(ports)
    assert gates.count("tests") == 1
    first_qa = ports.calls.index("qa/tests")
    second_qa = ports.calls.index("qa/tests", first_qa + 1)
    assert first_qa < ports.calls.index("changed_paths") < second_qa


def test_gate_payload_shows_checked_paths_and_commit_uses_them():
    ports = FakePorts(changed=[["tests/test_a.py", "tests/test_b.py"], ["app.py", "lib.py"]])
    run(ports)
    shown = {p["gate"]: p.get("paths") for p in ports.payloads}
    assert shown["tests"] == ["tests/test_a.py", "tests/test_b.py"]
    assert shown["code"] == ["app.py", "lib.py"]
    assert ("001: tests", ["tests/test_a.py", "tests/test_b.py"]) in ports.commits
    assert ("001: code", ["app.py", "lib.py"]) in ports.commits


def test_rework_at_gate_runs_the_check_again():
    ports = FakePorts()
    rework = {"decision": "rework", "comment": "again"}
    run(ports, {"code": [rework, rework]})
    assert count(ports, "changed_paths") == 4
    assert count(ports, "commit 001: code") == 1


def test_second_task_branch_starts_after_first_merge():
    ports = FakePorts(agents={("po", "tasks"): [two_tasks()]})
    run(ports)
    first_merge = ports.calls.index("pr_status")
    assert ports.calls.index("branch factory/short-002") > first_merge
    assert ports.calls.index("branch factory/short-001") < first_merge


def test_survivors_go_to_qa_only_never_to_developer():
    ports = FakePorts(mutation=[0.5, 0.9],
                      verify=[(True, {}), (False, {"failed": 1}), (True, {})])
    run(ports)
    qa_report = ports.contexts["qa/mutation"][0]["report"]
    assert qa_report == {"mutation_score": 0.5, "survivors": [
        {"name": "m_1", "path": "app/m.py", "line": 3, "fragment": "-a\n+b"}]}
    for context in ports.contexts["developer/code"]:
        assert "survivors" not in json.dumps(context)
        assert "mutation_score" not in json.dumps(context)
    assert count(ports, "developer/code") == 2


def test_survivors_stay_with_qa_when_it_writes_nothing_and_retries():
    ports = FakePorts(mutation=[0.5, 0.9],
                      changed=[["tests/test_app.py"], ["app.py"], [], ["tests/test_app.py"]])
    run(ports)
    first, second = ports.contexts["qa/mutation"]
    assert second["report"]["mutation_score"] == first["report"]["mutation_score"] == 0.5
    assert second["report"]["survivors"] == first["report"]["survivors"]
    assert second["report"]["error"] == "nothing was written"
    for context in ports.contexts["developer/code"]:
        assert "survivors" not in json.dumps(context)


def test_survivors_are_fetched_only_when_below_threshold():
    ports = FakePorts()
    run(ports)
    assert count(ports, "survivors") == 0


def test_mutation_gets_changed_source_paths_of_the_task():
    ports = FakePorts(changed=[["tests/test_app.py"], ["app.py", "lib/util.py"]])
    run(ports)
    assert ports.mutation_tasks[0]["sources"] == ["app.py", "lib/util.py"]
    assert ports.mutation_tasks[0]["id"] == "001"


def test_sources_reset_per_task_and_union_over_code_commits():
    ports = FakePorts(agents={("po", "tasks"): [two_tasks()]},
                      changed=[["tests/t1.py"], ["one.py"], ["tests/t2.py"], ["two.py"]])
    run(ports)
    assert [t["sources"] for t in ports.mutation_tasks] == [["one.py"], ["two.py"]]


REWORKS = {"spec": "po/spec", "tasks": "po/tasks", "tests": "qa/tests", "code": "developer/code",
           "mutation_tests": "qa/mutation", "review": "reviewer/review", "push": "developer/code",
           "acceptance": "qa/acceptance"}


@pytest.mark.parametrize("gate, call", REWORKS.items())
def test_rework_at_each_gate_reruns_that_stage_without_attempt_cost(gate, call):
    ports = FakePorts(mutation=[0.5, 0.9])
    state, gates = run(ports, {gate: [{"decision": "rework", "comment": "again"}]})
    assert state["status"] == "done"
    assert gates.count(gate) == 2
    assert count(ports, call) == 2
    assert ports.contexts[call][1]["comment"] == "again"
    assert set(state["attempts"].values()) == {1}


def test_rework_comment_is_not_passed_to_the_next_stage():
    ports = FakePorts()
    run(ports, {"spec": [{"decision": "rework", "comment": "shorter"}]})
    assert ports.contexts["po/tasks"][0]["comment"] is None


def test_rework_without_a_comment_passes_an_empty_one():
    ports = FakePorts()
    run(ports, {"spec": [{"decision": "rework"}]})
    assert ports.contexts["po/spec"][1]["comment"] == ""


def test_mutation_score_at_threshold_passes():
    ports = FakePorts(mutation=[0.8])
    state, _ = run(ports)
    assert state["status"] == "done"
    assert count(ports, "qa/mutation") == 0


GAP = {"reason": "outside source_paths of [tool.mutmut]: app.py", "files": ["app.py"]}


def test_a_mutation_gap_stops_the_run_at_its_gate_with_reason_and_files():
    ports = FakePorts(mutation=[0.0], gap=[GAP])
    state, gates = run(ports)
    assert gates[gates.index("code") + 1] == "mutation_gap"
    payload = ports.payloads[gates.index("mutation_gap")]
    assert payload["summary"] == GAP
    assert payload["takes"] == ["accept", "rework"]
    assert ports.gap_asked and ports.gap_asked[0]["id"] == "001"
    assert count(ports, "qa/mutation") == 0  # the score is ignored when there is a gap


def test_accepting_a_mutation_gap_gives_the_reviewer_no_score_and_goes_on():
    ports = FakePorts(mutation=[0.0], gap=[GAP])
    state, gates = run(ports)
    assert state["status"] == "done"
    assert gates.count("mutation_gap") == 1
    assert gates[gates.index("mutation_gap") + 1] == "review"
    assert ports.contexts["reviewer/review"][0]["mutation_score"] is None


def test_reworking_a_mutation_gap_calls_the_developer_with_the_comment_for_free():
    ports = FakePorts(mutation=[0.0, 0.9], gap=[GAP])
    state, gates = run(ports, {"mutation_gap": [{"decision": "rework", "comment": "move it"}]})
    assert state["status"] == "done"
    assert count(ports, "developer/code") == 2
    assert ports.contexts["developer/code"][1]["comment"] == "move it"
    assert state["attempts"]["developer"] == 1  # no attempt is spent
    assert gates.count("mutation_gap") == 1  # the second run found no gap
    assert ports.contexts["reviewer/review"][0]["mutation_score"] == 0.9


def test_no_gap_and_a_good_score_never_opens_the_mutation_gap_gate():
    ports = FakePorts(mutation=[0.9])
    state, gates = run(ports)
    assert "mutation_gap" not in gates
    assert ports.gap_asked  # the graph asks after every mutation run
    assert ports.contexts["reviewer/review"][0]["mutation_score"] == 0.9


def test_a_low_score_without_a_gap_still_goes_to_qa():
    ports = FakePorts(mutation=[0.5, 0.9])
    state, gates = run(ports)
    assert "mutation_gap" not in gates
    assert count(ports, "qa/mutation") == 1


def test_the_rework_of_the_mutation_gap_gate_runs_tests_in_the_container():
    assert ("gate_mutation_gap", "rework") in SANDBOX_STAGES


def test_the_accept_of_the_mutation_gap_gate_needs_no_sandbox():
    assert ("gate_mutation_gap", "accept") not in SANDBOX_STAGES


def test_tasks_run_in_id_order_whatever_the_reply_order():
    tasks = two_tasks()["tasks"][::-1]
    ports = FakePorts(agents={("po", "tasks"): [reply("po", "tasks", tasks=tasks)]})
    state, _ = run(ports)
    assert state["merged"] == ["001", "002"]


def defects(*paths):
    return reply("qa", "acceptance", defects=[{"path": p, "blocked_by": []} for p in paths])


def test_each_branch_commits_only_uncommitted_docs():
    ports = FakePorts(agents={("qa", "acceptance"): [
        defects("tasks/002-bug.md"), defects("tasks/003-bug.md")]})
    run(ports)
    docs = [paths for message, paths in ports.commits if message == "short: spec and tasks"]
    assert docs == [[SPEC, "tasks/001-shorten.md"], ["tasks/002-bug.md"], ["tasks/003-bug.md"]]


def test_several_defects_get_consecutive_ids():
    ports = FakePorts(agents={("qa", "acceptance"): [
        defects("tasks/002-bug.md", "tasks/003-bug.md")]})
    state, _ = run(ports)
    assert [task["id"] for task in state["tasks"]] == ["001", "002", "003"]
    assert state["merged"] == ["001", "002", "003"]


@pytest.mark.parametrize("paths", [
    ["tasks/003-gap.md"],
    ["tasks/001-collision.md"],
    ["tasks/003-first.md", "tasks/002-second.md"],
    ["tasks/002-first.md", "tasks/002-second.md"],
    ["tasks/002-first.md", "tasks/004-gap.md"],
])
def test_bad_defect_numbers_leave_tasks_unchanged_and_retry_qa(paths):
    ports = FakePorts(agents={("qa", "acceptance"): [
        defects(*paths), defects("tasks/002-first.md", "tasks/003-second.md")]})
    graph = build_graph(ports, InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}
    result = graph.invoke({"project": "/p", "feature": "short", "request": "make it"}, config)
    with pytest.raises(ReplyError, match="qa/acceptance") as error:
        while "__interrupt__" in result:
            result = graph.invoke(Command(resume=ACCEPT), config)
    assert paths[-1] in str(error.value)
    snapshot = graph.get_state(config)
    assert snapshot.values["tasks"] == [TASK]
    assert snapshot.values["merged"] == ["001"]
    assert snapshot.next == ("acceptance",)
    assert count(ports, "qa/acceptance") == 1

    result = graph.invoke(None, config)
    assert result["__interrupt__"][0].value["gate"] == "acceptance"
    assert count(ports, "qa/acceptance") == 2
    while "__interrupt__" in result:
        result = graph.invoke(Command(resume=ACCEPT), config)
    assert result["merged"] == ["001", "002", "003"]


@pytest.mark.parametrize("path", ["tasks/001-collision.md", "tasks/003-gap.md"])
def test_saved_acceptance_gate_returns_bad_defect_numbers_to_qa(path):
    ports = FakePorts(agents={("qa", "acceptance"): [defects("tasks/002-fixed.md")]})
    graph = build_graph(ports, InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}
    graph.update_state(config, Command(goto="gate_acceptance", update={
        "project": "/p", "feature": "short", "spec_path": SPEC,
        "tasks": [TASK], "merged": ["001"], "summary": defects(path)}), as_node="acceptance")
    graph.invoke(None, config)
    result = graph.invoke(Command(resume=ACCEPT), config)
    assert result["__interrupt__"][0].value["gate"] == "acceptance"
    assert graph.get_state(config).values["tasks"] == [TASK]
    assert graph.get_state(config).values["merged"] == ["001"]
    assert count(ports, "qa/acceptance") == 1
    assert path in ports.contexts["qa/acceptance"][0]["comment"]
    while "__interrupt__" in result:
        result = graph.invoke(Command(resume=ACCEPT), config)
    assert result["tasks"] == [TASK, {
        "id": "002", "path": "tasks/002-fixed.md", "blocked_by": []}]
    assert result["merged"] == ["001", "002"]
    assert result["status"] == "done"


def test_saved_defect_free_acceptance_with_no_tasks_finishes():
    graph = build_graph(FakePorts(), InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}
    graph.update_state(config, Command(goto="gate_acceptance", update={
        "tasks": [], "summary": defects()}), as_node="acceptance")
    graph.invoke(None, config)
    result = graph.invoke(Command(resume=ACCEPT), config)
    assert result["status"] == "done"
    assert result["tasks"] == []


def test_defect_ids_follow_the_highest_task_and_preserve_dependencies():
    tasks = [TASK, {"id": "007", "path": "tasks/007-other.md", "blocked_by": []}]
    first = {"path": "tasks/008-first.md", "blocked_by": ["007"]}
    second = {"path": "tasks/009-second.md", "blocked_by": ["008"]}
    ports = FakePorts(agents={
        ("po", "tasks"): [reply("po", "tasks", tasks=tasks)],
        ("qa", "acceptance"): [reply("qa", "acceptance", defects=[first, second])]})
    state, _ = run(ports)
    assert state["tasks"] == [*tasks, {**first, "id": "008"}, {**second, "id": "009"}]
    assert state["merged"] == ["001", "007", "008", "009"]


def test_mutation_runs_on_sources_of_every_code_commit():
    ports = FakePorts(
        agents={("reviewer", "review"): [
            reply("reviewer", "review", blocking=["x"], verdict="changes_requested")]},
        changed=[["tests/t.py"], ["one.py"], ["two.py"]])
    run(ports)
    assert ports.mutation_tasks[-1]["sources"] == ["one.py", "two.py"]


def test_developer_gets_the_report_of_a_failing_mutation_test():
    ports = FakePorts(mutation=[0.5, 0.9],
                      verify=[(True, {}), (False, {"failed": 1}), (True, {})])
    run(ports)
    assert ports.contexts["developer/code"][1]["report"] == {"failed": 1}


def test_po_gets_the_request_and_all_earlier_answers():
    ports = FakePorts(agents={("po", "spec"): [asks("A?"), asks("B?")]})
    run(ports, {"questions": [{"answer": "a"}, {"answer": "b"}]})
    first, _, last = ports.contexts["po/spec"]
    assert (first["request"], first["answers"]) == ("make it", [])
    assert last["answers"] == [{"questions": ["A?"], "answer": "a"},
                               {"questions": ["B?"], "answer": "b"}]


def test_gate_payloads_show_task_branch_and_check_report():
    ports = FakePorts(mutation=[0.5, 0.9], check=[(True, {"failed": 3})],
                      verify=[(True, {"passed": 1}), (True, {"passed": 2})])
    run(ports)
    shown = {p["gate"]: p for p in ports.payloads}
    for gate, summary in (("tests", {"failed": 3}), ("code", {"passed": 1}),
                          ("mutation_tests", {"passed": 2})):
        assert shown[gate]["summary"] == summary
        assert shown[gate]["task"] == "001"
        assert shown[gate]["branch"] == "factory/short-001"
    assert shown["spec"]["summary"] == reply("po", "spec")
    assert shown["spec"]["task"] is None
    assert shown["review"]["summary"] == reply("reviewer", "review")
    assert shown["review"]["paths"] is None  # no path check here: no stale paths
    assert shown["acceptance"]["task"] is None


def test_questions_and_merge_payloads_show_questions_and_pr():
    ports = FakePorts(agents={("po", "spec"): [asks("DB?")]})
    run(ports, {"questions": [{"answer": "SQLite"}]})
    shown = {p["gate"]: p for p in ports.payloads}
    assert shown["questions"] == {"gate": "questions", "task": None, "questions": ["DB?"],
                                  "takes": ["answer"]}
    assert shown["merge"] == {"gate": "merge", "task": "001",
                              "pr": "https://github.com/x/y/pull/001",
                              "takes": ["accept", "rework"]}


def test_every_gate_payload_lists_the_words_it_takes():
    ports = FakePorts(mutation=[0.5, 0.9], agents={("po", "spec"): [asks("DB?")]})
    run(ports, {"questions": [{"answer": "SQLite"}]})
    takes = {p["gate"]: p["takes"] for p in ports.payloads}
    stage_gates = ["spec", "tasks", "tests", "code", "mutation_tests", "review", "push",
                   "merge", "acceptance"]
    assert takes == {"questions": ["answer"],
                     **{gate: ["accept", "rework"] for gate in stage_gates}}


@pytest.mark.parametrize("word", [{"decision": "reject"}, {"answer": "x"}])
def test_a_word_the_merge_gate_does_not_take_waits_again_without_polling(word):
    ports = FakePorts()
    resume = drive_to(ports, "merge")
    assert resume(word) == "merge"
    assert count(ports, "pr_status") == 0
    assert resume(ACCEPT) == "acceptance"
    assert count(ports, "pr_status") == 1


def test_accept_at_the_questions_gate_waits_again():
    ports = FakePorts(agents={("po", "spec"): [asks("DB?")]})
    resume = drive_to(ports, "questions")
    assert resume(ACCEPT) == "questions"
    assert count(ports, "po/spec") == 1


def test_red_ci_and_closed_pr_name_the_pr():
    url = "https://github.com/x/y/pull/001"
    ports = FakePorts(pr=["ci_red", "closed"])
    state, _ = run(ports)
    assert ports.contexts["developer/code"][1]["report"] == {"ci": "red", "pr": url}
    assert url in state["reason"]


def test_blocked_escalation_names_the_blocked_tasks():
    tasks = [{"id": "001", "path": "tasks/001-a.md", "blocked_by": ["009"]}]
    ports = FakePorts(agents={("po", "tasks"): [reply("po", "tasks", tasks=tasks)]})
    state, _ = run(ports)
    assert "001" in state["reason"] and "blocked" in state["reason"]


BLOCKING = reply("reviewer", "review", blocking=["x"], verdict="changes_requested")


@pytest.mark.parametrize("script, stage, tokens", [
    ({"check": [(False, {})] * 3}, "tests", 30),
    ({"agents": {("developer", "code"): [
        reply("developer", "code", violations=["tests/t.py"])] * 3}}, "code", 30),
    ({"agents": {("developer", "code"): [
        reply("developer", "code", dispute="wrong test")]}}, "code", 10),
    ({"agents": {("reviewer", "review"): [BLOCKING] * 3}}, "review", 30),
])
def test_tokens_are_kept_when_the_run_escalates(script, stage, tokens):
    state, _ = run(FakePorts(**script))
    assert state["status"] == "escalated"
    assert state["usage"][stage] == tokens


def test_agents_get_the_project_spec_and_tasks():
    ports = FakePorts()
    run(ports)
    assert all(c["project"] == "/p" for calls in ports.contexts.values() for c in calls)
    assert ports.contexts["po/tasks"][0]["spec_path"] == SPEC
    for call in ("qa/tests", "developer/code", "reviewer/review"):
        context = ports.contexts[call][0]
        assert context["spec_path"] == SPEC
        assert context["task"]["id"] == "001"
    acceptance = ports.contexts["qa/acceptance"][0]
    assert (acceptance["spec_path"], acceptance["tasks"]) == (SPEC, [TASK])


class RecordingPorts(FakePorts):
    """Records the arguments of every port call that takes the project."""

    def __init__(self, **script):
        super().__init__(**script)
        self.args = defaultdict(list)


def recording(name):
    def method(self, *args, **kwargs):
        self.args[name].append(args)
        return getattr(FakePorts, name)(self, *args, **kwargs)
    return method


PROJECT_PORTS = ("invalid_files", "check_new_tests_fail", "verify_code", "mutation_score",
                 "surviving_mutants", "start_branch", "changed_paths", "commit", "open_pr",
                 "pr_status")  # switch_to_default is called only after the answer main
for _name in PROJECT_PORTS:
    setattr(RecordingPorts, _name, recording(_name))


def test_ports_get_the_project_branch_and_current_task():
    ports = RecordingPorts(mutation=[0.5, 0.9])
    run(ports)
    assert set(ports.args) == set(PROJECT_PORTS)
    assert {args[0] for calls in ports.args.values() for args in calls} == {"/p"}
    for name in ("check_new_tests_fail", "verify_code"):
        assert all(args[1] == TASK for args in ports.args[name])
    for name in ("mutation_score", "surviving_mutants"):
        assert all(args[1]["id"] == "001" for args in ports.args[name])
    reviews = [reply("reviewer", "review")]
    assert ports.args["open_pr"] == [("/p", "factory/short-001", {**TASK, "reviews": reviews})]
    assert ports.args["pr_status"] == [("/p", "factory/short-001")]


ASKED = reply("reviewer", "review", summary="needs EC-2", verdict="changes_requested",
              blocking=["no EC-2"])
FINE = reply("reviewer", "review", summary="looks fine", non_blocking=["rename x"])


def test_the_task_reaching_open_pr_carries_every_review_round_in_order():
    ports = RecordingPorts(agents={("reviewer", "review"): [ASKED, FINE]})
    run(ports)
    ((_, _, task),) = ports.args["open_pr"]
    assert task["reviews"] == [ASKED, FINE]
    assert "review" not in task


def test_open_pr_clears_the_review_history():
    state, _ = run(RecordingPorts(agents={("reviewer", "review"): [ASKED, FINE]}))
    assert state["reviews"] == []


def test_a_reply_of_a_reviewer_that_changed_files_is_not_kept_in_the_history():
    state, _ = run(FakePorts(reviewer_changed=[["stray.py"]]))
    assert state["status"] == "escalated"
    assert not state.get("reviews")


def test_a_review_round_after_a_pr_rework_carries_only_the_new_reply():
    later = reply("reviewer", "review", summary="second look is fine")
    ports = RecordingPorts(agents={("reviewer", "review"): [ASKED, FINE, later]},
                           pr=["open", "merged"])
    state, gates = run(ports, {"merge": [REWORK]})
    first, second = [args[2] for args in ports.args["open_pr"]]
    assert first["reviews"] == [ASKED, FINE]
    assert second["reviews"] == [later]
    assert state["reviews"] == []


def test_bad_path_error_names_the_role_stage_and_reply():
    with pytest.raises(ReplyError) as error:
        run(FakePorts(invalid=[SPEC]))
    message = str(error.value)
    assert "po/spec" in message and '"summary": "done"' in message
    assert f"not a file in the project: {[SPEC]}" in message


# ---- stages that may change nothing else ----

TASK_FILE = TASK["path"]


@pytest.mark.parametrize("stray", ["app.py", "tests/test_app.py",
                                   "docs/factory/other/spec.md", "tasks/template.md"])
def test_po_spec_changing_another_file_stops_the_run(stray):
    ports = FakePorts(po_changed=[[SPEC, stray]])
    state, gates = run(ports)
    assert state["status"] == "escalated" and stray in state["reason"]
    assert SPEC not in state["reason"]
    assert gates == [] and ports.commits == []
    assert state["usage"] == {"spec": 10}


def test_po_asking_questions_may_not_change_files_either():
    ports = FakePorts(agents={("po", "spec"): [asks("DB?")]}, po_changed=[["app.py"]])
    state, gates = run(ports)
    assert state["status"] == "escalated" and gates == []


def test_po_tasks_changing_another_file_stops_the_run():
    ports = FakePorts(po_changed=[[SPEC], [SPEC, TASK_FILE, "app.py"]])
    state, gates = run(ports)
    assert state["status"] == "escalated" and "app.py" in state["reason"]
    assert gates == ["spec"] and ports.commits == []
    assert state["usage"] == {"spec": 10, "tasks": 10}


def test_po_may_change_the_spec_and_task_files():
    ports = FakePorts(po_changed=[[SPEC], [SPEC, TASK_FILE, "tasks/002-more.md"]])
    state, _ = run(ports)
    assert state["status"] == "done"


@pytest.mark.parametrize("review", [
    reply("reviewer", "review"),
    reply("reviewer", "review", verdict="changes_requested", blocking=["app.py:1 EC-01"]),
], ids=["approve", "changes-requested"])
def test_reviewer_changing_a_file_stops_the_run(review):
    ports = FakePorts(agents={("reviewer", "review"): [review]},
                      reviewer_changed=[["app/by_reviewer.py"]])
    state, gates = run(ports)
    assert state["status"] == "escalated" and "app/by_reviewer.py" in state["reason"]
    assert "review" not in gates and "push" not in gates
    assert count(ports, "developer/code") == 1
    assert state["usage"]["review"] == 10
    assert not any(call.startswith("pr ") for call in ports.calls)
    last_commit = max(i for i, call in enumerate(ports.calls) if call.startswith("commit "))
    assert last_commit < ports.calls.index("reviewer/review")


# ---- reviewer inputs ----

def test_reviewer_gets_the_code_report_score_and_branch_diff():
    ports = FakePorts(verify=[(True, {"passed": 7})], mutation=[0.85])
    run(ports)
    context = ports.contexts["reviewer/review"][0]
    assert context["report"] == {"passed": 7}
    assert context["mutation_score"] == 0.85
    assert context["changed_files"] == ["app.py"] and context["diff"] == "+x = 1"
    assert ports.diffed == ("/p", "factory/short-001")
    assert (context["spec_path"], context["task"]) == (SPEC, TASK)
    assert ports.calls.index("commit 001: code") < ports.calls.index("branch_diff")


def test_reviewer_gets_the_check_report_that_follows_the_mutation_tests():
    ports = FakePorts(mutation=[0.5, 0.9], verify=[(True, {"passed": 1}), (True, {"passed": 2})])
    run(ports)
    context = ports.contexts["reviewer/review"][0]
    assert context["report"] == {"passed": 2} and context["mutation_score"] == 0.9


def test_reviewer_gets_the_report_of_the_latest_code_after_a_blocking_review():
    blocked = reply("reviewer", "review", verdict="changes_requested", blocking=["a.py:1 EC-01"])
    ports = FakePorts(agents={("reviewer", "review"): [blocked]},
                      verify=[(True, {"passed": 1}), (True, {"passed": 2})])
    run(ports)
    reports = [context["report"] for context in ports.contexts["reviewer/review"]]
    assert reports == [{"passed": 1}, {"passed": 2}]


# ---- only what the PO or Reviewer changed counts ----

LEFTOVERS = {"notes.txt": "human", "tests/e2e_one/test_e2e.py": "earlier feature", ".env": "key"}


def test_files_that_were_there_before_do_not_stop_a_run():
    ports = FakePorts(tree=LEFTOVERS)
    state, _ = run(ports)
    assert state["status"] == "done"


@pytest.mark.parametrize("write", ["notes.txt", "-.env"], ids=["edited", "removed"])
@pytest.mark.parametrize("role", ["po", "reviewer"])
def test_changing_a_file_that_was_already_there_stops_the_run(role, write):
    ports = FakePorts(tree=LEFTOVERS, **{f"{role}_changed": [[write]]})
    state, _ = run(ports)
    assert state["status"] == "escalated"
    assert state["reason"] == f"{role} changed {'other ' if role == 'po' else ''}files: " \
        f"['{write.lstrip('-')}']"


def retry_after_bad_reply(ports):
    """Accept every gate until a node fails, then run that node again, as `retry` does."""
    graph = build_graph(ports, InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}
    step = {"project": "/p", "feature": "short", "request": "make it"}
    with pytest.raises(ReplyError):
        for _ in range(10):
            graph.invoke(step, config)
            assert graph.get_state(config).interrupts, "the run ended before the bad reply"
            step = Command(resume=ACCEPT)
    return graph.invoke(None, config)


@pytest.mark.parametrize("role,stage", [("po", "spec"), ("po", "tasks"),
                                        ("reviewer", "review")])
def test_retry_does_not_absorb_the_writes_of_the_failed_attempt(role, stage):
    queue = [{}]  # a bad reply; the next one is good
    writes = [["app/stray.py"], []]
    if stage == "tasks":
        writes = [[], ["app/stray.py"], []]
    ports = FakePorts(agents={(role, stage): queue}, **{f"{role}_changed": writes})
    state = retry_after_bad_reply(ports)
    assert state["status"] == "escalated" and "app/stray.py" in state["reason"]
    assert count(ports, f"{role}/{stage}") == 2


@pytest.mark.parametrize("node", ["po_spec", "po_tasks", "reviewer"])
def test_a_thread_saved_without_a_baseline_still_runs_the_stage(node):
    ports = FakePorts(tree=LEFTOVERS)
    graph = build_graph(ports, InMemorySaver())
    start = {"project": "/p", "feature": "short", "request": "make it", "spec_path": SPEC,
             "current": TASK, "branch": "factory/short-001", "attempts": {}, "baseline": None}
    result = graph.invoke(Command(goto=node, update=start), {"configurable": {"thread_id": "t"}},
                          interrupt_before=["gate_spec", "gate_tasks", "gate_review"])
    assert result.get("status") != "escalated"
    assert ports.snapshotted == {"/p"}


@pytest.mark.parametrize("tree,write", [({}, "!app.py"), ({"app.py": None}, "-app.py")],
                         ids=["deleted", "restored"])
@pytest.mark.parametrize("role", ["po", "reviewer"])
def test_deleting_or_restoring_a_committed_file_stops_the_run(role, tree, write):
    ports = FakePorts(tree=tree, **{f"{role}_changed": [[write]]})
    state, _ = run(ports)
    assert state["status"] == "escalated" and "['app.py']" in state["reason"]


def test_the_snapshots_are_of_the_project():
    ports = FakePorts()
    run(ports)
    assert ports.snapshotted == {"/p"}


BASE = {"answer": "base"}
MAIN = {"answer": "main"}


def test_a_project_off_its_default_branch_asks_which_base_to_use():
    ports = FakePorts(branch="feature/x")
    state, gates = run(ports, {"base": [BASE]})
    assert gates[:2] == ["base", "spec"]
    assert ports.payloads[0] == {
        "gate": "base", "task": None, "takes": ["answer"], "choices": ["base", "main"],
        "question": "The project is not on its default branch. Answer base to branch from the "
                    "current branch, or main to branch from the default branch."}
    assert "feature/x" not in str(ports.payloads[0])
    assert ports.calls[:1] == ["snapshot"] and state["status"] == "done"


def test_answer_base_branches_every_task_from_the_current_branch():
    ports = FakePorts(branch="feature/x", agents={("po", "tasks"): [two_tasks()]})
    state, _ = run(ports, {"base": [BASE]})
    assert state["status"] == "done"
    assert ports.bases == ["feature/x", "feature/x"]
    assert ports.diff_bases == ["feature/x", "feature/x"]
    assert ports.pr_bases == ["feature/x", "feature/x"]


def test_answer_main_keeps_the_default_branch_flow():
    ports = FakePorts(branch="feature/x")
    state, _ = run(ports, {"base": [MAIN]})
    assert state["status"] == "done"
    assert ports.bases == [None] and ports.diff_bases == [None] and ports.pr_bases == [None]


def test_answer_main_switches_to_the_default_branch_once_before_the_PO_runs():
    ports = FakePorts(branch="feature/x")
    state, gates = run(ports, {"base": [MAIN]})
    assert state["status"] == "done" and gates[:2] == ["base", "spec"]
    assert ports.switched == ["/p"] and count(ports, "switch_to_default") == 1
    assert ports.calls.index("switch_to_default") < ports.calls.index("po/spec")


def test_answer_base_does_not_switch_branches():
    ports = FakePorts(branch="feature/x")
    run(ports, {"base": [BASE]})
    assert ports.switched == [] and "switch_to_default" not in ports.calls


def test_a_refused_switch_keeps_waiting_with_the_error_and_the_next_main_continues():
    refused = BranchSwitchError("cannot switch to main and pull it")
    ports = FakePorts(branch="feature/x", switch=[refused])
    state, gates = run(ports, {"base": [MAIN, MAIN]})
    assert gates[:3] == ["base", "base", "spec"]
    first, second = ports.payloads[:2]
    assert first.get("error") is None
    assert isinstance(second["error"], str) and second["error"].strip()
    assert {k: v for k, v in second.items() if k != "error"} == {
        k: v for k, v in first.items() if k != "error"}
    assert "po/spec" not in ports.calls[:ports.calls.index("switch_to_default") + 1]
    assert count(ports, "switch_to_default") == 2
    assert state["status"] == "done" and ports.bases == [None]  # not escalated, base None


def test_a_project_on_its_default_branch_is_not_asked():
    ports = FakePorts()
    state, gates = run(ports)
    assert "base" not in gates and ports.bases == [None] and ports.pr_bases == [None]


@pytest.mark.parametrize("wrong", [ACCEPT, {"answer": "develop"}, {"answer": "Base"}])
def test_a_reply_other_than_base_or_main_asks_again(wrong):
    ports = FakePorts(branch="feature/x")
    state, gates = run(ports, {"base": [wrong, BASE]})
    assert gates[:3] == ["base", "base", "spec"]
    assert ports.bases == ["feature/x"]


def drive_to_stage(graph, config, gates):
    """Start and accept every gate in `gates`; return the result of the last invoke."""
    result = graph.invoke({"project": "/p", "feature": "short", "request": "make it"}, config)
    for _ in gates:
        result = graph.invoke(Command(resume=ACCEPT), config)
    return result


def test_a_sandbox_error_in_the_new_tests_check_spends_no_attempt_and_retry_asks_QA_again():
    ports = FakePorts(check=[SandboxError("the docker daemon is not running")])
    graph = build_graph(ports, InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}
    with pytest.raises(SandboxError, match="daemon"):
        drive_to_stage(graph, config, ["spec", "tasks"])
    saved = graph.get_state(config)
    assert saved.next == ("qa_tests",) and saved.values["attempts"] == {"qa_tests": 1}
    assert count(ports, "qa/tests") == 1
    result = graph.invoke(None, config)  # what `retry` does
    assert result["__interrupt__"][0].value["gate"] == "tests"
    assert count(ports, "qa/tests") == 2  # the stage runs again, agent included
    assert graph.get_state(config).values["attempts"] == {"qa_tests": 1}


def test_a_sandbox_error_in_the_code_check_spends_no_attempt_and_retry_asks_the_developer_again():
    ports = FakePorts(verify=[SandboxError("the test image is missing")])
    graph = build_graph(ports, InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}
    with pytest.raises(SandboxError, match="image"):
        drive_to_stage(graph, config, ["spec", "tasks", "tests"])
    saved = graph.get_state(config)
    assert saved.next == ("developer",)
    assert saved.values["attempts"] == {"qa_tests": 1, "developer": 1}
    assert count(ports, "developer/code") == 1
    result = graph.invoke(None, config)
    assert result["__interrupt__"][0].value["gate"] == "code"
    assert count(ports, "developer/code") == 2
    assert graph.get_state(config).values["attempts"] == {"qa_tests": 1, "developer": 1}


def test_every_sandbox_stage_is_a_node_of_the_graph():
    nodes = set(build_graph(FakePorts(), InMemorySaver()).get_graph().nodes)
    assert {node for node, _ in SANDBOX_STAGES} <= nodes


# A provider that hits its limit or is unavailable pauses the run (e5-plan, task 9).
def failed_call(category):
    return AgentError("claude failed (subtype=unknown, api_error_status=None)", None, None,
                      category)


def drive(graph, config, step):
    """Accept every gate until the run ends or fails to wait; the saved state."""
    result = graph.invoke(step, config)
    while "__interrupt__" in result:
        result = graph.invoke(Command(resume=ACCEPT), config)
    return graph.get_state(config).values


START = {"project": "/p", "feature": "short", "request": "make it"}
CONFIG = {"configurable": {"thread_id": "t"}}
PAUSING_STAGES = [
    (("po", "spec"), "po_spec", {}),
    (("po", "tasks"), "po_tasks", {}),
    (("qa", "tests"), "qa_tests", {}),
    (("developer", "code"), "developer", {}),
    (("qa", "mutation"), "qa_mutation", {"mutation": [0.5]}),
    (("reviewer", "review"), "reviewer", {}),
    (("qa", "acceptance"), "acceptance", {}),
]


@pytest.mark.parametrize("category", [ErrorCategory.LIMIT, ErrorCategory.UNAVAILABLE])
@pytest.mark.parametrize("key, node, extra", PAUSING_STAGES)
def test_a_limit_or_an_unavailable_provider_pauses_the_run_at_the_stage(key, node, extra,
                                                                         category):
    ports = FakePorts(agents={key: [failed_call(category)]}, **extra)
    graph = build_graph(ports, InMemorySaver())

    state = drive(graph, CONFIG, START)

    assert state["status"] == "waiting_provider"
    assert state["reason"] == f"provider {category.value}"
    assert state["pause_category"] == category.value
    assert state["resume_at"] == node
    assert graph.get_state(CONFIG).next == ()
    assert graph.get_state(CONFIG).interrupts == ()


def test_a_pause_keeps_the_finished_artifacts_and_the_attempt_counter():
    ports = FakePorts(agents={("developer", "code"): [failed_call(ErrorCategory.LIMIT)]})
    graph = build_graph(ports, InMemorySaver())

    state = drive(graph, CONFIG, START)

    assert state["spec_path"] == SPEC
    assert state["tasks"] == [TASK] and state["current"] == TASK
    assert state["branch"] == "factory/short-001"
    assert state["attempts"] == {"qa_tests": 1, "developer": 1}
    assert state["committed"] == [SPEC, "tasks/001-shorten.md"]
    assert ports.commits == [("short: spec and tasks", [SPEC, "tasks/001-shorten.md"]),
                             ("001: tests", ["tests/test_app.py"])]


@pytest.mark.parametrize("category", [ErrorCategory.AUTH, ErrorCategory.POLICY,
                                      ErrorCategory.FORMAT, ErrorCategory.PAYMENT_REQUIRED, None])
def test_any_other_agent_error_still_fails_the_node_without_pausing(category):
    ports = FakePorts(agents={("developer", "code"): [failed_call(category)]})
    graph = build_graph(ports, InMemorySaver())

    with pytest.raises(AgentError):
        drive(graph, CONFIG, START)

    assert graph.get_state(CONFIG).next == ("developer",)
    assert graph.get_state(CONFIG).values["attempts"] == {"qa_tests": 1, "developer": 1}
    assert graph.get_state(CONFIG).values.get("status") is None


def test_continuing_a_pause_repeats_only_the_unfinished_call_on_the_same_attempt():
    ports = FakePorts(agents={("developer", "code"): [failed_call(ErrorCategory.LIMIT)]})
    graph = build_graph(ports, InMemorySaver())
    paused = drive(graph, CONFIG, START)

    state = drive(graph, CONFIG, replay_command(paused))

    assert state["status"] == "done"
    assert state["resume_at"] is None and state["reason"] is None
    assert count(ports, "developer/code") == 2
    assert ports.contexts["developer/code"][1] == ports.contexts["developer/code"][0]
    assert ports.calls.count("commit 001: tests") == 1
    assert count(ports, "po/spec") == 1 and count(ports, "qa/tests") == 1
    assert [c for c in ports.commits if c[0] == "short: spec and tasks"] == ports.commits[:1]


def test_a_paused_run_continues_after_the_process_restarts(tmp_path):
    path = str(tmp_path / "runs.sqlite")
    first = FakePorts(agents={("qa", "tests"): [failed_call(ErrorCategory.UNAVAILABLE)]})
    with SqliteSaver.from_conn_string(path) as saver:
        paused = drive(build_graph(first, saver), CONFIG, START)
    assert paused["status"] == "waiting_provider"

    second = FakePorts()
    with SqliteSaver.from_conn_string(path) as saver:
        graph = build_graph(second, saver)
        state = drive(graph, CONFIG, replay_command(graph.get_state(CONFIG).values))

    assert state["status"] == "done"
    assert second.calls[0] == "qa/tests"
    assert "po/spec" not in second.calls and "branch factory/short-001" not in second.calls
    assert second.commits[0] == ("001: tests", ["tests/test_app.py"])
    assert state["attempts"]["qa_tests"] == 1


CLAUDE = {"provider": "claude", "client": "claude", "endpoint": None, "restrictions": "e2-v1",
          "roles": {}}
CODEX = {**CLAUDE, "provider": "codex", "client": "codex"}


def test_continuing_a_pause_with_a_profile_replaces_the_saved_one_and_keeps_the_stage():
    ports = FakePorts(agents={("developer", "code"): [failed_call(ErrorCategory.LIMIT)]})
    graph = build_graph(ports, InMemorySaver())
    paused = drive(graph, CONFIG, {**START, "profile": CLAUDE})
    assert paused["profile"] == CLAUDE

    state = drive(graph, CONFIG, replay_command(paused, CODEX))

    assert state["profile"] == CODEX
    assert state["status"] == "done"
    assert count(ports, "developer/code") == 2 and count(ports, "qa/tests") == 1


def test_continuing_a_pause_without_a_profile_keeps_the_saved_one():
    ports = FakePorts(agents={("developer", "code"): [failed_call(ErrorCategory.LIMIT)]})
    graph = build_graph(ports, InMemorySaver())
    paused = drive(graph, CONFIG, {**START, "profile": CLAUDE})

    assert drive(graph, CONFIG, replay_command(paused))["profile"] == CLAUDE


# A task whose behavior earlier tasks already built: QA's new tests are green before any code.
GREEN = (False, {"passed": 7, "failed": 0})
TWO = {("po", "tasks"): [two_tasks()]}
RED = (True, {"failed": 1})
THREE = {("po", "tasks"): [reply("po", "tasks", tasks=[
    {"id": f"00{n}", "path": f"tasks/00{n}-t.md", "blocked_by": []} for n in (1, 2, 3)])]}


class QaChanges(FakePorts):
    """changed_paths by the number of QA runs so far: {n: paths}; else the FakePorts default."""

    def __init__(self, by_qa_run, **kwargs):
        super().__init__(**kwargs)
        self.by_qa_run = by_qa_run

    def changed_paths(self, project):
        runs = self.calls.count("qa/tests")
        if runs in self.by_qa_run and self.last_role == "qa":
            self.calls.append("changed_paths")
            return list(self.by_qa_run[runs])
        return super().changed_paths(project)


def test_green_tests_and_no_changed_path_skip_the_task_without_attempt_or_gate():
    ports = QaChanges({2: []}, check=[RED, GREEN], agents=TWO)
    state, gates = run(ports)
    assert state["status"] == "done"
    assert state["skipped"] == ["002"]
    assert state["merged"] == ["001", "002"]
    assert count(ports, "qa/tests") == 2  # one run for task 001, one for task 002
    assert count(ports, "developer/code") == 1  # only task 001
    assert gates.count("tests") == 1 and gates.count("merge") == 1
    assert "branch factory/short-002" in ports.calls
    assert not any(c == "commit 002: tests" for c in ports.calls)
    assert state["attempts"].get("qa_tests") == 1  # task 002's first attempt: none was spent
    assert state["docs_on_branch"] is False


def test_a_first_task_whose_branch_carries_the_docs_is_never_skipped_and_spends_an_attempt():
    ports = QaChanges({1: []}, check=[GREEN])
    state = drive(build_graph(ports, InMemorySaver()), CONFIG, START)
    assert not state.get("skipped")
    assert count(ports, "qa/tests") == 2
    assert state["attempts"]["qa_tests"] == 2
    assert ports.contexts["qa/tests"][1]["report"] == GREEN[1]
    assert state["docs_on_branch"] is True
    assert state["merged"] == ["001"]


def test_three_green_runs_without_paths_on_the_docs_branch_escalate():
    ports = QaChanges({1: [], 2: [], 3: []}, check=[GREEN] * 3)
    state, gates = run(ports)
    assert state["status"] == "escalated"
    assert count(ports, "qa/tests") == 3 and not state.get("skipped")
    assert "qa_tests" in state["reason"] and state["merged"] == []


def test_the_docs_are_committed_with_the_first_task_only_so_a_later_task_is_skippable():
    ports = QaChanges({2: []}, check=[RED, GREEN], agents=TWO)
    state, _ = run(ports)
    assert [m for m, _ in ports.commits].count("short: spec and tasks") == 1
    assert state["skipped"] == ["002"]


def test_skipped_ids_accumulate_across_tasks():
    ports = QaChanges({2: [], 3: []}, check=[RED, GREEN, GREEN], agents=THREE)
    state, gates = run(ports)
    assert state["status"] == "done"
    assert state["skipped"] == ["002", "003"]
    assert state["merged"] == ["001", "002", "003"]
    assert gates.count("tests") == 1 and count(ports, "developer/code") == 1


def test_a_task_that_is_not_skipped_leaves_skipped_empty_or_absent():
    state, _ = run(FakePorts())
    assert not state.get("skipped")


def test_a_green_run_with_a_closed_hooks_report_is_green_too():
    ports = QaChanges({2: []}, check=[RED, (False, {"passed": 3, "failed": 0,
                                                    "hooks": {"failed": 0}})], agents=TWO)
    state, _ = run(ports)
    assert state["skipped"] == ["002"] and count(ports, "qa/tests") == 2


def test_green_tests_with_changed_paths_go_to_the_tests_gate_flagged_already_green():
    ports = FakePorts(check=[GREEN])
    state, gates = run(ports)
    assert state["status"] == "done"
    assert gates[:3] == ["spec", "tasks", "tests"]
    summary = ports.payloads[2]["summary"]
    assert summary["passed"] == 7 and summary["failed"] == 0
    text = summary["already_green"]
    assert "green" in text and "before" in text and "7" in text
    assert count(ports, "qa/tests") == 1 and state["attempts"]["qa_tests"] == 1
    assert not state.get("skipped")


def test_accepting_already_green_tests_commits_them_and_skips_the_developer():
    ports = FakePorts(check=[GREEN])
    state, gates = run(ports)
    assert state["status"] == "done"
    assert "code" not in gates
    assert gates == ["spec", "tasks", "tests", "review", "push", "merge", "acceptance"]
    assert count(ports, "developer/code") == 0 and count(ports, "verify") == 0
    assert ("001: tests", ["tests/test_app.py"]) in ports.commits
    assert ports.mutation_tasks[0]["sources"] == []  # nothing changed: no mutation gap
    assert count(ports, "reviewer/review") == 1 and "pr factory/short-001" in ports.calls
    assert state["merged"] == ["001"]


def test_reviewer_gets_the_already_green_report_instead_of_the_previous_task_report():
    previous = {"passed": 69, "failed": 0}
    ports = FakePorts(check=[RED, GREEN], verify=[(True, previous)], agents=TWO)

    state, _ = run(ports)

    reports = [context["report"] for context in ports.contexts["reviewer/review"]]
    assert reports == [previous, GREEN[1]]
    assert state["merged"] == ["001", "002"]
    assert count(ports, "developer/code") == 1


@pytest.mark.parametrize("rework", ["blocking-review", "push-rework"])
def test_developer_after_already_green_tests_replaces_the_reviewer_report(rework):
    blocked = reply("reviewer", "review", verdict="changes_requested", blocking=["a.py:1 EC-01"])
    ports = FakePorts(check=[GREEN], verify=[(True, {"passed": 22, "failed": 0})],
                      agents={("reviewer", "review"): [blocked]} if rework == "blocking-review"
                      else {})
    replies = {"push": [{"decision": "rework", "comment": "fix it"}]} if rework == "push-rework" \
        else None

    state, _ = run(ports, replies)

    reports = [context["report"] for context in ports.contexts["reviewer/review"]]
    assert reports == [GREEN[1], {"passed": 22, "failed": 0}]
    assert state["already_green"] is False
    assert count(ports, "developer/code") == 1


def test_the_red_path_sets_already_green_false_and_still_goes_to_the_developer():
    ports = FakePorts()
    state, gates = run(ports)
    assert state["already_green"] is False
    assert "code" in gates and count(ports, "developer/code") == 1
    assert not ports.payloads[2]["summary"].get("already_green")


def test_rework_of_already_green_tests_asks_qa_again_and_recomputes_the_check():
    ports = FakePorts(check=[GREEN])
    state, gates = run(ports, {"tests": [{"decision": "rework", "comment": "test more"}]})
    assert state["status"] == "done"
    assert count(ports, "qa/tests") == 2
    assert ports.contexts["qa/tests"][1]["comment"] == "test more"
    assert state["already_green"] is False  # the second check was red
    assert not ports.payloads[3]["summary"].get("already_green")
    assert gates.count("tests") == 2 and "code" in gates
    assert count(ports, "developer/code") == 1


def test_a_second_green_run_after_rework_is_flagged_again():
    ports = FakePorts(check=[GREEN, GREEN])
    state, gates = run(ports, {"tests": [{"decision": "rework", "comment": "again"}]})
    assert ports.payloads[2]["summary"]["already_green"]
    assert ports.payloads[3]["summary"]["already_green"]
    assert "code" not in gates and count(ports, "developer/code") == 0


def test_a_green_run_with_forbidden_paths_still_fails_the_path_check():
    ports = QaChanges({1: ["tests/test_app.py", "app.py"]}, check=[GREEN])
    state, gates = run(ports)
    assert count(ports, "qa/tests") == 2  # check_tests spent an attempt
    assert state["attempts"]["qa_tests"] == 2
    assert state["already_green"] is False  # the second run is red
    assert gates[2] == "tests"


@pytest.mark.parametrize("report", [
    {"passed": 3, "failed": 0, "hooks": {"failed": 1}},
    {"passed": 0, "failed": 0, "error": "collection failed"},
    {"passed": 3, "failed": 0, "error": "x", "hooks": {"failed": 2}},
], ids=["hook-failed", "error", "error-and-hooks"])
@pytest.mark.parametrize("changed", [[], ["tests/test_app.py"]], ids=["no-paths", "paths"])
def test_a_green_run_with_an_error_or_a_failed_hook_still_spends_an_attempt(report, changed):
    ports = QaChanges({1: changed}, check=[(False, report)])
    state, gates = run(ports)
    assert count(ports, "qa/tests") == 2
    assert ports.contexts["qa/tests"][1]["report"] == report
    assert state["attempts"]["qa_tests"] == 2
    assert not state.get("skipped") and state["merged"] == ["001"]


@pytest.mark.parametrize("report", [
    {"passed": 3, "failed": 0, "hooks": {"failed": 1}},
    {"passed": 0, "failed": 0, "error": "collection failed"},
], ids=["hook-failed", "error"])
@pytest.mark.parametrize("changed", [[], ["tests/test_app.py"]], ids=["no-paths", "paths"])
def test_three_not_ok_runs_that_are_no_clean_green_still_escalate(report, changed):
    ports = QaChanges({1: changed, 2: changed, 3: changed}, check=[(False, report)] * 3)
    state, gates = run(ports)
    assert state["status"] == "escalated"
    assert count(ports, "qa/tests") == 3
    assert "qa_tests" in state["reason"] and "tests" not in gates
    assert not state.get("skipped") and state["merged"] == []


def test_a_red_run_that_is_not_ok_for_a_hook_spends_an_attempt_even_with_no_paths():
    ports = QaChanges({1: []}, check=[(False, {"passed": 0, "failed": 2, "hooks": {"failed": 1}})])
    state, _ = run(ports)
    assert count(ports, "qa/tests") == 2 and not state.get("skipped")


def test_already_green_never_leaks_from_the_previous_task():
    # task 001: green tests with paths, accepted; task 002: green and no paths: skipped at once.
    ports = QaChanges({2: []}, check=[GREEN, GREEN], agents=TWO)
    state, gates = run(ports)
    assert state["status"] == "done"
    assert state["skipped"] == ["002"] and state["merged"] == ["001", "002"]
    assert state["already_green"] is False
    assert state["docs_on_branch"] is False


def test_the_graph_names_exactly_the_nodes_that_wait_for_a_human():
    graph = build_graph(FakePorts(), InMemorySaver())

    assert graph.gates == frozenset({
        "gate_base", "questions", "gate_equivalent", "wait_merge", "gate_spec", "gate_tasks",
        "gate_tests", "gate_code", "gate_mutation_tests", "gate_mutation_gap", "gate_review",
        "gate_push", "gate_acceptance"})


def test_a_profile_applied_by_the_ports_is_saved_and_counts_the_usage_of_the_call():
    """CF-21: the call was made with the applied profile, which the state does not have yet."""
    saved = {"provider": "claude", "roles": {"po": {"model": "claude-old"}}}
    applied = {"provider": "codex", "roles": {"po": {"model": "codex-new"}}}

    class Switched(FakePorts):
        def applied_profile(self):
            return applied

    graph = build_graph(Switched(), InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}

    graph.invoke({"project": "/p", "feature": "short", "request": "make it",
                  "profile": saved}, config)

    values = graph.get_state(config).values
    assert values["profile"] == applied
    [entry] = values["usage_detail"]["spec"]
    assert (entry["provider"], entry["model"]) == ("codex", "codex-new"), entry
