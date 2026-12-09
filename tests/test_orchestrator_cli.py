import json
import sqlite3

import pytest
from test_orchestrator_graph import FakePorts, asks

from application.agent import RunProfile
from application.ports import SandboxError
from infrastructure import bootstrap
from infrastructure.llm.claude import ClaudeAgent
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
    (["reject"], USAGE),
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


@pytest.mark.parametrize("asked, words", [(False, []), (True, ["answer"])])
def test_resume_without_word_or_answer_text_is_refused(tmp_path, monkeypatch, capsys,
                                                       asked, words):
    agents = {("po", "spec"): [asks("DB?")]} if asked else None
    ports = FakePorts(agents=agents)
    thread = start(capsys, monkeypatch, tmp_path, ports)
    refused(capsys, ports, thread, words, USAGE)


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
    assert "Bash" not in cmd[cmd.index("--tools") + 1]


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
    ["resume"], ["resume", "t1"], ["resume", "accept"],
    ["resume", "", "accept"], ["resume", "  ", "rework"], ["resume", "\t", "rework", "fix"],
    ["resume", "", "answer", "SQLite"],
    # resume: unknown reply word
    ["resume", "t1", ""], ["resume", "t1", "rewrok"], ["resume", "t1", "Accept"],
    ["resume", "t1", "Rework", "fix"], ["resume", "t1", "ANSWER", "SQLite"],
    ["resume", "t1", " accept"],
    # resume: extra words after accept, an answer that is missing, unquoted or blank
    ["resume", "t1", "accept", "it"], ["resume", "t1", "accept", ""],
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
    assert len(sqlite_connections) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        sqlite_connections[0].execute("SELECT 1")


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

    def assemble(profile=None):
        built.append(profile)
        return FakePorts()

    monkeypatch.setattr(bootstrap, "LocalPorts", assemble)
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
    project = project_with(tmp_path, ["claude", "codex"])

    err = refused_start(capsys, "--provider", "codex", project, "short", "make it")

    assert err == "no adapter for provider 'codex' yet\n"
    assert chosen == []


def test_explicit_client_of_the_provider_is_accepted(chosen, capsys):
    call(capsys, "start", "--client", "claude", "/p", "short", "make it", ports=None)

    assert chosen == [CLAUDE_PROFILE]


def test_client_of_another_provider_is_refused(chosen, capsys):
    err = refused_start(capsys, "--client", "api", "/p", "short", "make it")

    assert err == "unknown client for this provider\n"
    assert chosen == []


def test_the_caller_chooses_the_provider_when_nothing_is_explicit(chosen, tmp_path, monkeypatch,
                                                                  capsys):
    monkeypatch.setenv("FACTORY_CALLER", "codex")
    project = project_with(tmp_path, ["claude", "codex"])

    err = refused_start(capsys, project, "short", "make it")

    assert err == "no adapter for provider 'codex' yet\n"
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
    ["resume", "t", "accept", "--provider", "claude"],
    ["resume", "--provider", "claude", "t", "accept"],
    ["retry", "--provider", "claude", "t"],
    ["status", "--client", "claude", "t"],
])
def test_only_start_takes_provider_options(chosen, capsys, argv):
    assert main(argv, ports=FakePorts()) == 2

    assert capsys.readouterr() == ("", USAGE + "\n")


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
