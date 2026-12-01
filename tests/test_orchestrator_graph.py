import json
from collections import defaultdict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from orchestrator.graph import build_graph
from orchestrator.ports import AgentResult

TASK = {"id": "001", "path": "tasks/001-shorten.md", "blocked_by": []}
SPEC = "docs/factory/short/spec.md"
DEFAULTS = {
    ("po", "spec"): {"questions": [], "spec_path": SPEC},
    ("po", "tasks"): {"tasks": [TASK]},
    ("qa", "tests"): {},
    ("qa", "mutation"): {},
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
                 invalid=()):
        self.agents = {key: list(value) for key, value in (agents or {}).items()}
        self.queues = {"check": list(check), "verify": list(verify),
                       "mutation": list(mutation), "pr": list(pr), "changed": list(changed)}
        self.calls = []
        self.commits = []
        self.contexts = defaultdict(list)
        self.last_role = None
        self.mutation_tasks = []
        self.invalid = set(invalid)

    def _next(self, name, default):
        queue = self.queues[name]
        return queue.pop(0) if queue else default

    def run_agent(self, role, stage, context):
        self.calls.append(f"{role}/{stage}")
        self.contexts[f"{role}/{stage}"].append(context)
        self.last_role = role
        queue = self.agents.get((role, stage))
        output = queue.pop(0) if queue else reply(role, stage)
        return AgentResult(output=output, tokens=10)

    def invalid_files(self, project, paths):
        return [path for path in paths if path in self.invalid]

    def check_new_tests_fail(self, project, task):
        self.calls.append("check")
        return self._next("check", (True, {"failed": 1}))

    def verify_code(self, project, task):
        self.calls.append("verify")
        return self._next("verify", (True, {"passed": 1}))

    def mutation_score(self, project, task):
        self.calls.append("mutation")
        self.mutation_tasks.append(task)
        return self._next("mutation", 0.9)

    def surviving_mutants(self, project, task):
        self.calls.append("survivors")
        return [{"name": "m_1", "diff": "- a\n+ b"}]

    def start_branch(self, project, name):
        self.calls.append(f"branch {name}")

    def changed_paths(self, project):
        self.calls.append("changed_paths")
        default = ["app.py"] if self.last_role == "developer" else ["tests/test_app.py"]
        return self._next("changed", default)

    def commit(self, project, message, paths):
        self.calls.append(f"commit {message}")
        self.commits.append((message, paths))

    def open_pr(self, project, branch, task):
        self.calls.append(f"pr {branch}")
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


def test_closed_pr_escalates():
    ports = FakePorts(pr=["closed"])
    state, _ = run(ports)
    assert state["status"] == "escalated"
    assert "closed" in state["reason"]


def test_tasks_run_in_blocked_by_order():
    ports = FakePorts(agents={("po", "tasks"): [two_tasks(first_blocked_by=["002"])]})
    state, _ = run(ports)
    assert state["status"] == "done"
    branches = [call for call in ports.calls if call.startswith("branch")]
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


def test_nothing_is_pushed_before_push_gate_accept():
    ports = FakePorts()
    graph = build_graph(ports, InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}
    result = graph.invoke({"project": "/p", "feature": "short", "request": "r"}, config)
    while result["__interrupt__"][0].value["gate"] != "push":
        result = graph.invoke(Command(resume=ACCEPT), config)
    assert not any(call.startswith("pr ") for call in ports.calls)
    graph.invoke(Command(resume=ACCEPT), config)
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
    assert qa_report == {"mutation_score": 0.5, "survivors": [{"name": "m_1", "diff": "- a\n+ b"}]}
    for context in ports.contexts["developer/code"]:
        assert "survivors" not in json.dumps(context)
        assert "mutation_score" not in json.dumps(context)
    assert count(ports, "developer/code") == 2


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
