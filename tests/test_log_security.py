"""Confidential data stays outside the factory's diagnostic logs."""
import json
import logging
import os
import stat
import subprocess
import sys

import pytest
from test_make_tests_server import call_tool
from test_make_tests_server import env as env
from test_make_tests_server import server as server
from test_orchestrator_graph import FakePorts, asks, reply
from test_orchestrator_log_events import MutmutPorts, drive
from test_orchestrator_mutation import canned, make_project, stats

from application.agent import AgentError
from domain.replies import ReplyError
from infrastructure.local_ports import LocalPorts
from infrastructure.process import run
from orchestrator.__main__ import main


def test_cli_keeps_arbitrary_confidential_text_out_of_logs(tmp_path, monkeypatch, capsys, logs_dir):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    confidential = "customer-medical-record-opaque-value"
    fake = FakePorts(agents={("po", "spec"): [asks(confidential), reply(
        "po", "spec", spec_path=f"docs/factory/{confidential}/spec.md")]})
    assert main(["start", "/" + confidential, confidential, confidential], ports=fake) == 0
    thread = json.loads(capsys.readouterr().out)["thread"]
    assert main(["resume", thread, "answer", confidential], ports=fake) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "running"
    text = (logs_dir / "debug.log").read_text()
    assert "command=start" in text and "command=resume" in text
    assert confidential not in text


def test_failed_cli_command_omits_command_output_and_exception_contents(
        tmp_path, monkeypatch, capsys, logs_dir):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    confidential = "opaque-confidential-customer-record"

    class CommandPorts(FakePorts):
        def run_agent(self, role, stage, context):
            logging.getLogger("orchestrator." + confidential).error(confidential)
            run([sys.executable, "-c",
                 "import sys; print(sys.argv[1], file=sys.stderr); sys.exit(7)", confidential])

    with pytest.raises(subprocess.CalledProcessError):
        main(["start", "/p", "short", "request"], ports=CommandPorts())
    assert "failed; the state is saved" in capsys.readouterr().err
    for name in ("debug.log", "errors.log"):
        text = (logs_dir / name).read_text()
        assert "process_failed" in text and "exit_code=7" in text
        assert confidential not in text
        assert "CalledProcessError" in text


def test_cli_error_keeps_layered_source_locations_without_confidential_details(
        tmp_path, monkeypatch, capsys, logs_dir):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    confidential = "private-patient-record-in-invalid-agent-reply"
    fake = FakePorts(agents={("po", "spec"): [{"unexpected": confidential}]})
    with pytest.raises(ReplyError):
        main(["start", "/p", "short", "request"], ports=fake)
    assert "failed; the state is saved" in capsys.readouterr().err
    text = (logs_dir / "errors.log").read_text()
    assert "unhandled_error" in text and "ReplyError" in text
    for source in ("orchestrator/__main__.py", "application/graph.py", "domain/replies.py"):
        assert any(line.startswith(f"  {source} line ") for line in text.splitlines())
    assert confidential not in text
    assert "raise ReplyError" not in text and "return node(state)" not in text
    assert "During task" not in text and "reply:" not in text


def test_mcp_keeps_failure_details_out_of_logs(env, request, logs_dir):
    confidential = "patient-name-and-private-diagnosis"
    (env.workspace / "app.py").write_text(f"def one():\n    return '{confidential}'\n")
    result = call_tool(request.getfixturevalue("server"))
    report = json.loads(result["content"][0]["text"])
    assert report["failed"] == 2 and report["runs_left"] == 4
    text = (logs_dir / "debug.log").read_text()
    assert "make_tests_done passed=0 failed=2" in text
    assert confidential not in text and "test_bad" not in text


def test_cli_log_files_are_private_including_existing_files(tmp_path, monkeypatch, logs_dir):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    for name in ("debug.log", "errors.log"):
        path = logs_dir / name
        path.touch(mode=0o666)
        path.chmod(0o666)
    with pytest.raises(Exception):
        main(["start", "/p", "short", "request"],
             ports=FakePorts(agents={("po", "spec"): [{"invalid": True}]}))
    for name in ("debug.log", "errors.log"):
        assert stat.S_IMODE((logs_dir / name).stat().st_mode) == 0o600


def test_successful_cli_secures_existing_error_log_without_creating_one(
        tmp_path, monkeypatch, logs_dir):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    error_log = logs_dir / "errors.log"
    assert main(["status", "unknown"], ports=FakePorts()) == 2
    assert not error_log.exists()
    error_log.write_text("previous diagnostic events\n")
    error_log.chmod(0o666)
    assert main(["status", "unknown"], ports=FakePorts()) == 2
    assert stat.S_IMODE(error_log.stat().st_mode) == 0o600


def test_cli_refuses_log_symlinks_without_disclosing_paths(
        tmp_path, monkeypatch, capsys, logs_dir):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    target = tmp_path / "confidential-patient-name"
    target.write_text("private existing data")
    (logs_dir / "debug.log").symlink_to(target)
    assert main(["status", "unknown"], ports=FakePorts()) == 2
    assert target.read_text() == "private existing data"
    assert capsys.readouterr().err == (
        "warning: logging is unavailable\nthread unknown: not found\n")


def test_cli_process_failure_has_no_raw_traceback(tmp_path, logs_dir):
    blocked = tmp_path / "patient-name-private-record"
    blocked.write_text("not a directory")
    result = subprocess.run([sys.executable, "-m", "orchestrator", "status", "unknown"],
                            capture_output=True, text=True,
                            env={**os.environ, "FACTORY_RUNS_DIR": str(blocked)})
    assert result.returncode == 1
    assert result.stderr == "factory command failed; see diagnostic logs\n"
    assert blocked.name not in (logs_dir / "errors.log").read_text()


def test_mcp_error_keeps_confidential_paths_out_of_stderr(
        env, request, tmp_path, logs_dir):
    private_path = tmp_path / "confidential-patient-record" / "runs.json"
    env.runs = private_path
    process = request.getfixturevalue("server")
    result = call_tool(process)
    assert result["isError"]
    process.terminate()
    process.wait(timeout=10)
    stderr = process.stderr.read()
    assert private_path.parent.name not in stderr
    assert "Traceback" not in stderr
    assert "make_tests_failed" in (logs_dir / "errors.log").read_text()


@pytest.mark.parametrize("valid", [True, False])
def test_cli_agent_responses_stay_out_of_logs(
        valid, tmp_path, monkeypatch, capsys, logs_dir):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    confidential = "opaque-patient-record-from-agent"
    output = reply("po", "spec", summary=confidential)
    raw = json.dumps({"subtype": "success", "result": json.dumps(output),
                      "usage": {"input_tokens": 3, "output_tokens": 4}}) if valid else confidential

    class AgentPorts(FakePorts):
        def run_agent(self, role, stage, context):
            return LocalPorts().run_agent(role, stage, context)

    def launch(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, raw, confidential)

    monkeypatch.setattr(subprocess, "run", launch)
    arguments = ["start", str(tmp_path), "short", "request"]
    if valid:
        assert main(arguments, ports=AgentPorts()) == 0
        summary = json.loads(capsys.readouterr().out)["interrupt"]["summary"]
        assert summary["summary"] == confidential
    else:
        with pytest.raises(AgentError):
            main(arguments, ports=AgentPorts())
    text = (logs_dir / "debug.log").read_text()
    assert "agent_start role=po stage=spec" in text
    assert ("agent_done" if valid else "agent_reply_invalid") in text
    assert confidential not in text
    if not valid:
        errors = (logs_dir / "errors.log").read_text()
        assert "infrastructure/llm/claude.py line " in errors
        assert confidential not in errors


def test_a_mutant_with_a_secret_in_its_name_diff_and_path_stays_out_of_logs(
        tmp_path, monkeypatch, capsys, logs_dir):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    secret = "planted-secret-7f3a"

    results = f"    app/{secret}/x y: survived\n    app.ok__mutmut_1: survived\n"
    diff = f"- token = '{secret}'\n+ token = ''\n"
    runner = canned(stats(killed=1, survived=2), results,
                    {f"app/{secret}/x y": diff, "app.ok__mutmut_1": diff})
    project = make_project(tmp_path / secret)
    assert drive(capsys, MutmutPorts(monkeypatch, project, runner))["status"] == "escalated"
    for name in ("debug.log", "errors.log"):
        path = logs_dir / name
        text = path.read_text() if path.exists() else ""
        assert secret not in text and "token" not in text
    text = (logs_dir / "debug.log").read_text()
    assert "mutation ran=3 killed=1 survived=2" in text
    assert "mutants survived_ids=app.ok__mutmut_1" in text


@pytest.mark.parametrize("stdout, pauses", [
    (json.dumps({"is_error": True, "subtype": "error_during_execution", "api_error_status": 429,
                 "result": "sk-ant-opaque-token and private customer text"}), True),
    ("Traceback: sk-ant-opaque-token and private customer text", False),
    (json.dumps({"subtype": "success", "result": "sk-ant-opaque-token and private customer text"}),
     False),
])
def test_failed_claude_call_keeps_its_output_out_of_logs_and_messages(
        stdout, pauses, tmp_path, monkeypatch, capsys, logs_dir):
    from infrastructure.llm.claude import parse_reply

    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))

    class ClaudePorts(FakePorts):
        def run_agent(self, role, stage, context):
            parse_reply(stdout)

    if pauses:  # a limit pauses the run: no failure, the reason is the category only
        assert main(["start", "/p", "short", "request"], ports=ClaudePorts()) == 0
        assert '"reason": "provider limit"' in capsys.readouterr().out
        texts = [(logs_dir / "debug.log").read_text()]
    else:
        with pytest.raises(AgentError):
            main(["start", "/p", "short", "request"], ports=ClaudePorts())
        captured = capsys.readouterr()
        assert "failed; the state is saved" in captured.err
        texts = [captured.out, captured.err, (logs_dir / "debug.log").read_text(),
                 (logs_dir / "errors.log").read_text()]
        assert "AgentError" in (logs_dir / "errors.log").read_text()
    for text in texts:
        assert "sk-ant-opaque-token" not in text and "private customer" not in text


def test_usage_fields_of_a_log_event_take_numbers_only_and_nothing_else_from_the_client(
        logs_dir):
    from infrastructure import logs

    secret = "sk-ant-opaque-token-in-usage"
    with logs.to_files():
        logs.event(logging.getLogger("orchestrator.ports"), "agent_done", role="po", stage="spec",
                   input_tokens=123, output_tokens=secret, model=secret, provider=secret,
                   service_tier=secret, cache_read_input_tokens=secret)
        logs.event(logging.getLogger("orchestrator.ports"), "agent_done", role="po", stage="spec",
                   input_tokens=None, output_tokens=[secret], model=secret)
    text = (logs_dir / "debug.log").read_text()
    assert "agent_done role=po stage=spec input_tokens=123" in text
    assert secret not in text
    assert text.count("input_tokens") == 1 and "output_tokens" not in text


def test_a_usage_block_with_free_text_from_the_client_stays_out_of_the_logs(
        tmp_path, monkeypatch, logs_dir):
    from infrastructure import logs
    from infrastructure.llm import claude

    secret = "private-customer-text-in-usage"
    raw = json.dumps({"subtype": "success", "result": json.dumps(reply("po", "spec")),
                      "usage": {"input_tokens": 3, "output_tokens": 4, "service_tier": secret,
                                "cache_read_input_tokens": 5, "model": secret}})
    monkeypatch.setattr(claude, "run", lambda cmd, **kwargs: type("Done", (), {"stdout": raw})())
    with logs.to_files():
        claude.ClaudeAgent().run_agent("po", "spec", {"project": str(tmp_path)})
    text = (logs_dir / "debug.log").read_text()
    assert "input_tokens=8 output_tokens=4" in text
    assert secret not in text
