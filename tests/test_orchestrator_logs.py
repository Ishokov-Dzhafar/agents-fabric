import json
import logging
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_orchestrator_graph import FakePorts, asks
from test_orchestrator_mutation import TASK, FakeMutmut, make_project, stats

from orchestrator.__main__ import main
from orchestrator.domain.replies import ReplyError
from orchestrator.infrastructure import local_ports as ports
from orchestrator.infrastructure import logs
from orchestrator.infrastructure.local_ports import AgentError, LocalPorts
from orchestrator.infrastructure.workspace import REPO_ROOT


@pytest.fixture(autouse=True)
def runs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


def read(logs_dir, name="debug.log"):
    return (logs_dir / name).read_text(encoding="utf-8")


def call(capsys, *argv, ports):
    assert main(list(argv), ports=ports) == 0
    return json.loads(capsys.readouterr().out)


def test_default_folder_is_logs_in_the_repo(monkeypatch):
    monkeypatch.delenv("FACTORY_LOGS_DIR")
    assert logs.folder() == REPO_ROOT / "logs"


def test_a_relative_override_becomes_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FACTORY_LOGS_DIR", "here")
    assert logs.folder() == tmp_path.resolve() / "here"


def test_debug_log_traces_a_thread(capsys, logs_dir):
    fake = FakePorts()
    assert main(["start", "/p", "short", "первая\nвторая"], ports=fake) == 0
    out = capsys.readouterr()
    thread = json.loads(out.out)["thread"]
    assert out.err == ""
    call(capsys, "resume", thread, "rework", "more", "edge\ncases", ports=fake)
    call(capsys, "resume", thread, "accept", ports=fake)
    text = read(logs_dir)
    for line in ("command=start", "feature=short", "node po_spec start", "node po_spec done",
                 "node gate_spec waits gate=spec task=None", "command=resume", "reply=rework",
                 "reply=accept", "result status=running gate=tasks"):
        assert line in text
    # The user's texts: whole, each on its record's one line, so a grep by thread finds them.
    assert re.search(r' DEBUG .* request="первая\\nвторая"$', text, re.M)
    assert re.search(r' DEBUG .* resume=\{"decision": "rework", "comment": "more edge\\ncases"\}$',
                     text, re.M)
    assert all(f" thread={thread} " in line for line in text.splitlines())
    assert not (logs_dir / "errors.log").exists()  # an interrupt is not an error


def test_questions_and_answers_are_logged(capsys, logs_dir):
    fake = FakePorts(agents={("po", "spec"): [asks("Какая\nБД?")]})
    assert main(["start", "/p", "short", "make it"], ports=fake) == 0
    thread = json.loads(capsys.readouterr().out)["thread"]
    assert re.search(r' DEBUG .* questions=\["Какая\\nБД\?"\]$', read(logs_dir), re.M)
    assert main(["resume", thread, "answer", "SQLite\nWAL"], ports=fake) == 0
    assert capsys.readouterr().err == ""
    assert re.search(r' DEBUG .* resume=\{"answer": "SQLite\\nWAL"\}$', read(logs_dir), re.M)
    assert not (logs_dir / "errors.log").exists()


def test_a_runtime_error_goes_to_both_logs_once(capsys, logs_dir):
    fake = FakePorts(agents={("po", "spec"): [{"nope": 1}]})
    with pytest.raises(ReplyError):
        main(["start", "/p", "short", "make it"], ports=fake)
    err = capsys.readouterr().err
    thread = re.match(r"thread (\w+) failed", err)[1]
    assert err == (f"thread {thread} failed; the state is saved. Fix the cause, then run: "
                   f"python -m orchestrator retry {thread}\n")
    errors = read(logs_dir, "errors.log")
    assert errors.count(" ERROR ") == 1
    assert f" ERROR thread={thread} " in errors
    for part in ("Traceback", "ReplyError: bad reply from po/spec",
                 "During task with name 'po_spec'"):
        assert part in errors
    debug = read(logs_dir)
    assert "node po_spec failed" in debug and "Traceback" in debug


def break_runs_dir(tmp_path, monkeypatch):
    """The next command raises before the graph runs: its runs folder is a file."""
    path = tmp_path / "not-a-folder"
    path.write_text("")
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(path))


def test_an_error_before_the_graph_runs_is_logged(tmp_path, monkeypatch, logs_dir):
    break_runs_dir(tmp_path, monkeypatch)
    with pytest.raises(FileExistsError):
        main(["start", "/p", "short", "make it"], ports=FakePorts())
    errors = read(logs_dir, "errors.log")
    assert "Traceback" in errors and "FileExistsError" in errors


def test_escalation_status_and_reason_are_logged(capsys, logs_dir):
    call(capsys, "start", "/p", "short", "make it", ports=FakePorts(po_changed=[["app.py"]]))
    text = read(logs_dir)
    assert "po changed other files: ['app.py']" in text
    assert "result status=escalated gate=None" in text


def test_a_refused_command_is_logged(logs_dir):
    assert main(["resume", "nope", "accept"], ports=FakePorts()) == 2
    assert re.search(r"WARNING thread=nope .* refused: thread nope: nothing to resume",
                     read(logs_dir))


def test_commands_log_once_without_leaking_records_after_success_or_failure(
        tmp_path, monkeypatch, capsys, logs_dir):
    seen = []
    handler = logging.Handler()
    handler.emit = seen.append
    logging.getLogger().addHandler(handler)
    try:
        for _ in range(2):
            assert main(["status", "t1"], ports=FakePorts()) == 2
            assert capsys.readouterr() == ("", "thread t1: not found\n")
        break_runs_dir(tmp_path, monkeypatch)
        with pytest.raises(FileExistsError):
            main(["start", "/p", "short", "make it"], ports=FakePorts())
        assert capsys.readouterr().err == ""
        monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "after"))
        assert main(["status", "t1"], ports=FakePorts()) == 2
        assert capsys.readouterr() == ("", "thread t1: not found\n")
        assert seen == []
        debug, errors = read(logs_dir), read(logs_dir, "errors.log")
        assert debug.count("command=status") == 3
        assert errors.count(" ERROR ") == 1
        logging.getLogger("orchestrator").warning("outside-command")
        assert read(logs_dir) == debug
        assert read(logs_dir, "errors.log") == errors
        assert [record.getMessage() for record in seen] == ["outside-command"]
    finally:
        logging.getLogger().removeHandler(handler)


def test_failed_subprocess_logs_masked_stderr_and_no_stdout(tmp_path, logs_dir):
    script = tmp_path / "fail.py"
    script.write_text("import sys\n"
                      "print('SECRET-STDOUT')\n"
                      "print('fatal: https://me:hunter2@host/x', file=sys.stderr)\n"
                      "sys.exit(3)\n")
    with logs.to_files("t1"):
        assert ports.run([sys.executable, str(script)], check=False).returncode == 3
        assert not (logs_dir / "errors.log").exists()  # an expected failure
        with pytest.raises(subprocess.CalledProcessError) as info:
            ports.run([sys.executable, str(script)])
    assert info.value.returncode == 3 and "hunter2" in info.value.stderr
    debug, errors = read(logs_dir), read(logs_dir, "errors.log")
    assert "run: " in debug and "exit 3 after" in debug
    assert "https://***@host/x" in debug and "https://***@host/x" in errors
    assert "hunter2" not in debug + errors and "SECRET-STDOUT" not in debug + errors


def test_the_claude_prompt_is_not_logged(monkeypatch, logs_dir):
    monkeypatch.setattr(ports.subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", ""))
    with logs.to_files():
        ports.run(["claude", "-p", "SECRET-PROMPT", "--tools", "Read"])
    text = read(logs_dir)
    assert "claude -p '<prompt>' --tools Read" in text and "SECRET" not in text


def claude_reply(result):
    return json.dumps({"subtype": "success", "result": result,
                       "usage": {"input_tokens": 3, "output_tokens": 4}})


def run_po(tmp_path):
    return LocalPorts().run_agent("po", "spec", {"project": str(tmp_path),
                                                 "request": "SECRET-CONTEXT"})


def test_agent_run_and_reply_are_logged_without_context(tmp_path, monkeypatch, capsys, logs_dir):
    raw = claude_reply('{"summary": "первая\\nвторая"}')

    def claude(cmd, **kwargs):
        assert cmd[:2] == ["claude", "-p"]
        assert kwargs["cwd"] == tmp_path
        context = Path(cmd[cmd.index("--append-system-prompt-file") + 1])
        assert "SECRET-CONTEXT" in context.read_text()
        return subprocess.CompletedProcess(cmd, 0, raw, "")
    monkeypatch.setattr(subprocess, "run", claude)
    with logs.to_files():
        result = run_po(tmp_path)
    assert result.output == {"summary": "первая\nвторая"}
    assert result.tokens == 7
    text = read(logs_dir)
    assert f"agent start role=po stage=spec project={tmp_path}" in text
    assert "agent done role=po stage=spec tokens=7 violations=[]" in text
    assert re.search(r' DEBUG .* agent reply role=po stage=spec '
                     r'\{"summary": "первая\\nвторая"\}$', text, re.M)
    assert "SECRET" not in text
    assert not (logs_dir / "errors.log").exists()
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("raw, error", [
    ("x" * 400 + "\nTAIL", AgentError),
    (claude_reply("x" * 400 + "\nTAIL"), AgentError),
    (claude_reply(None), TypeError),
    (json.dumps({"subtype": "success", "result": "{}", "usage": None}), AttributeError)])
def test_an_unusable_agent_reply_is_logged_whole(tmp_path, monkeypatch, logs_dir, raw, error):
    monkeypatch.setattr(subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, raw, ""))
    with logs.to_files():
        with pytest.raises(error):
            run_po(tmp_path)
    line = f"unusable agent reply role=po stage=spec {json.dumps(raw)}"
    assert re.search(" DEBUG .* " + re.escape(line) + "$", read(logs_dir), re.M)
    assert not (logs_dir / "errors.log").exists()


def test_test_mutation_and_path_results_are_logged(tmp_path, monkeypatch, logs_dir):
    report = {"passed": 1, "failed": 1,
              "failures": [{"case": "test_a", "message": "первая\nвторая"}]}
    runner = FakeMutmut(stats=stats(killed=1, survived=1), results="SECRET-MUTANT: survived\n")

    def run(cmd, **kw):
        if cmd[1:3] in (["-c", "import mutmut"], ["-m", "mutmut"]):
            return runner(cmd, **kw)
        return subprocess.CompletedProcess(
            cmd, 0, "M  a.py\0" if "status" in cmd else json.dumps(report), "")
    monkeypatch.setattr(ports, "run", run)
    local, project = LocalPorts(), str(make_project(tmp_path))
    with logs.to_files():
        assert local.verify_code(project, TASK) == (False, report)
        assert local.mutation_score(project, TASK) == 0.5
        assert local.surviving_mutants(project, TASK) == [
            {"name": "SECRET-MUTANT", "diff": "- x = 1\n+ x = 2\n"}]
        assert local.changed_paths(project) == ["a.py"]
    text = read(logs_dir)
    assert f"make_tests project={project} passed=1 failed=1 error=None" in text
    assert re.search(r' DEBUG .* make_tests failures project=' + re.escape(project) +
                     r' \[\{"case": "test_a", '
                     r'"message": "первая\\nвторая"\}\]$', text, re.M)
    assert text.count("mutation task=001 score=0.5 survivors=1") == 1
    assert len(runner.mutmut("run")) == 1
    assert "changed paths: ['a.py']" in text
    assert "SECRET" not in text and "- x = 1" not in text and "+ x = 2" not in text
    assert not (logs_dir / "errors.log").exists()


def folder_is_a_file(path):
    path.write_text("")


def parent_is_read_only(path):
    path.parent.mkdir()
    path.parent.chmod(0o500)


def debug_log_is_unwritable(path):
    (path / "debug.log").mkdir(parents=True)  # opening it fails, even for root


@pytest.fixture
def broken_logs(tmp_path, monkeypatch):
    path = tmp_path / "parent" / "logs"

    def make(break_it):
        if break_it is not parent_is_read_only:
            path.parent.mkdir()
        break_it(path)
        monkeypatch.setenv("FACTORY_LOGS_DIR", str(path))
        return path
    yield make
    if path.parent.exists():
        path.parent.chmod(0o700)


def assert_one_warning(err, path):
    assert err.startswith("warning: logging is unavailable: ") and err.count("\n") == 1
    assert str(path) in err


@pytest.mark.parametrize("break_it", [folder_is_a_file, parent_is_read_only,
                                      debug_log_is_unwritable])
def test_a_command_runs_when_logs_cannot_be_written(capsys, broken_logs, break_it):
    path = broken_logs(break_it)
    assert main(["status", "t1"], ports=FakePorts()) == 2  # as with logging: not found
    out = capsys.readouterr()
    warning, message = out.err.splitlines(keepends=True)
    assert (out.out, message) == ("", "thread t1: not found\n")
    assert_one_warning(warning, path)
    with logs.to_files():
        assert ports.run([sys.executable, "-c", "pass"]).returncode == 0
    assert_one_warning(capsys.readouterr().err, path)  # one per to_files, not per record


def test_an_unwritable_errors_log_keeps_the_original_error(capsys, broken_logs):
    path = broken_logs(lambda path: (path / "errors.log").mkdir(parents=True))
    fake = FakePorts(agents={("po", "spec"): [{"nope": 1}]})
    with pytest.raises(ReplyError):
        main(["start", "/p", "short", "make it"], ports=fake)
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 2 and err[0].startswith("thread ")
    assert_one_warning(err[1] + "\n", path)


def test_a_removed_logs_folder_keeps_the_original_error(capsys, logs_dir):
    with pytest.raises(KeyError, match="original"):
        with logs.to_files():
            shutil.rmtree(logs_dir)
            raise KeyError("original")
    assert_one_warning(capsys.readouterr().err, logs_dir)


def test_a_failing_close_keeps_the_original_error(capsys, monkeypatch):
    close = logging.FileHandler.close

    def full_disk(handler):
        close(handler)
        raise OSError("disk is full")
    monkeypatch.setattr(logging.FileHandler, "close", full_disk)
    with pytest.raises(KeyError, match="original"):
        with logs.to_files():
            raise KeyError("original")
    assert capsys.readouterr().err == "warning: logging is unavailable: disk is full\n"


def test_records_stay_away_from_root_handlers():
    seen = []
    handler = logging.Handler()
    handler.emit = seen.append
    logging.getLogger().addHandler(handler)  # as MCPServer does, printing to stderr
    try:
        with logs.to_files():
            logging.getLogger("orchestrator.cli").error("boom")
    finally:
        logging.getLogger().removeHandler(handler)
    assert seen == []


@pytest.mark.parametrize("changed, offending", [(["app.py"], "['app.py']"), ([], "[]")])
def test_a_rejected_path_check_logs_only_the_offending_paths(capsys, logs_dir, changed,
                                                             offending):
    fake = FakePorts(changed=[changed], check=[(False, {"failures": ["SECRET-REPORT"]})])
    thread = call(capsys, "start", "/p", "short", "make it", ports=fake)["thread"]
    for _ in range(2):
        out = call(capsys, "resume", thread, "accept", ports=fake)
    assert out["interrupt"]["gate"] == "tests"
    text = read(logs_dir)
    assert re.search(r"node check_tests done .*'offending_paths': " + re.escape(offending), text)
    assert text.count("offending_paths") == 1
    assert "nothing was written" not in text and "SECRET" not in text
