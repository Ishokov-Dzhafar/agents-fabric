"""The agent reply formats, their validation and recovery after a failed node."""
import json

import pytest
from test_orchestrator_graph import SPEC, TASK, FakePorts, asks, reply, run

from domain.replies import ReplyError, formats
from infrastructure.local_ports import AgentError, LocalPorts, parse_reply
from orchestrator.__main__ import main

STAGES = {
    ("po", "spec"): {"summary", "questions", "spec_path"},
    ("po", "tasks"): {"summary", "tasks"},
    ("qa", "tests"): {"summary"},
    ("developer", "code"): {"summary", "dispute", "dependency"},
    ("qa", "mutation"): {"summary", "equivalent"},
    ("reviewer", "review"): {"summary", "verdict", "blocking", "non_blocking"},
    ("qa", "acceptance"): {"summary", "defects"},
}


def test_every_agent_call_gets_its_reply_format():
    ports = FakePorts(mutation=[0.5, 0.9])
    run(ports)
    assert set(ports.contexts) == {f"{role}/{stage}" for role, stage in STAGES}
    for (role, stage), keys in STAGES.items():
        for context in ports.contexts[f"{role}/{stage}"]:
            assert set(context["reply_format"]["keys"]) == keys
    spec_format = json.dumps(ports.contexts["po/spec"][0]["reply_format"])
    assert "docs/factory/short/spec.md" in spec_format
    tasks_format = json.dumps(ports.contexts["po/tasks"][0]["reply_format"])
    for field in ("id", "path", "blocked_by", "tasks/NNN-short-slug.md"):
        assert field in tasks_format


def test_new_tasks_may_be_blocked_only_by_tasks_of_the_same_reply():
    description = formats("short")[("po", "tasks")]["tasks"][0]
    assert ('"blocked_by" lists only ids of tasks in this reply, never a task that existed '
            'before it; [] if none') in description
    # A Bug may still be blocked by an existing task.
    defects = formats("short")[("qa", "acceptance")]["defects"][0]
    assert '"blocked_by" lists task ids, [] if none' in defects


def bad(role, stage, **changes):
    return role, stage, reply(role, stage, **changes)


def without(role, stage, key):
    output = reply(role, stage)
    del output[key]
    return role, stage, output


def item(**changes):
    return {**TASK, **changes}


BAD = {
    # The two real replies of thread df8cc748: invented keys, then nothing the graph reads.
    "po-invented-keys": ("po", "spec", {"stage": "spec", "status": "questions",
                                        "findings": "none", "questions": ["DB?"]}),
    "po-no-result": ("po", "spec", {"stage": "spec", "status": "done"}),
    "po-neither": bad("po", "spec", spec_path=None),
    "po-both": bad("po", "spec", questions=["DB?"]),
    "po-other-spec-path": bad("po", "spec", spec_path="spec.md"),
    "po-escaping-spec-path": bad("po", "spec", spec_path="../spec.md"),
    "po-questions-not-list": bad("po", "spec", questions="DB?", spec_path=None),
    "tasks-empty": bad("po", "tasks", tasks=[]),
    "tasks-not-object": bad("po", "tasks", tasks=["tasks/001-a.md"]),
    "tasks-no-blocked-by": bad("po", "tasks", tasks=[{"id": "001", "path": TASK["path"]}]),
    "tasks-extra-field": bad("po", "tasks", tasks=[item(title="x")]),
    "tasks-int-id": bad("po", "tasks", tasks=[item(id=1)]),
    "tasks-id-mismatch": bad("po", "tasks", tasks=[item(id="002")]),
    "tasks-duplicate": bad("po", "tasks", tasks=[TASK, TASK]),
    "tasks-escaping-path": bad("po", "tasks", tasks=[item(path="../tasks/001-a.md")]),
    "tasks-absolute-path": bad("po", "tasks", tasks=[item(path="/tasks/001-a.md")]),
    "tasks-int-blocker": bad("po", "tasks", tasks=[item(blocked_by=[1])]),
    "qa-no-summary": ("qa", "tests", {"status": "done"}),
    "qa-mutation-extra": bad("qa", "mutation", defects=[]),
    "developer-typo": bad("developer", "code", disputes="TC-001 is wrong"),
    "developer-empty-dispute": bad("developer", "code", dispute=""),
    "developer-list-dependency": bad("developer", "code", dependency=["httpx"]),
    "developer-no-dispute": without("developer", "code", "dispute"),
    "reviewer-verdict-only": ("reviewer", "review", {"verdict": "changes_requested"}),
    "reviewer-no-blocking": without("reviewer", "review", "blocking"),
    "reviewer-rejects-without-remarks": bad("reviewer", "review", verdict="changes_requested"),
    "reviewer-approves-with-blocker": bad("reviewer", "review", blocking=["a.py:1 EC-01"]),
    "reviewer-unknown-verdict": bad("reviewer", "review", verdict="ok"),
    "reviewer-blocking-object": bad("reviewer", "review", verdict="changes_requested",
                                    blocking=[{}]),
    "acceptance-other-key": ("qa", "acceptance", {"summary": "", "bugs": ["x"]}),
    "acceptance-null": bad("qa", "acceptance", defects=None),
    "acceptance-no-path": bad("qa", "acceptance", defects=[{"blocked_by": []}]),
    "acceptance-bad-path": bad("qa", "acceptance",
                               defects=[{"path": "bug.md", "blocked_by": []}]),
}


@pytest.mark.parametrize("name", BAD)
def test_bad_reply_stops_the_run_with_the_reply_text(name):
    role, stage, output = BAD[name]
    ports = FakePorts(agents={(role, stage): [output]}, mutation=[0.5, 0.9])
    with pytest.raises(ReplyError) as info:
        run(ports)
    assert f"{role}/{stage}" in str(info.value)
    assert json.dumps(output) in str(info.value)
    assert ports.calls[-1] == f"{role}/{stage}"  # nothing happened after the bad reply


@pytest.mark.parametrize("role, stage, path", [
    ("po", "spec", SPEC),
    ("po", "tasks", TASK["path"]),
    ("qa", "acceptance", "tasks/002-bug.md"),
])
def test_returned_path_must_be_a_file_in_the_project(role, stage, path):
    agents = {("qa", "acceptance"): [
        reply("qa", "acceptance", defects=[{"path": "tasks/002-bug.md", "blocked_by": []}])]}
    ports = FakePorts(agents=agents, invalid=[path])
    with pytest.raises(ReplyError) as info:
        run(ports)
    assert path in str(info.value)
    assert ports.calls[-1] == f"{role}/{stage}"


def test_invalid_files_rejects_missing_directory_and_escaping_paths(tmp_path):
    project = tmp_path / "project"
    (project / "tasks").mkdir(parents=True)
    (project / "tasks" / "001-a.md").write_text("x")
    (tmp_path / "secret.md").write_text("x")
    (project / "link.md").symlink_to(tmp_path / "secret.md")
    bad_paths = ["tasks/002-b.md", "tasks", "../secret.md", str(tmp_path / "secret.md"),
                 "link.md"]
    assert LocalPorts().invalid_files(str(project), ["tasks/001-a.md", *bad_paths]) == bad_paths


def test_non_json_reply_text_is_not_in_the_error():
    text = "I did it. " * 100 + "THE END"
    raw = json.dumps({"is_error": False, "subtype": "success", "result": text})
    with pytest.raises(AgentError) as info:
        parse_reply(raw)
    assert str(info.value) == "the agent's result is not one JSON object"


def cli(capsys, *argv, ports, code=0):
    assert main(list(argv), ports=ports) == code
    out = capsys.readouterr()
    return json.loads(out.out) if code == 0 else out.err


def test_retry_reruns_the_failed_node_with_the_stored_answers(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts(agents={("po", "spec"): [asks("DB?"), {"status": "done"}]})
    thread = cli(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]
    with pytest.raises(ReplyError):
        main(["resume", thread, "answer", "SQLite"], ports=ports)
    assert f"retry {thread}" in capsys.readouterr().err

    # Nothing waits for a reply: refuse it instead of silently ignoring the text.
    err = cli(capsys, "resume", thread, "answer", "Postgres", ports=ports, code=2)
    assert f"retry {thread}" in err
    assert ports.calls.count("po/spec") == 2

    out = cli(capsys, "retry", thread, ports=ports)
    assert out["interrupt"]["gate"] == "spec"
    assert ports.calls.count("po/spec") == 3
    assert ports.contexts["po/spec"][2]["answers"] == [
        {"questions": ["DB?"], "answer": "SQLite"}]


def test_failed_start_prints_the_thread_to_retry(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts(agents={("po", "spec"): [{}]})
    with pytest.raises(ReplyError):
        main(["start", "/p", "short", "make it"], ports=ports)
    thread = capsys.readouterr().err.split("retry ")[1].split()[0]
    assert cli(capsys, "retry", thread, ports=ports)["interrupt"]["gate"] == "spec"


def test_retry_reruns_a_failed_gate_node(tmp_path, monkeypatch, capsys):
    class GhDownOnce(FakePorts):
        down = True

        def pr_status(self, project, branch):
            if self.down:
                self.down = False
                raise RuntimeError("gh down")
            return super().pr_status(project, branch)

    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = GhDownOnce()
    out = cli(capsys, "start", "/p", "short", "make it", ports=ports)
    thread = out["thread"]
    for _ in range(50):
        if out["interrupt"]["gate"] == "merge":
            break
        out = cli(capsys, "resume", thread, "accept", ports=ports)
    assert out["interrupt"]["gate"] == "merge"
    with pytest.raises(RuntimeError, match="gh down"):
        main(["resume", thread, "accept"], ports=ports)
    capsys.readouterr()
    assert cli(capsys, "retry", thread, ports=ports)["interrupt"]["gate"] == "acceptance"


def test_retry_is_refused_when_nothing_failed(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts()
    started = cli(capsys, "start", "/p", "short", "make it", ports=ports)
    thread = started["thread"]
    calls = list(ports.calls)
    for argv, message in [
        (["retry", thread], "resume"),
        (["retry", "unknown"], "nothing"),
        (["resume", "unknown", "accept"], "nothing"),
    ]:
        assert message in cli(capsys, *argv, ports=ports, code=2)
        assert cli(capsys, "status", thread, ports=ports) == started
        assert ports.calls == calls
