import json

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


def test_claude_command_is_restricted(tmp_path):
    cmd = LocalPorts().claude_command("do it", tmp_path / "context.md", tmp_path / "s.json",
                                      tmp_path / "mcp.json", "mcp__box__make_tests")
    assert cmd[:3] == ["claude", "-p", "do it"]
    assert "--strict-mcp-config" in cmd
    assert cmd[cmd.index("--permission-mode") + 1] == "dontAsk"
    assert "Bash" not in cmd[cmd.index("--tools") + 1]
