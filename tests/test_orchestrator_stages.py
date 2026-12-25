"""Resume saved stages through the compiled graph with minimal or damaged state."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from test_orchestrator_graph import SPEC, TASK, FakePorts, reply

from application.graph import StateError, build_graph
from application.ports import SandboxError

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
GREEN = (False, {"passed": 2, "failed": 0})
RUNS += [
    # a green run that changed nothing skips the task; `merged` is read to record it
    pytest.param("qa_tests", {"check": [GREEN], "changed": [[]]}, {"merged": []}, "next_task",
                 id="qa_tests-green-no-paths"),
    pytest.param("qa_tests", {"check": [GREEN], "changed": [["tests/test_app.py"]]},
                 {"merged": []}, "check_tests", id="qa_tests-green-with-paths"),
    pytest.param("qa_tests", {"check": [GREEN], "changed": [[]]},
                 {"merged": [], "docs_on_branch": True}, "qa_tests",
                 id="qa_tests-green-no-paths-docs-on-branch"),
    pytest.param("commit_tests", {}, {"already_green": True}, "mutation",
                 id="commit_tests-already-green"),
    pytest.param("commit_tests", {}, {"already_green": False}, "developer",
                 id="commit_tests-not-green"),
]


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


def test_a_thread_saved_without_reviews_still_opens_its_pr_with_an_empty_history():
    opened = []

    class Recording(FakePorts):
        def open_pr(self, project, branch, task, base=None):
            opened.append(task)
            return super().open_pr(project, branch, task, base)

    graph = build_graph(Recording(), InMemorySaver())
    graph.update_state(CONFIG, Command(goto="open_pr", update=minimal_state("open_pr")),
                       as_node="open_pr")
    graph.invoke(None, CONFIG, interrupt_after=["open_pr"])
    assert [task["reviews"] for task in opened] == [[]]
    assert graph.get_state(CONFIG).values["reviews"] == []


def test_the_missing_keys_of_a_saved_stage_are_named_together():
    ports, graph = saved_stage("po_spec", {"project": " "})
    with pytest.raises(StateError) as error:
        graph.invoke(None, CONFIG, interrupt_after=["po_spec"])
    assert str(error.value) == (
        "stage po_spec: missing or blank state ['project', 'feature', 'request']")
    assert ports.calls == []


def test_next_task_resets_already_green_for_the_new_task():
    _, graph = saved_stage("next_task", {**minimal_state("next_task"), "already_green": True})
    graph.invoke(None, CONFIG, interrupt_after=["next_task"])
    assert graph.get_state(CONFIG).values["already_green"] is False


def test_a_skipped_task_is_added_to_merged_and_skipped_of_the_saved_state():
    state = {**minimal_state("qa_tests"), "merged": ["000"], "skipped": ["000"]}
    _, graph = saved_stage("qa_tests", state, check=[GREEN], changed=[[]])
    graph.invoke(None, CONFIG, interrupt_after=["qa_tests"])
    values = graph.get_state(CONFIG).values
    assert values["merged"] == ["000", "001"] and values["skipped"] == ["000", "001"]
    assert values["attempts"] == {}  # the skip spent no attempt of this task


@pytest.mark.parametrize("committed, expected", [
    ([], True), ([SPEC], True), ([SPEC, TASK["path"]], False)],
    ids=["nothing", "spec-only", "all-docs"])
def test_next_task_records_whether_its_branch_carries_the_docs_commit(committed, expected):
    state = {**minimal_state("next_task"), "committed": committed, "docs_on_branch": not expected}
    ports, graph = saved_stage("next_task", state)
    graph.invoke(None, CONFIG, interrupt_after=["next_task"])
    assert graph.get_state(CONFIG).values["docs_on_branch"] is expected
    assert any(c.startswith("commit") for c in ports.calls) is expected


def test_rework_of_a_saved_review_gate_preserves_the_current_report():
    current_report = {"passed": 75, "failed": 0}
    stale_review = reply("reviewer", "review", summary="Reviewed 69 passing tests")
    ports, graph = saved_stage("gate_review", {
        **STATE, "already_green": True, "code_report": current_report,
        "code_report_task": TASK["id"], "report": current_report,
        "summary": stale_review, "reviews": [stale_review],
    })
    graph.invoke(None, CONFIG)

    result = graph.invoke(Command(resume={"decision": "rework", "comment": "Refresh evidence"}),
                          CONFIG)

    assert ports.contexts["reviewer/review"][0]["report"] == current_report
    assert result["__interrupt__"][0].value["gate"] == "review"
    assert result["__interrupt__"][0].value["summary"] != stale_review
    assert ports.calls.count("reviewer/review") == 1
    assert "developer/code" not in ports.calls
    assert not ports.commits and not any(call.startswith("pr ") for call in ports.calls)


@pytest.mark.parametrize("saved", [
    {"already_green": True, "report": None, "code_report": {"passed": 69}},
    {"already_green": True, "report": {"blocking": ["old review"]},
     "code_report": {"passed": 76}},
    {"already_green": False, "code_report": {"passed": 76}},
    {"already_green": True, "code_report": {"passed": 69}, "code_report_task": "000"},
], ids=["old-green-task", "old-developer-after-green", "old-code-task", "previous-task"])
def test_a_legacy_review_gate_rechecks_current_tests_before_reviewing(saved):
    current = {"passed": 77, "failed": 0, "failures": []}
    ports, graph = saved_stage("gate_review", {**STATE, **saved})
    reports = []

    def current_tests(project):
        reports.append(project)
        return current

    ports.acceptance_report = current_tests
    graph.invoke(None, CONFIG)
    for _ in range(2):
        graph.invoke(Command(resume={"decision": "rework"}), CONFIG)

    assert reports == ["/p"]
    seen = [context["report"] for context in ports.contexts["reviewer/review"]]
    assert seen == [current, current]
    assert graph.get_state(CONFIG).values["code_report"] == current
    assert "developer/code" not in ports.calls
    assert not ports.commits and not any(call.startswith("pr ") for call in ports.calls)


@pytest.mark.parametrize("report", [
    {"passed": 76, "failed": 1, "failures": [{"case": "test_current", "message": "failed"}]},
    {"passed": 0, "failed": 0, "error": "collection failed"},
], ids=["red", "collection-error"])
def test_a_legacy_review_with_failing_current_tests_returns_to_the_developer(report):
    ports, graph = saved_stage("reviewer", {
        **STATE, "already_green": True, "report": None, "code_report": {"passed": 69},
    })
    ports.acceptance_report = lambda project: report

    graph.invoke(None, CONFIG, interrupt_after=["reviewer"])

    assert graph.get_state(CONFIG).next == ("developer",)
    assert graph.get_state(CONFIG).values["report"] == report
    assert "reviewer/review" not in ports.calls


def test_a_legacy_review_without_a_sandbox_stops_before_the_agent_without_spending_an_attempt():
    attempts = {"developer": 2}
    ports, graph = saved_stage("reviewer", {**STATE, "attempts": attempts})

    def unavailable(project):
        raise SandboxError("test sandbox unavailable")

    ports.acceptance_report = unavailable
    with pytest.raises(SandboxError, match="test sandbox unavailable"):
        graph.invoke(None, CONFIG)

    assert graph.get_state(CONFIG).values["attempts"] == attempts
    assert graph.get_state(CONFIG).next == ("reviewer",)
    assert "reviewer/review" not in ports.calls
