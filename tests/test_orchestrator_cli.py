import json
import sqlite3
from contextlib import closing

import pytest
from test_orchestrator_graph import GREEN, RED, FakePorts, QaChanges, asks, two_tasks

from application.agent import AgentError, ErrorCategory, RunProfile
from application.ports import SandboxError
from infrastructure import bootstrap
from infrastructure.llm import codex as codex_module
from infrastructure.llm.claude import ClaudeAgent
from infrastructure.llm.errors import PHRASES
from orchestrator.__main__ import USAGE, main


def call(capsys, *argv, ports):
    assert main(list(argv), ports=ports) == 0
    return json.loads(capsys.readouterr().out)


def test_cli_start_resume_status(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts()
    out = call(capsys, "start", "/p", "short", "make it", ports=ports)
    thread = out["thread"]
    assert out["interrupt"]["gate"] == "spec"
    assert (tmp_path / "orchestrator.sqlite").exists()

    out = call(capsys, "resume", thread, "rework", "more EC", ports=ports)
    assert out["interrupt"]["gate"] == "spec"
    assert ports.contexts["po/spec"][1]["comment"] == "more EC"

    out = call(capsys, "resume", thread, "accept", ports=ports)
    assert out["interrupt"]["gate"] == "tasks"

    out = call(capsys, "status", thread, ports=ports)
    assert out["interrupt"]["gate"] == "tasks"
    assert out["status"] == "running"


def test_status_of_an_unknown_thread_says_not_found(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts()
    assert main(["status", "nope"], ports=ports) == 2
    assert capsys.readouterr() == ("", "thread nope: not found\n")
    assert ports.calls == []


def test_status_of_a_thread_whose_first_step_failed(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts()

    def boom(*args):
        raise RuntimeError("boom")

    ports.snapshot = ports.run_agent = boom
    with pytest.raises(RuntimeError):
        main(["start", "/p", "short", "make it"], ports=ports)
    thread = capsys.readouterr().err.split()[1]
    assert call(capsys, "status", thread, ports=ports)["status"] == "running"


def test_cli_answer(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts(agents={("po", "spec"): [asks("DB?")]})
    thread = call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]
    out = call(capsys, "resume", thread, "answer", "SQLite", ports=ports)
    assert out["interrupt"]["gate"] == "spec"
    assert ports.contexts["po/spec"][1]["answers"][0]["answer"] == "SQLite"


def refused(capsys, ports, thread, words, message):
    """`resume` exits 2, prints the message and leaves the thread where it was."""
    waiting = call(capsys, "status", thread, ports=ports)
    calls = list(ports.calls)
    assert main(["resume", thread, *words], ports=ports) == 2
    expected = USAGE if message == USAGE else (
        f"thread {thread}: gate {waiting['interrupt']['gate']} {message}. Nothing changed.")
    assert capsys.readouterr().err == expected + "\n"
    assert call(capsys, "status", thread, ports=ports) == waiting
    assert ports.calls == calls


def start(capsys, monkeypatch, tmp_path, ports):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    return call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]


@pytest.mark.parametrize("words, message", [
    (["rewrok"], USAGE),
    (["reject"], "takes only accept | rework [comment]"),
    (["Accept"], USAGE),
    (["answer", "x"], "takes only accept | rework [comment]"),
])
def test_resume_refuses_a_word_the_gate_does_not_take(tmp_path, monkeypatch, capsys,
                                                      words, message):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    refused(capsys, ports, thread, words, message)
    out = call(capsys, "resume", thread, "accept", ports=ports)
    assert out["interrupt"]["gate"] == "tasks"


@pytest.mark.parametrize("words", [["accept"], ["rework", "x"]])
def test_resume_at_questions_takes_only_answer(tmp_path, monkeypatch, capsys, words):
    ports = FakePorts(agents={("po", "spec"): [asks("DB?")]})
    thread = start(capsys, monkeypatch, tmp_path, ports)
    refused(capsys, ports, thread, words, 'takes only answer "<text>"')
    out = call(capsys, "resume", thread, "answer", "SQLite", ports=ports)
    assert out["interrupt"]["gate"] == "spec"


def test_resume_without_answer_text_is_refused(tmp_path, monkeypatch, capsys):
    ports = FakePorts(agents={("po", "spec"): [asks("DB?")]})
    thread = start(capsys, monkeypatch, tmp_path, ports)
    refused(capsys, ports, thread, ["answer"], USAGE)


def to_merge(capsys, monkeypatch, tmp_path, ports):
    thread = start(capsys, monkeypatch, tmp_path, ports)
    for _ in range(50):
        if call(capsys, "status", thread, ports=ports)["interrupt"]["gate"] == "merge":
            return thread
        call(capsys, "resume", thread, "accept", ports=ports)
    raise AssertionError("never reached the merge gate")


def test_resume_at_merge_refuses_an_answer(tmp_path, monkeypatch, capsys):
    ports = FakePorts()
    thread = to_merge(capsys, monkeypatch, tmp_path, ports)
    refused(capsys, ports, thread, ["answer", "x"], "takes only accept | rework [comment]")
    out = call(capsys, "resume", thread, "accept", ports=ports)
    assert out["interrupt"]["gate"] == "acceptance"


def test_resume_rework_at_merge_sends_the_remarks_to_the_developer(tmp_path, monkeypatch,
                                                                   capsys):
    ports = FakePorts(pr=["open"])
    thread = to_merge(capsys, monkeypatch, tmp_path, ports)
    out = call(capsys, "resume", thread, "rework", "rename it", ports=ports)
    assert out["interrupt"]["gate"] == "code"
    assert ports.contexts["developer/code"][1]["comment"] == "rename it"


@pytest.mark.parametrize("failed, then, gate", [
    (["accept"], ["rework", "x"], "code"),
    (["rework", "x"], ["accept"], "merge"),
])
def test_the_reply_after_a_failed_merge_check_is_the_one_applied(tmp_path, monkeypatch, capsys,
                                                                 failed, then, gate):
    ports = FakePorts(pr=["open"])
    thread = to_merge(capsys, monkeypatch, tmp_path, ports)
    check = ports.pr_status

    def broken(project, branch):
        raise RuntimeError("gh is down")

    ports.pr_status = broken
    with pytest.raises(RuntimeError):
        main(["resume", thread, *failed], ports=ports)
    capsys.readouterr()
    ports.pr_status = check
    out = call(capsys, "resume", thread, *then, ports=ports)
    assert out["interrupt"]["gate"] == gate


@pytest.mark.parametrize("commands", [
    [("resume", "accept"), ("resume", "accept")],
    [("resume", "rework"), ("retry",), ("resume", "accept")],
])
def test_the_merge_gate_still_waits_after_repeated_failures(tmp_path, monkeypatch, capsys,
                                                            commands):
    ports = FakePorts(pr=["open"])
    thread = to_merge(capsys, monkeypatch, tmp_path, ports)
    check = ports.pr_status

    def broken(project, branch):
        raise RuntimeError("gh is down")

    ports.pr_status = broken
    for command, *words in commands:
        with pytest.raises(RuntimeError):
            main([command, thread, *words], ports=ports)
        capsys.readouterr()
        assert call(capsys, "status", thread, ports=ports)["interrupt"]["gate"] == "merge"
    ports.pr_status = check
    out = call(capsys, "resume", thread, "rework", "x", ports=ports)
    assert out["interrupt"]["gate"] == "code"


def test_resume_after_a_failed_step_without_a_gate_still_asks_for_retry(tmp_path, monkeypatch,
                                                                        capsys):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    run_agent = ports.run_agent

    def broken(*args):
        raise RuntimeError("boom")

    ports.run_agent = broken
    with pytest.raises(RuntimeError):
        main(["resume", thread, "accept"], ports=ports)
    capsys.readouterr()
    assert main(["resume", thread, "accept"], ports=ports) == 2
    assert "nothing waits for a reply" in capsys.readouterr().err
    ports.run_agent = run_agent
    assert call(capsys, "retry", thread, ports=ports)["interrupt"]["gate"] == "tasks"


@pytest.mark.parametrize("asked, words", [
    (False, ["accept", "but", "rename", "it"]),
    (True, ["answer", "use", "SQLite"]),
    (True, ["answer", ""]),
    (True, ["answer", "   "]),
])
def test_resume_refuses_extra_words_and_a_blank_answer(tmp_path, monkeypatch, capsys,
                                                       asked, words):
    agents = {("po", "spec"): [asks("DB?")]} if asked else None
    ports = FakePorts(agents=agents)
    thread = start(capsys, monkeypatch, tmp_path, ports)
    refused(capsys, ports, thread, words, USAGE)


def test_resume_rework_keeps_every_comment_word(tmp_path, monkeypatch, capsys):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    call(capsys, "resume", thread, "rework", "more", "edge", "cases", ports=ports)
    assert ports.contexts["po/spec"][1]["comment"] == "more edge cases"


def test_resume_rework_needs_no_comment(tmp_path, monkeypatch, capsys):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    call(capsys, "resume", thread, "rework", ports=ports)
    assert ports.contexts["po/spec"][1]["comment"] == ""


def test_claude_command_is_restricted(tmp_path):
    cmd = ClaudeAgent().claude_command("do it", tmp_path / "context.md", tmp_path / "s.json",
                                       tmp_path / "mcp.json", "mcp__box__make_tests")
    assert cmd[:3] == ["claude", "-p", "do it"]
    assert "--strict-mcp-config" in cmd
    assert cmd[cmd.index("--permission-mode") + 1] == "dontAsk"
    assert cmd[cmd.index("--tools") + 1] == ""
    assert "--disable-slash-commands" in cmd


@pytest.mark.parametrize("argv", [
    # no command, an unknown one, a command in the wrong case
    [], [""], ["help"], ["--help"], ["run", "t1"],
    ["Start", "/p", "short", "make it"], ["Resume", "t1", "accept"], ["Retry", "t1"],
    ["STATUS", "t1"],
    # start: too few, too many, blank
    ["start"], ["start", "/p"], ["start", "/p", "short"],
    ["start", "/p", "short", "make it", "now"], ["start", "/p", "short", "make it", ""],
    ["start", "", "short", "make it"], ["start", "  ", "short", "make it"],
    ["start", "/p", "", "make it"], ["start", "/p", "\t", "make it"],
    ["start", "/p", "short", ""], ["start", "/p", "short", " \n "],
    # resume: no thread or reply, blank thread
    ["resume"], ["resume", ""], ["resume", "accept", ""],
    ["resume", "", "accept"], ["resume", "  ", "rework"], ["resume", "\t", "rework", "fix"],
    ["resume", "", "answer", "SQLite"],
    # resume: unknown reply word
    ["resume", "t1", ""], ["resume", "t1", "rewrok"], ["resume", "t1", "Accept"],
    ["resume", "t1", "Rework", "fix"], ["resume", "t1", "ANSWER", "SQLite"],
    ["resume", "t1", " accept"],
    # resume: extra words after accept, an answer that is missing, unquoted or blank
    ["resume", "t1", "accept", ""], ["resume", "t1", "accept", "m_1", ""],
    ["resume", "t1", "answer"], ["resume", "t1", "answer", "use", "SQLite"],
    ["resume", "t1", "answer", "SQLite", ""], ["resume", "t1", "answer", ""],
    ["resume", "t1", "answer", "   "], ["resume", "t1", "answer", "\n\t"],
    # retry and status: too few, too many, blank
    ["retry"], ["retry", ""], ["retry", "  "], ["retry", "t1", "now"], ["retry", "t1", ""],
    ["status"], ["status", ""], ["status", "\n"], ["status", "t1", "t2"], ["status", "t1", ""],
])
def test_anything_but_usage_is_rejected_before_any_file(tmp_path, monkeypatch, capsys, argv):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("FACTORY_LOGS_DIR", str(tmp_path / "logs"))
    ports = FakePorts()
    assert main(argv, ports=ports) == 2
    assert capsys.readouterr() == ("", USAGE + "\n")
    assert list(tmp_path.iterdir()) == []
    assert ports.calls == []


def test_the_process_arguments_are_checked_too(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["orchestrator", "status", "t1", "t2"])
    assert main(ports=FakePorts()) == 2
    assert capsys.readouterr() == ("", USAGE + "\n")


@pytest.mark.parametrize("argv", [
    ["start", "/p", "short", "make it"],
    ["start", "p", "f", "r"],
    ["start", " /no such/path ", "a-slug.v2", " first\nsecond "],
])
def test_start_forms_are_accepted(tmp_path, monkeypatch, capsys, argv):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts(agents={("po", "spec"): [asks("DB?")]})  # a reply that fits any slug
    assert main(argv, ports=ports) == 0
    out = capsys.readouterr()
    assert out.err == "" and json.loads(out.out)["thread"]


@pytest.mark.parametrize("thread", ["t", " t1 "])
def test_status_forms_reach_the_thread(tmp_path, monkeypatch, capsys, thread):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    assert main(["status", thread], ports=FakePorts()) == 2  # unknown thread, not bad syntax
    assert capsys.readouterr().err == f"thread {thread}: not found\n"


@pytest.mark.parametrize("argv", [
    ["resume", "t", "accept"],
    ["resume", "t1", "rework"],
    ["resume", "t1", "rework", "fix"],
    ["resume", "t1", "rework", "fix", "the", "edge", "cases"],
    ["resume", "t1", "rework", ""],  # the comment is optional, so it isn't checked
    ["resume", "t1", "answer", "x"],
    ["resume", " t1 ", "answer", " use SQLite "],
    ["retry", "t"],
])
def test_resume_and_retry_forms_reach_the_thread(tmp_path, monkeypatch, capsys, argv):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    assert main(argv, ports=FakePorts()) == 2  # refused for the thread, not for the syntax
    assert capsys.readouterr().err == (
        f"thread {argv[1]}: nothing to {argv[0]} (unknown or finished thread)\n")


@pytest.fixture
def sqlite_connections(monkeypatch):
    connections = []
    connect = sqlite3.connect

    def tracked_connect(*args, **kwargs):
        conn = connect(*args, **kwargs)
        connections.append(conn)
        return conn

    monkeypatch.setattr(sqlite3, "connect", tracked_connect)
    return connections


@pytest.mark.parametrize("argv, code", [
    (["start", "/p", "short", "make it"], 0),
    (["status", "unknown"], 2),
    (["resume", "unknown", "accept"], 2),
])
def test_cli_closes_sqlite_after_each_command(tmp_path, monkeypatch, sqlite_connections,
                                             argv, code):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    assert main(argv, ports=FakePorts()) == code
    assert sqlite_connections  # `resume` reads the saved profile over a connection of its own
    for connection in sqlite_connections:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")


def test_cli_closes_sqlite_when_an_agent_fails(tmp_path, monkeypatch, sqlite_connections):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts()

    def fail(*args):
        raise RuntimeError("agent failed")

    monkeypatch.setattr(ports, "run_agent", fail)
    with pytest.raises(RuntimeError, match="agent failed"):
        main(["start", "/p", "short", "make it"], ports=ports)
    # the checkpoints, then control.sqlite: the owner record, its removal, the failure time
    assert len(sqlite_connections) == 4
    for connection in sqlite_connections:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")


def to_end(capsys, ports, thread):
    """Accept every gate until the thread stops waiting."""
    out = call(capsys, "status", thread, ports=ports)
    for _ in range(50):
        if out["interrupt"] is None:
            return out
        out = call(capsys, "resume", thread, "accept", ports=ports)
    raise AssertionError("never stopped")


def test_retry_continues_an_escalated_thread_at_the_stage_that_failed(tmp_path, monkeypatch,
                                                                      capsys):
    ports = FakePorts(mutation=[0.1, 0.1, 0.1, 0.1, 0.4, 0.9])
    thread = start(capsys, monkeypatch, tmp_path, ports)
    out = to_end(capsys, ports, thread)
    assert out["status"] == "escalated" and "qa_mutation" in out["reason"]
    runs = ports.calls.count("qa/mutation")

    out = call(capsys, "retry", thread, ports=ports)

    assert out["interrupt"]["gate"] == "mutation_tests"  # the replayed QA run is for review
    assert out["status"] == "running" and out["reason"] is None
    assert ports.calls.count("qa/mutation") == runs + 1
    assert ports.contexts["qa/mutation"][-1]["report"]["mutation_score"] == 0.4
    assert to_end(capsys, ports, thread)["status"] == "done"


def test_retry_of_a_thread_that_is_done_is_refused_and_changes_nothing(tmp_path, monkeypatch,
                                                                       capsys):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    done = to_end(capsys, ports, thread)
    assert done["status"] == "done"
    calls = list(ports.calls)

    assert main(["retry", thread], ports=ports) == 2

    assert capsys.readouterr().err == (
        f"thread {thread}: nothing to retry (unknown or finished thread)\n")
    assert call(capsys, "status", thread, ports=ports) == done
    assert ports.calls == calls


def test_retry_of_a_thread_waiting_at_a_gate_is_refused(tmp_path, monkeypatch, capsys):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    waiting = call(capsys, "status", thread, ports=ports)
    calls = list(ports.calls)

    assert main(["retry", thread], ports=ports) == 2

    assert "it waits for you" in capsys.readouterr().err
    assert call(capsys, "status", thread, ports=ports) == waiting
    assert ports.calls == calls


def test_start_off_the_default_branch_waits_for_base_or_main(tmp_path, monkeypatch, capsys):
    ports = FakePorts(branch="feature/x")
    thread = start(capsys, monkeypatch, tmp_path, ports)
    waiting = call(capsys, "status", thread, ports=ports)
    assert waiting["interrupt"]["gate"] == "base"
    assert waiting["interrupt"]["choices"] == ["base", "main"]
    refused(capsys, ports, thread, ["accept"], 'takes only answer "<text>"')
    refused(capsys, ports, thread, ["answer", "develop"], "takes only answer base | answer main")
    out = call(capsys, "resume", thread, "answer", "base", ports=ports)
    assert out["interrupt"]["gate"] == "spec"


def test_answer_main_puts_the_project_on_the_default_branch_before_the_PO_runs(
        tmp_path, monkeypatch, capsys):
    ports = FakePorts(branch="feature/x")
    thread = start(capsys, monkeypatch, tmp_path, ports)
    assert ports.switched == []
    out = call(capsys, "resume", thread, "answer", "main", ports=ports)
    assert out["interrupt"]["gate"] == "spec"
    assert ports.switched == ["/p"] and ports.branch is None
    assert ports.calls.index("switch_to_default") < ports.calls.index("po/spec")


def test_retry_of_a_base_gate_that_waits_is_refused(tmp_path, monkeypatch, capsys):
    ports = FakePorts(branch="feature/x")
    thread = start(capsys, monkeypatch, tmp_path, ports)
    assert main(["retry", thread], ports=ports) == 2


def test_start_without_the_sandbox_says_so_before_any_agent_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts()

    def broken(project):
        raise SandboxError("docker is not installed or not in PATH")

    ports.check_sandbox = broken
    assert main(["start", "/p", "short", "make it"], ports=ports) == 2
    assert capsys.readouterr() == ("", "docker is not installed or not in PATH\n")
    assert ports.calls == []


def test_resume_without_the_sandbox_changes_nothing_and_calls_no_agent(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts()
    thread = call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]
    call(capsys, "resume", thread, "accept", ports=ports)  # the next accept runs QA and tests
    waiting = call(capsys, "status", thread, ports=ports)
    calls = list(ports.calls)

    def broken(project):
        raise SandboxError(f"the test image is missing for {project}")

    ports.check_sandbox = broken
    assert main(["resume", thread, "accept"], ports=ports) == 2
    assert capsys.readouterr() == ("", "the test image is missing for /p\n")
    assert ports.calls == calls
    del ports.check_sandbox  # Docker is back
    assert call(capsys, "status", thread, ports=ports) == waiting
    assert call(capsys, "resume", thread, "accept", ports=ports)["interrupt"]["gate"] == "tests"


def test_resume_at_a_gate_that_reaches_no_container_does_not_check_the_sandbox(
        tmp_path, monkeypatch, capsys):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    ports.sandbox_checks.clear()  # `start` checked once
    assert call(capsys, "resume", thread, "accept", ports=ports)["interrupt"]["gate"] == "tasks"
    assert ports.sandbox_checks == []


def to_gate(capsys, monkeypatch, tmp_path, ports, gate):
    thread = start(capsys, monkeypatch, tmp_path, ports)
    for _ in range(50):
        if call(capsys, "status", thread, ports=ports)["interrupt"]["gate"] == gate:
            return thread
        call(capsys, "resume", thread, "accept", ports=ports)
    raise AssertionError(f"never reached the {gate} gate")


def test_accept_at_the_push_gate_needs_no_container_but_rework_does(
        tmp_path, monkeypatch, capsys):
    ports = FakePorts()
    thread = to_gate(capsys, monkeypatch, tmp_path, ports, "push")
    ports.sandbox_checks.clear()
    ports.check_sandbox = lambda project: (_ for _ in ()).throw(SandboxError("no docker"))
    assert main(["resume", thread, "rework", "x"], ports=ports) == 2
    del ports.check_sandbox
    assert call(capsys, "resume", thread, "accept", ports=ports)["interrupt"]["gate"] == "merge"
    assert ports.sandbox_checks == []


def test_retry_without_the_sandbox_calls_no_agent_and_works_once_it_is_back(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts()
    thread = call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]
    call(capsys, "resume", thread, "accept", ports=ports)
    run_agent = ports.run_agent

    def boom(role, *args):
        if role == "qa":
            raise RuntimeError("boom")
        return run_agent(role, *args)

    ports.run_agent = boom
    with pytest.raises(RuntimeError):  # the accept of the tasks starts QA, which fails
        main(["resume", thread, "accept"], ports=ports)
    del ports.run_agent
    ports.check_sandbox = lambda project: (_ for _ in ()).throw(SandboxError("no docker"))
    calls = list(ports.calls)
    assert main(["retry", thread], ports=ports) == 2
    assert capsys.readouterr().err.endswith("no docker\n")
    assert ports.calls == calls
    del ports.check_sandbox
    assert call(capsys, "retry", thread, ports=ports)["interrupt"]["gate"] == "tests"


def test_a_sandbox_error_during_a_stage_is_repeated_by_retry(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts(check=[SandboxError("the docker daemon is not running")])
    thread = call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]
    call(capsys, "resume", thread, "accept", ports=ports)
    with pytest.raises(SandboxError):
        main(["resume", thread, "accept"], ports=ports)
    assert f"python -m orchestrator retry {thread}" in capsys.readouterr().err
    assert call(capsys, "retry", thread, ports=ports)["interrupt"]["gate"] == "tests"
    assert ports.calls.count("qa/tests") == 2


# Choosing the provider at `start` (e5-plan, task 6).
CLAUDE_PROFILE = RunProfile("claude", "claude", "e2-v1")


@pytest.fixture
def chosen(tmp_path, monkeypatch):
    """The profiles that `start` hands to the adapter assembly; the ports are a fake."""
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    for name in ("FACTORY_CALLER", "ANTHROPIC_BASE_URL", "OPENAI_BASE_URL", "GEMINI_BASE_URL",
                 "GOOGLE_GEMINI_BASE_URL", "DEEPSEEK_BASE_URL", "OLLAMA_HOST"):
        monkeypatch.delenv(name, raising=False)
    built = []

    def assemble(agent=None, profile=None):
        built.append(profile)
        return FakePorts()

    monkeypatch.setattr(bootstrap, "LocalPorts", assemble)
    # Codex has an adapter (UT-11); its agent class comes in slice S3, so a stand-in here.
    monkeypatch.setattr(codex_module, "CodexAgent", lambda: object(), raising=False)
    return built


def project_with(tmp_path, providers):
    project = tmp_path / "project"
    project.mkdir()
    listed = ", ".join(f'"{name}"' for name in providers)
    (project / "pyproject.toml").write_text(f"[tool.factory.llm]\nproviders = [{listed}]\n")
    return str(project)


def test_start_without_a_choice_uses_claude(chosen, capsys):
    call(capsys, "start", "/p", "short", "make it", ports=None)

    assert chosen == [CLAUDE_PROFILE]


def refused_start(capsys, *words, ports=None):
    assert main(["start", *words], ports=ports) == 2
    out, err = capsys.readouterr()
    assert out == ""
    return err


def test_start_without_a_choice_is_refused_when_the_project_does_not_allow_claude(
        chosen, tmp_path, capsys):
    project = project_with(tmp_path, ["codex"])

    err = refused_start(capsys, project, "short", "make it")

    assert err == ("claude is not allowed by the project's policy (allowed: codex); "
                   "choose one with --provider\n")
    assert chosen == []


def test_explicit_provider_reaches_the_adapter_assembly(chosen, capsys):
    call(capsys, "start", "--provider", "claude", "/p", "short", "make it", ports=None)

    assert chosen == [CLAUDE_PROFILE]


def test_explicit_provider_not_in_the_policy_is_refused(chosen, tmp_path, capsys):
    project = project_with(tmp_path, ["codex"])

    err = refused_start(capsys, "--provider", "claude", project, "short", "make it")

    assert err == "provider 'claude' is not allowed by the project's policy\n"
    assert chosen == []


def test_provider_without_an_adapter_is_refused_not_replaced_by_claude(chosen, tmp_path, capsys):
    project = project_with(tmp_path, ["claude", "gemini"])

    err = refused_start(capsys, "--provider", "gemini", project, "short", "make it")

    assert err == "no adapter for provider 'gemini' yet\n"
    assert chosen == []


def test_explicit_client_of_the_provider_is_accepted(chosen, capsys):
    call(capsys, "start", "--client", "claude", "/p", "short", "make it", ports=None)

    assert chosen == [CLAUDE_PROFILE]


def test_client_of_another_provider_is_refused(chosen, capsys):
    err = refused_start(capsys, "--client", "codex", "/p", "short", "make it")

    assert err == "unknown client for this provider\n"
    assert chosen == []


def test_the_caller_chooses_the_provider_when_nothing_is_explicit(chosen, tmp_path, monkeypatch,
                                                                  capsys):
    monkeypatch.setenv("FACTORY_CALLER", "gemini")
    project = project_with(tmp_path, ["claude", "gemini"])

    err = refused_start(capsys, project, "short", "make it")

    assert err == "no adapter for provider 'gemini' yet\n"
    assert chosen == []


def test_an_explicit_provider_beats_the_caller(chosen, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_CALLER", "codex")
    project = project_with(tmp_path, ["claude"])

    call(capsys, "start", "--provider", "claude", project, "short", "make it", ports=None)

    assert chosen == [CLAUDE_PROFILE]


def test_the_provider_of_the_caller_must_be_allowed_by_the_project(chosen, tmp_path, monkeypatch,
                                                                    capsys):
    monkeypatch.setenv("FACTORY_CALLER", "codex")
    project = project_with(tmp_path, ["claude"])

    err = refused_start(capsys, project, "short", "make it")

    assert err == "provider 'codex' is not allowed by the project's policy\n"


@pytest.mark.parametrize("caller", ["", "CODEX", "my-secret-chat"])
def test_an_unknown_caller_starts_nothing(chosen, monkeypatch, capsys, caller):
    monkeypatch.setenv("FACTORY_CALLER", caller)
    ports = FakePorts()

    err = refused_start(capsys, "/p", "short", "make it", ports=ports)

    assert err == "unknown caller identity\n"
    assert chosen == [] and ports.calls == []


def test_the_request_text_cannot_choose_the_provider(chosen, capsys):
    call(capsys, "start", "/p", "short", "--provider codex", ports=None)

    assert chosen == [CLAUDE_PROFILE]


def test_an_unknown_provider_is_refused_without_echoing_it(chosen, capsys):
    ports = FakePorts()

    err = refused_start(capsys, "--provider", "my-secret-ai", "/p", "short", "make it",
                        ports=ports)

    assert err == "unknown provider\n"
    assert chosen == [] and ports.calls == []


@pytest.mark.parametrize("words", [
    ["--provider"],
    ["--provider", "claude", "--provider", "claude"],
    ["--client", "claude", "--client", "claude"],
    ["--provider", "claude", "--client"],
    ["--provider=claude"],
    ["--model", "x"],
    ["--effort", "low"],
])
def test_start_options_that_are_not_documented_print_the_usage(chosen, tmp_path, capsys, words):
    assert main(["start", *words, "/p", "short", "make it"], ports=FakePorts()) == 2

    assert capsys.readouterr() == ("", USAGE + "\n")
    assert chosen == []


@pytest.mark.parametrize("argv", [
    ["resume", "--provider", "claude", "t", "accept"],
    ["status", "--client", "claude", "t"],
])
def test_only_start_takes_provider_options(chosen, capsys, argv):
    assert main(argv, ports=FakePorts()) == 2

    assert capsys.readouterr() == ("", USAGE + "\n")


def test_an_option_after_the_reply_word_is_no_option(chosen, capsys):
    # `accept <ids>` is a form now, so this is not a usage error but an id nobody has
    assert main(["resume", "t", "accept", "--provider", "claude"], ports=FakePorts()) == 2
    assert chosen == []


def test_resume_refuses_ids_at_a_gate_that_takes_no_ids_and_changes_nothing(
        tmp_path, monkeypatch, capsys):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    refused(capsys, ports, thread, ["accept", "foo"], USAGE)
    refused(capsys, ports, thread, ["accept", "m_1", "m_3"], USAGE)
    out = call(capsys, "resume", thread, "accept", ports=ports)
    assert out["interrupt"]["gate"] == "tasks"


def test_the_options_come_in_any_order_before_the_project(chosen, capsys):
    call(capsys, "start", "--client", "claude", "--provider", "claude", "/p", "short", "make it",
         ports=None)

    assert chosen == [CLAUDE_PROFILE]


# Keeping the profile with the thread (e5-plan, task 7).
CODEX_PROFILE = {"provider": "codex", "client": "codex", "endpoint": None,
                 "restrictions": "e2-v1", "roles": {}}
CLAUDE_SAVED = {"provider": "claude", "client": "claude", "endpoint": None,
                "restrictions": "e2-v1", "roles": {}}


def saved_values(thread):
    with bootstrap.open_graph(FakePorts()) as graph:
        return graph.get_state({"configurable": {"thread_id": thread}}).values


def set_policy(project, providers):
    listed = ", ".join(f'"{name}"' for name in providers)
    (project / "pyproject.toml").write_text(f"[tool.factory.llm]\nproviders = [{listed}]\n")


def test_start_saves_the_chosen_profile_in_the_thread(chosen, tmp_path, capsys):
    project = project_with(tmp_path, ["claude", "codex"])

    thread = call(capsys, "start", "--provider", "codex", project, "short", "make it",
                  ports=FakePorts())["thread"]

    assert saved_values(thread)["profile"] == CODEX_PROFILE


def test_start_without_a_choice_saves_the_claude_profile(chosen, capsys):
    thread = call(capsys, "start", "/p", "short", "make it", ports=FakePorts())["thread"]

    assert saved_values(thread)["profile"] == CLAUDE_SAVED


CODEX = RunProfile("codex", "codex", "e2-v1")


def start_codex(chosen, tmp_path, capsys):
    """A thread started on Codex with fake ports, so `chosen` stays empty."""
    project = project_with(tmp_path, ["claude", "codex"])
    thread = call(capsys, "start", "--provider", "codex", project, "short", "make it",
                  ports=FakePorts())["thread"]
    return project, thread


@pytest.mark.parametrize("command", [["resume", "accept"], ["retry"]])
def test_resume_and_retry_build_their_ports_for_the_saved_profile(chosen, tmp_path, monkeypatch,
                                                                  capsys, command):
    project, thread = start_codex(chosen, tmp_path, capsys)
    monkeypatch.setenv("FACTORY_CALLER", "claude")
    monkeypatch.setattr(bootstrap, "ADAPTERS", ("claude", "codex"))

    main([command[0], thread, *command[1:]], ports=None)

    assert chosen == [CODEX]


def test_the_saved_profile_is_kept_when_another_chat_calls_or_the_policy_changes_otherwise(
        chosen, tmp_path, monkeypatch, capsys):
    project, thread = start_codex(chosen, tmp_path, capsys)
    set_policy(tmp_path / "project", ["codex", "claude", "gemini"])  # another list, still allowed
    monkeypatch.setenv("FACTORY_CALLER", "gemini")
    monkeypatch.setattr(bootstrap, "ADAPTERS", ("claude", "codex"))

    main(["resume", thread, "accept"], ports=None)

    assert chosen == [CODEX]
    assert saved_values(thread)["profile"] == CODEX_PROFILE


def test_a_revoked_provider_stops_resume_before_any_port_is_built(chosen, tmp_path, monkeypatch,
                                                                  capsys):
    project, thread = start_codex(chosen, tmp_path, capsys)
    set_policy(tmp_path / "project", ["claude"])
    monkeypatch.setattr(bootstrap, "ADAPTERS", ("claude", "codex"))
    before = saved_values(thread)
    ports = FakePorts()

    assert main(["resume", thread, "accept"], ports=ports) == 2

    assert capsys.readouterr() == ("", "provider 'codex' is not allowed by the project's "
                                       "policy\n")
    assert chosen == [] and ports.calls == []
    assert saved_values(thread) == before


def test_a_revoked_provider_stops_retry_before_any_port_is_built(chosen, tmp_path, monkeypatch,
                                                                 capsys):
    project, thread = start_codex(chosen, tmp_path, capsys)
    set_policy(tmp_path / "project", ["claude"])
    ports = FakePorts()

    assert main(["retry", thread], ports=ports) == 2

    assert capsys.readouterr().err == "provider 'codex' is not allowed by the project's policy\n"
    assert chosen == [] and ports.calls == []


def test_the_saved_endpoint_is_checked_against_the_policy_again(chosen, tmp_path, capsys):
    project = project_with(tmp_path, ["claude", "ollama"])
    with open(project + "/pyproject.toml", "a") as policy:
        policy.write('endpoints = ["http://127.0.0.1:11434"]\n')
    profile = RunProfile("ollama", "ollama", "e2-v1", "http://127.0.0.1:11434")
    thread = old_thread(project, profile.to_dict())
    with open(project + "/pyproject.toml", "w") as policy:
        policy.write('[tool.factory.llm]\nproviders = ["ollama"]\nendpoints = '
                     '["http://127.0.0.1:9999"]\n')
    ports = FakePorts()

    assert main(["resume", thread, "accept"], ports=ports) == 2

    assert capsys.readouterr().err == "the endpoint is not allowed by the project's policy\n"
    assert ports.calls == []


def old_thread(project, profile=None):
    """A thread saved by the code of before E5 (no profile), waiting at the spec gate."""
    start = {"project": project, "feature": "short", "request": "make it"}
    with bootstrap.open_graph(FakePorts()) as graph:
        graph.invoke({**start, **({"profile": profile} if profile else {})},
                     {"configurable": {"thread_id": "old"}})
    return "old"


def test_a_thread_saved_before_e5_continues_on_the_claude_profile(chosen, tmp_path,
                                                                  monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_CALLER", "codex")  # does not move an old thread
    thread = old_thread(project_with(tmp_path, ["claude", "codex"]))

    main(["resume", thread, "accept"], ports=None)

    assert chosen == [CLAUDE_PROFILE]


def test_a_thread_saved_before_e5_is_checked_against_the_current_policy(chosen, tmp_path, capsys):
    thread = old_thread(project_with(tmp_path, ["codex"]))
    ports = FakePorts()

    assert main(["resume", thread, "accept"], ports=ports) == 2

    assert capsys.readouterr().err == "provider 'claude' is not allowed by the project's policy\n"
    assert chosen == [] and ports.calls == []


# A provider limit pauses the run until the human waits or switches (e5-plan, task 9).
LIMIT = AgentError("claude failed: limit (subtype=unknown, api_error_status=429)", None, 429,
                   ErrorCategory.LIMIT)
UNAVAILABLE = AgentError("claude failed: unavailable (subtype=unknown, api_error_status=503)",
                         None, 503, ErrorCategory.UNAVAILABLE)


def paused(chosen, tmp_path, monkeypatch, capsys, providers=("claude", "codex", "gemini"),
           adapters=("claude", "codex"), errors=(LIMIT,)):
    """A thread started on Claude whose Developer call hits the limit. Returns (ports, thread)."""
    monkeypatch.setattr(bootstrap, "ADAPTERS", adapters)
    project = project_with(tmp_path, providers)
    ports = FakePorts(agents={("developer", "code"): list(errors)})
    thread = call(capsys, "start", project, "short", "make it", ports=ports)["thread"]
    out = to_end(capsys, ports, thread)
    assert out["status"] == "waiting_provider"
    return ports, thread


def test_status_of_a_paused_run_shows_the_reason_and_the_allowed_alternatives(
        chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)

    assert call(capsys, "status", thread, ports=ports) == {
        "thread": thread, "status": "waiting_provider", "reason": "provider limit",
        "interrupt": None, "alternatives": ["codex"], "qualified": False,
        "message": PHRASES[ErrorCategory.LIMIT]}


def test_the_reason_of_an_unavailable_provider_is_its_category_only(chosen, tmp_path,
                                                                    monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys, errors=(UNAVAILABLE,))

    out = call(capsys, "status", thread, ports=ports)

    assert out["reason"] == "provider unavailable"
    assert out["message"] == PHRASES[ErrorCategory.UNAVAILABLE]
    assert "503" not in json.dumps(out) and "claude failed" not in json.dumps(out)


def test_only_providers_with_an_adapter_are_offered_today(chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys, adapters=("claude",))

    assert call(capsys, "status", thread, ports=ports)["alternatives"] == []


def test_a_provider_that_cannot_be_chosen_without_an_endpoint_is_not_offered(
        chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys,
                           providers=("claude", "ollama", "codex"),
                           adapters=("claude", "codex", "ollama"))

    assert call(capsys, "status", thread, ports=ports)["alternatives"] == ["codex"]


def test_a_run_that_is_not_paused_shows_no_alternatives(chosen, capsys):
    ports = FakePorts()
    thread = call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]

    assert set(call(capsys, "status", thread, ports=ports)) == {
        "thread", "status", "reason", "interrupt"}


def test_a_reply_to_a_paused_run_is_refused_and_points_to_resume_without_one(
        chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    before = call(capsys, "status", thread, ports=ports)

    assert main(["resume", thread, "accept"], ports=ports) == 2

    assert capsys.readouterr().err == (
        f"thread {thread}: waiting for a provider choice, not for a reply. See status, then "
        f"run: python -m orchestrator resume [--provider <name>] {thread}\n")
    assert call(capsys, "status", thread, ports=ports) == before


def test_plain_resume_of_a_paused_run_waits_and_repeats_the_call_on_the_same_profile(
        chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    calls = ports.calls.count("developer/code")

    out = call(capsys, "resume", thread, ports=ports)

    assert out["status"] == "running" and out["reason"] is None
    assert out["interrupt"]["gate"] == "code"
    assert ports.calls.count("developer/code") == calls + 1
    assert saved_values(thread)["profile"] == CLAUDE_SAVED


def test_plain_resume_of_a_run_that_is_not_paused_is_refused(tmp_path, monkeypatch, capsys):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    before = call(capsys, "status", thread, ports=ports)

    assert main(["resume", thread], ports=ports) == 2

    assert capsys.readouterr().err == (
        f"thread {thread}: not waiting for a provider choice. Nothing changed.\n")
    assert call(capsys, "status", thread, ports=ports) == before


def test_retry_of_a_paused_run_waits_and_repeats_the_call_on_the_same_profile(
        chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    calls = ports.calls.count("developer/code")

    out = call(capsys, "retry", thread, ports=ports)

    assert out["status"] == "running" and out["reason"] is None
    assert out["interrupt"]["gate"] == "code"
    assert ports.calls.count("developer/code") == calls + 1
    assert saved_values(thread)["profile"] == CLAUDE_SAVED


def checkpoint_rows(tmp_path):
    """Everything the checkpoint store holds, to see that a refused command changed nothing."""
    with closing(sqlite3.connect(tmp_path / "runs" / "orchestrator.sqlite")) as db:
        return [db.execute(f"SELECT * FROM {table}").fetchall()
                for table in ("checkpoints", "writes")]


def test_retry_with_a_provider_switches_and_repeats_only_the_unfinished_call(
        chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    project_calls = list(ports.calls)

    out = call(capsys, "retry", "--provider", "codex", thread, ports=ports)

    assert out["status"] == "running" and out["reason"] is None
    assert out["interrupt"]["gate"] == "code"
    assert saved_values(thread)["profile"] == CODEX_PROFILE
    assert saved_values(thread)["attempts"] == {"qa_tests": 1, "developer": 1}
    assert ports.calls[:len(project_calls)] == project_calls
    assert ports.calls[len(project_calls):][0] == "developer/code"
    assert ports.calls.count("developer/code") == 2
    assert ports.calls.count("commit 001: tests") == 1
    assert ports.calls.count("po/spec") == 1 and ports.calls.count("qa/tests") == 1
    assert ports.contexts["developer/code"][1] == ports.contexts["developer/code"][0]


def escalated(chosen, tmp_path, capsys):
    """A Claude run whose QA tests failed all three checks."""
    project = project_with(tmp_path, ["claude", "codex"])
    ports = FakePorts(check=[(False, {"error": "collection failed"})] * 3)
    thread = call(capsys, "start", project, "short", "make it", ports=ports)["thread"]
    assert to_end(capsys, ports, thread)["status"] == "escalated"
    return ports, thread


def test_retry_switches_an_escalated_run_and_preserves_its_unfinished_work(
        chosen, tmp_path, capsys):
    ports, thread = escalated(chosen, tmp_path, capsys)
    before, calls = saved_values(thread), list(ports.calls)

    out = call(capsys, "retry", "--provider", "codex", thread, ports=ports)

    after = saved_values(thread)
    assert out["status"] == "running" and out["reason"] is None
    assert out["interrupt"]["gate"] == "tests"
    assert after["profile"] == CODEX_PROFILE
    for key in ("project", "feature", "spec_path", "tasks", "merged", "current", "branch",
                "committed", "attempts"):
        assert after[key] == before[key]
    assert after["resume_at"] is None
    assert ports.calls[:len(calls)] == calls
    assert ports.calls[len(calls):][0] == "qa/tests"
    assert ports.calls.count("po/spec") == 1 and ports.calls.count("po/tasks") == 1
    assert ports.contexts["qa/tests"][-1] == ports.contexts["qa/tests"][-2]


def test_resume_does_not_switch_an_escalated_run(chosen, tmp_path, capsys):
    ports, thread = escalated(chosen, tmp_path, capsys)
    rows, calls = checkpoint_rows(tmp_path), list(ports.calls)

    assert main(["resume", "--provider", "codex", thread], ports=ports) == 2

    assert capsys.readouterr().err == (
        f"thread {thread}: not waiting for a provider choice. Nothing changed.\n")
    assert checkpoint_rows(tmp_path) == rows and ports.calls == calls


@pytest.mark.parametrize("provider, message", [
    ("claude", "THREAD already runs on provider 'claude'; choose another"),
    ("deepseek", "provider 'deepseek' is not allowed by the project's policy"),
])
def test_an_invalid_switch_of_an_escalated_run_changes_nothing(
        chosen, tmp_path, capsys, provider, message):
    ports, thread = escalated(chosen, tmp_path, capsys)
    rows, calls = checkpoint_rows(tmp_path), list(ports.calls)

    assert main(["retry", "--provider", provider, thread], ports=ports) == 2

    assert capsys.readouterr().err == message.replace("THREAD", f"thread {thread}") + "\n"
    assert checkpoint_rows(tmp_path) == rows and ports.calls == calls


def test_switching_an_escalated_run_requires_qualification(chosen, tmp_path, monkeypatch, capsys):
    ports, thread = escalated(chosen, tmp_path, capsys)
    rows, calls = checkpoint_rows(tmp_path), list(ports.calls)
    checked = []

    def unqualified(policy, profile, env, **kwargs):
        checked.append(profile)
        raise AgentError("the provider profile is not qualified", category=ErrorCategory.POLICY)

    monkeypatch.setattr(bootstrap, "check_cli_admission", unqualified)

    assert main(["retry", "--provider", "codex", thread], ports=ports) == 2

    assert capsys.readouterr().err == "the provider profile is not qualified\n"
    assert checked == [CODEX]
    assert checkpoint_rows(tmp_path) == rows and ports.calls == calls


def test_switching_an_escalated_run_without_the_sandbox_changes_nothing(
        chosen, tmp_path, monkeypatch, capsys):
    ports, thread = escalated(chosen, tmp_path, capsys)
    rows, calls = checkpoint_rows(tmp_path), list(ports.calls)

    def missing(project):
        raise SandboxError("test image factory-test:project is missing")

    monkeypatch.setattr(ports, "check_sandbox", missing)

    assert main(["retry", "--provider", "codex", thread], ports=ports) == 2

    assert checkpoint_rows(tmp_path) == rows and ports.calls == calls


@pytest.mark.parametrize("resume_at", [None, ""])
def test_switching_an_escalated_run_without_a_resume_node_changes_nothing(
        chosen, tmp_path, capsys, resume_at):
    ports, thread = escalated(chosen, tmp_path, capsys)
    with bootstrap.open_graph(ports) as graph:
        graph.update_state({"configurable": {"thread_id": thread}}, {"resume_at": resume_at})
    rows, calls = checkpoint_rows(tmp_path), list(ports.calls)

    assert main(["retry", "--provider", "codex", thread], ports=ports) == 2

    assert checkpoint_rows(tmp_path) == rows and ports.calls == calls


def test_resume_with_a_provider_switches_like_retry(chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)

    out = call(capsys, "resume", "--provider", "codex", thread, ports=ports)

    assert out["status"] == "running" and out["reason"] is None
    assert out["interrupt"]["gate"] == "code"
    assert saved_values(thread)["profile"] == CODEX_PROFILE
    assert ports.calls.count("developer/code") == 2


def declare_gemini_model(project):
    with (project / "pyproject.toml").open("a") as handle:
        handle.write('\n[tool.factory.llm.models.gemini.api]\nreviewer = "gemini-3.8-flash"\n')


def test_resume_takes_the_client_of_the_new_provider(chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys, adapters=("claude", "gemini"))
    declare_gemini_model(tmp_path / "project")

    call(capsys, "resume", "--client", "api", "--provider", "gemini", thread, ports=ports)

    assert saved_values(thread)["profile"]["client"] == "api"


@pytest.mark.parametrize("argv", [
    ["resume", "--client", "api", "T"], ["resume", "--provider", "codex", "T", "accept"],
    ["resume", "--provider", "codex", "--provider", "codex", "T"], ["resume", "--provider", "T"],
])
def test_resume_options_without_a_provider_or_with_a_reply_are_usage_errors(
        tmp_path, monkeypatch, capsys, argv):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    ports = FakePorts()

    assert main(argv, ports=ports) == 2

    assert capsys.readouterr() == ("", USAGE + "\n")
    assert list(tmp_path.iterdir()) == [] and ports.calls == []


def test_resume_with_a_provider_of_a_run_that_is_not_paused_changes_nothing(
        tmp_path, monkeypatch, capsys):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    before = call(capsys, "status", thread, ports=ports)

    assert main(["resume", "--provider", "codex", thread], ports=ports) == 2

    assert capsys.readouterr().err == (
        f"thread {thread}: not waiting for a provider choice. Nothing changed.\n")
    assert call(capsys, "status", thread, ports=ports) == before


def test_the_switch_builds_the_ports_for_the_new_profile(chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)

    main(["retry", "--provider", "codex", thread], ports=None)

    assert chosen == [CODEX]


def test_the_switch_takes_the_client_of_the_new_provider(chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys,
                           adapters=("claude", "gemini"))
    declare_gemini_model(tmp_path / "project")

    call(capsys, "retry", "--client", "api", "--provider", "gemini", thread, ports=ports)

    assert saved_values(thread)["profile"] == {
        "provider": "gemini", "client": "api", "endpoint": None, "restrictions": "e2-v1",
        "roles": {"reviewer": {"model": "gemini-3.8-flash", "effort": None}}}


def test_a_provider_the_project_revoked_may_still_be_left(chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    set_policy(tmp_path / "project", ["codex"])  # Claude, the saved provider, is revoked

    call(capsys, "retry", "--provider", "codex", thread, ports=ports)

    assert saved_values(thread)["profile"] == CODEX_PROFILE


def test_the_switch_does_not_depend_on_the_calling_chat(chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    monkeypatch.setenv("FACTORY_CALLER", "gemini")

    call(capsys, "retry", "--provider", "codex", thread, ports=ports)

    assert saved_values(thread)["profile"] == CODEX_PROFILE


def test_a_provider_that_pauses_again_is_left_out_of_the_new_alternatives(
        chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys, errors=(LIMIT, UNAVAILABLE))

    out = call(capsys, "retry", "--provider", "codex", thread, ports=ports)

    assert out == {"thread": thread, "status": "waiting_provider",
                   "reason": "provider unavailable", "interrupt": None,
                   "alternatives": ["claude"], "qualified": False,
                   "message": PHRASES[ErrorCategory.UNAVAILABLE]}
    assert saved_values(thread)["attempts"] == {"qa_tests": 1, "developer": 1}
    assert saved_values(thread)["profile"] == CODEX_PROFILE


@pytest.mark.parametrize("words, message", [
    (["--provider", "nope"], "unknown provider"),
    (["--provider", "codex", "--client", "claude"], "unknown client for this provider"),
    (["--provider", "gemini"], "no adapter for provider 'gemini' yet"),
    (["--provider", "claude"], "THREAD already runs on provider 'claude'; choose another"),
    (["--provider", "deepseek"], "provider 'deepseek' is not allowed by the project's policy"),
])
@pytest.mark.parametrize("command", ["retry", "resume"])
def test_an_invalid_switch_changes_nothing(chosen, tmp_path, monkeypatch, capsys, words, message,
                                           command):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    values, rows, calls = saved_values(thread), checkpoint_rows(tmp_path), list(ports.calls)

    assert main([command, *words, thread], ports=ports) == 2

    assert capsys.readouterr() == ("", message.replace("THREAD", f"thread {thread}") + "\n")
    assert saved_values(thread) == values
    assert checkpoint_rows(tmp_path) == rows
    assert ports.calls == calls and chosen == []


@pytest.mark.parametrize("words", [["--client", "api"], ["--provider"], ["--provider", "codex",
                                                                         "--provider", "codex"]])
def test_a_switch_option_without_a_provider_or_repeated_prints_the_usage(
        chosen, tmp_path, monkeypatch, capsys, words):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    rows = checkpoint_rows(tmp_path)

    assert main(["retry", *words, thread], ports=ports) == 2

    assert capsys.readouterr() == ("", USAGE + "\n")
    assert checkpoint_rows(tmp_path) == rows


@pytest.mark.parametrize("argv", [
    ["retry", "t", "--provider", "codex"],
    ["resume", "--provider", "codex", "t", "accept"],
    ["status", "--provider", "codex", "t"],
])
def test_a_provider_option_is_taken_only_directly_after_start_or_retry(chosen, capsys, argv):
    assert main(argv, ports=FakePorts()) == 2

    assert capsys.readouterr() == ("", USAGE + "\n")


@pytest.mark.parametrize("make", ["gate", "unknown", "done"])
def test_a_switch_of_a_thread_that_is_not_waiting_for_it_changes_nothing(
        chosen, tmp_path, monkeypatch, capsys, make):
    monkeypatch.setattr(bootstrap, "ADAPTERS", ("claude", "codex"))
    project = project_with(tmp_path, ["claude", "codex"])
    ports = FakePorts()
    thread = "nope" if make == "unknown" else call(
        capsys, "start", project, "short", "make it", ports=ports)["thread"]
    if make == "done":
        assert to_end(capsys, ports, thread)["status"] == "done"
    rows, calls = (checkpoint_rows(tmp_path) if make != "unknown" else None), list(ports.calls)

    assert main(["retry", "--provider", "codex", thread], ports=ports) == 2

    assert capsys.readouterr() == (
        "", f"thread {thread}: not waiting for a provider choice. Nothing changed.\n")
    assert ports.calls == calls and chosen == []
    if rows:
        assert checkpoint_rows(tmp_path) == rows


def test_repeating_the_switch_does_not_repeat_finished_work(chosen, tmp_path, monkeypatch,
                                                           capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    call(capsys, "retry", "--provider", "codex", thread, ports=ports)
    rows, calls = checkpoint_rows(tmp_path), list(ports.calls)

    assert main(["retry", "--provider", "codex", thread], ports=ports) == 2

    assert capsys.readouterr().err == (
        f"thread {thread}: not waiting for a provider choice. Nothing changed.\n")
    assert checkpoint_rows(tmp_path) == rows and ports.calls == calls


def test_a_switch_without_the_sandbox_changes_nothing(chosen, tmp_path, monkeypatch, capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    rows = checkpoint_rows(tmp_path)

    def missing(project):
        raise SandboxError("test image factory-test:project is missing")

    ports.check_sandbox = missing

    assert main(["retry", "--provider", "codex", thread], ports=ports) == 2

    assert checkpoint_rows(tmp_path) == rows
    assert saved_values(thread)["profile"] == CLAUDE_SAVED


GAP = {"reason": "outside source_paths of [tool.mutmut]: app.py", "files": ["app.py"]}


def test_cli_shows_the_mutation_gap_gate_and_takes_accept_and_rework(tmp_path, monkeypatch, capsys):
    ports = FakePorts(mutation=[0.0, 0.9], gap=[GAP])
    thread = to_gate(capsys, monkeypatch, tmp_path, ports, "mutation_gap")
    out = call(capsys, "status", thread, ports=ports)
    assert out["interrupt"]["summary"] == GAP
    assert out["interrupt"]["takes"] == ["accept", "rework"]

    out = call(capsys, "resume", thread, "rework", "move it", ports=ports)
    assert ports.contexts["developer/code"][-1]["comment"] == "move it"
    assert out["interrupt"]["gate"] == "code"
    assert to_end(capsys, ports, thread)["status"] == "done"


def test_cli_accepts_the_mutation_gap_gate_and_refuses_claim_ids(tmp_path, monkeypatch, capsys):
    ports = FakePorts(mutation=[0.0], gap=[GAP])
    thread = to_gate(capsys, monkeypatch, tmp_path, ports, "mutation_gap")
    refused(capsys, ports, thread, ["accept", "m_1"], USAGE)
    out = call(capsys, "resume", thread, "accept", ports=ports)
    assert out["interrupt"]["gate"] == "review"
    assert ports.contexts["reviewer/review"][0]["mutation_score"] is None


def test_status_lists_the_tasks_skipped_because_earlier_tasks_built_them(tmp_path, monkeypatch,
                                                                         capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = QaChanges({2: []}, check=[RED, GREEN], agents={("po", "tasks"): [two_tasks()]})
    out = call(capsys, "start", "/p", "short", "make it", ports=ports)
    thread = out["thread"]
    while out["interrupt"]["gate"] != "acceptance":
        out = call(capsys, "resume", thread, "accept", ports=ports)
    assert out["skipped"] == ["002"]
    assert call(capsys, "status", thread, ports=ports)["skipped"] == ["002"]


def test_status_has_no_skipped_key_when_no_task_was_skipped(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts()
    thread = call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]
    assert "skipped" not in call(capsys, "status", thread, ports=ports)
    out = call(capsys, "resume", thread, "accept", ports=ports)
    assert "skipped" not in out


def test_the_tests_gate_shows_why_green_tests_are_flagged(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts(check=[(False, {"passed": 5, "failed": 0})])
    thread = call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]
    call(capsys, "resume", thread, "accept", ports=ports)
    out = call(capsys, "resume", thread, "accept", ports=ports)
    gate = out["interrupt"]
    assert gate["gate"] == "tests" and gate["takes"] == ["accept", "rework"]
    text = gate["summary"]["already_green"]
    assert "green" in text and "before" in text and "5" in text
    assert gate["summary"]["passed"] == 5
    out = call(capsys, "resume", thread, "accept", ports=ports)
    assert out["interrupt"]["gate"] == "review"  # no developer gate in between
    assert "skipped" not in out
