import json

import pytest
from test_orchestrator_graph import FakePorts, asks

from orchestrator.__main__ import main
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


def test_cli_answer(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    ports = FakePorts(agents={("po", "spec"): [asks("DB?")]})
    thread = call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]
    out = call(capsys, "resume", thread, "answer", "SQLite", ports=ports)
    assert out["interrupt"]["gate"] == "spec"
    assert ports.contexts["po/spec"][1]["answers"][0]["answer"] == "SQLite"


def refused(capsys, ports, thread, words, allowed):
    """`resume` exits 2, names the allowed words and leaves the thread where it was."""
    waiting = call(capsys, "status", thread, ports=ports)["interrupt"]
    calls = list(ports.calls)
    assert main(["resume", thread, *words], ports=ports) == 2
    assert f"takes only {allowed}" in capsys.readouterr().err
    assert ports.calls == calls
    assert call(capsys, "status", thread, ports=ports)["interrupt"] == waiting


def start(capsys, monkeypatch, tmp_path, ports):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    return call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]


@pytest.mark.parametrize("words", [["rewrok"], ["reject"], ["Accept"], ["answer", "x"]])
def test_resume_refuses_a_word_the_gate_does_not_take(tmp_path, monkeypatch, capsys, words):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    refused(capsys, ports, thread, words, "accept | rework")
    out = call(capsys, "resume", thread, "accept", ports=ports)
    assert out["interrupt"]["gate"] == "tasks"


@pytest.mark.parametrize("words", [["accept"], ["rework", "x"]])
def test_resume_at_questions_takes_only_answer(tmp_path, monkeypatch, capsys, words):
    ports = FakePorts(agents={("po", "spec"): [asks("DB?")]})
    thread = start(capsys, monkeypatch, tmp_path, ports)
    refused(capsys, ports, thread, words, "answer")
    out = call(capsys, "resume", thread, "answer", "SQLite", ports=ports)
    assert out["interrupt"]["gate"] == "spec"


@pytest.mark.parametrize("asked, words", [(False, []), (True, ["answer"])])
def test_resume_without_word_or_answer_text_is_refused(tmp_path, monkeypatch, capsys,
                                                       asked, words):
    agents = {("po", "spec"): [asks("DB?")]} if asked else None
    ports = FakePorts(agents=agents)
    thread = start(capsys, monkeypatch, tmp_path, ports)
    refused(capsys, ports, thread, words, "answer" if asked else "accept | rework")


@pytest.mark.parametrize("words", [["rework", "fix"], ["answer", "x"]])
def test_resume_at_merge_takes_only_accept(tmp_path, monkeypatch, capsys, words):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    for _ in range(50):
        out = call(capsys, "status", thread, ports=ports)
        if out["interrupt"]["gate"] == "merge":
            break
        call(capsys, "resume", thread, "accept", ports=ports)
    refused(capsys, ports, thread, words, "accept")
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
    refused(capsys, ports, thread, words, "answer" if asked else "accept | rework")


def test_resume_rework_keeps_every_comment_word(tmp_path, monkeypatch, capsys):
    ports = FakePorts()
    thread = start(capsys, monkeypatch, tmp_path, ports)
    call(capsys, "resume", thread, "rework", "more", "edge", "cases", ports=ports)
    assert ports.contexts["po/spec"][1]["comment"] == "more edge cases"


def test_claude_command_is_restricted(tmp_path):
    cmd = LocalPorts().claude_command("do it", tmp_path / "context.md", tmp_path / "s.json",
                                      tmp_path / "mcp.json", "mcp__box__make_tests")
    assert cmd[:3] == ["claude", "-p", "do it"]
    assert "--strict-mcp-config" in cmd
    assert cmd[cmd.index("--permission-mode") + 1] == "dontAsk"
    assert "Bash" not in cmd[cmd.index("--tools") + 1]
