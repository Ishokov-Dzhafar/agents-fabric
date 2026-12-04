import json
import sqlite3
from types import SimpleNamespace

import pytest
from test_orchestrator_graph import FakePorts, asks

from orchestrator.__main__ import USAGE, main, refusal
from orchestrator.ports import LocalPorts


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
    waiting = call(capsys, "status", thread, ports=ports)["interrupt"]
    calls = list(ports.calls)
    assert main(["resume", thread, *words], ports=ports) == 2
    assert message in capsys.readouterr().err
    assert ports.calls == calls
    assert call(capsys, "status", thread, ports=ports)["interrupt"] == waiting


def start(capsys, monkeypatch, tmp_path, ports):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    return call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]


@pytest.mark.parametrize("words, message", [
    (["rewrok"], USAGE),
    (["reject"], USAGE),
    (["Accept"], USAGE),
    (["answer", "x"], "takes only accept | rework"),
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
    refused(capsys, ports, thread, words, "takes only answer")
    out = call(capsys, "resume", thread, "answer", "SQLite", ports=ports)
    assert out["interrupt"]["gate"] == "spec"


@pytest.mark.parametrize("asked, words", [(False, []), (True, ["answer"])])
def test_resume_without_word_or_answer_text_is_refused(tmp_path, monkeypatch, capsys,
                                                       asked, words):
    agents = {("po", "spec"): [asks("DB?")]} if asked else None
    ports = FakePorts(agents=agents)
    thread = start(capsys, monkeypatch, tmp_path, ports)
    refused(capsys, ports, thread, words, USAGE)


@pytest.mark.parametrize("words", [["rework", "fix"], ["answer", "x"]])
def test_resume_at_merge_takes_only_accept(tmp_path, monkeypatch, capsys, words):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    for _ in range(50):
        out = call(capsys, "status", thread, ports=ports)
        if out["interrupt"]["gate"] == "merge":
            break
        call(capsys, "resume", thread, "accept", ports=ports)
    refused(capsys, ports, thread, words, "takes only accept")
    out = call(capsys, "resume", thread, "accept", ports=ports)
    assert out["interrupt"]["gate"] == "acceptance"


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


@pytest.mark.parametrize("reply, message", [
    (["answer", "x"], None),
    (["accept"], 'thread t1: gate brand-new takes only answer "<text>". Nothing changed.'),
])
def test_refusal_takes_the_words_from_the_waiting_gate(reply, message):
    waiting = SimpleNamespace(value={"gate": "brand-new", "takes": ["answer"]})
    snapshot = SimpleNamespace(next=("brand-new",), interrupts=[waiting])
    assert refusal("resume", "t1", snapshot, reply) == message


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
    cmd = LocalPorts().claude_command("do it", tmp_path / "context.md", tmp_path / "s.json",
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
    ["start", " /no such/path ", "Not A Slug!", " first\nsecond "],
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
    assert len(sqlite_connections) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        sqlite_connections[0].execute("SELECT 1")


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
