import hashlib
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

from domain.replies import ReplyError
from infrastructure import container, logs
from infrastructure import local_ports as ports
from infrastructure.local_ports import AgentError, LocalPorts
from infrastructure.workspace import REPO_ROOT
from orchestrator.__main__ import main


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
    for line in ("command=start", "node_start node=po_spec", "node_done node=po_spec",
                 "node_wait node=gate_spec gate=spec", "command=resume", "reply=rework",
                 "reply=accept", "result status=running gate=tasks"):
        assert line in text
    assert "первая" not in text and "edge" not in text
    correlation = hashlib.sha256(thread.encode()).hexdigest()[:12]
    assert all(f" thread={correlation} " in line for line in text.splitlines())
    assert not (logs_dir / "errors.log").exists()  # an interrupt is not an error


def test_questions_and_answers_are_not_logged(capsys, logs_dir):
    fake = FakePorts(agents={("po", "spec"): [asks("Какая\nБД?")]})
    assert main(["start", "/p", "short", "make it"], ports=fake) == 0
    thread = json.loads(capsys.readouterr().out)["thread"]
    assert "gate=questions" in read(logs_dir) and "Какая" not in read(logs_dir)
    assert main(["resume", thread, "answer", "SQLite\nWAL"], ports=fake) == 0
    assert capsys.readouterr().err == ""
    assert "reply=answer" in read(logs_dir) and "SQLite" not in read(logs_dir)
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
    correlation = hashlib.sha256(thread.encode()).hexdigest()[:12]
    assert f" ERROR thread={correlation} " in errors
    for part in ("Traceback", "ReplyError", "domain/replies.py line"):
        assert part in errors
    assert "bad reply" not in errors and "During task" not in errors
    debug = read(logs_dir)
    assert "node_failed node=po_spec" in debug and "Traceback" in debug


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


def test_escalation_status_is_logged_without_reason(capsys, logs_dir):
    call(capsys, "start", "/p", "short", "make it", ports=FakePorts(po_changed=[["app.py"]]))
    text = read(logs_dir)
    assert "app.py" not in text
    assert "result status=escalated" in text


def test_a_replay_is_logged_with_the_node_and_no_free_text(capsys, logs_dir):
    ports = FakePorts(po_changed=[["app.py"]])
    thread = call(capsys, "start", "/p", "short", "make it", ports=ports)["thread"]
    call(capsys, "retry", thread, ports=ports)
    text = read(logs_dir)
    assert re.search(r"INFO thread=[a-f0-9]{12} .* replay node=snapshot_po_spec$", text, re.M)
    assert "app.py" not in text


def test_a_refused_command_is_logged(logs_dir):
    assert main(["resume", "nope", "accept"], ports=FakePorts()) == 2
    assert re.search(r"WARNING thread=[a-f0-9]{12} .* refused$", read(logs_dir), re.M)
    assert "nope" not in read(logs_dir)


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


def test_failed_subprocess_logs_counts_without_streams(tmp_path, logs_dir):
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
    assert "process_start" in debug and "exit_code=3 duration=" in debug
    assert "process_failed exit_code=3" in errors
    assert "hunter2" not in debug + errors and "SECRET-STDOUT" not in debug + errors


def test_the_claude_prompt_is_not_logged(monkeypatch, logs_dir):
    monkeypatch.setattr(ports.subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", ""))
    with logs.to_files():
        ports.run(["claude", "-p", "SECRET-PROMPT", "--tools", "Read"])
    text = read(logs_dir)
    assert "process_done exit_code=0" in text and "SECRET" not in text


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
    assert "agent_start role=po stage=spec" in text
    assert "agent_done role=po stage=spec tokens=7 violations=0" in text
    assert "первая" not in text
    assert "SECRET" not in text
    assert not (logs_dir / "errors.log").exists()
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("raw, error", [
    ("x" * 400 + "\nTAIL", AgentError),
    (claude_reply("x" * 400 + "\nTAIL"), AgentError),
    (claude_reply(None), TypeError),
    (json.dumps({"subtype": "success", "result": "{}", "usage": None}), AttributeError)])
def test_an_unusable_agent_reply_logs_only_the_event(tmp_path, monkeypatch, logs_dir, raw, error):
    monkeypatch.setattr(subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, raw, ""))
    with logs.to_files():
        with pytest.raises(error):
            run_po(tmp_path)
    assert "agent_reply_invalid role=po stage=spec" in read(logs_dir)
    assert "TAIL" not in read(logs_dir)
    assert not (logs_dir / "errors.log").exists()


def test_test_mutation_and_path_results_are_logged(tmp_path, monkeypatch, logs_dir):
    junit = ('<testsuite><testcase name="test_a"><failure message="первая&#10;вторая"/>'
             '</testcase><testcase name="test_b"/></testsuite>')
    report = {"passed": 1, "failed": 1, "failures": [{"case": "test_a", "message": "первая"}]}
    runner = FakeMutmut(stats=stats(killed=1, survived=1), results="SECRET-MUTANT: survived\n")

    def run(cmd, **kw):
        if cmd[1:3] in (["-c", "import mutmut"], ["-m", "mutmut"]):
            return runner(cmd, **kw)
        return subprocess.CompletedProcess(cmd, 0, "M  a.py\0", "")

    def container_run(image, app, tests, out, cmd, timeout):
        (out / "report.xml").write_text(junit, encoding="utf-8")
        return container.Result(1, False)
    monkeypatch.setattr(ports, "run", run)
    monkeypatch.setattr(container, "run_container", container_run)
    local, project = LocalPorts(), str(make_project(tmp_path))
    with logs.to_files():
        assert local.verify_code(project, TASK) == (False, report)
        assert local.mutation_score(project, TASK) == 0.5
        assert local.surviving_mutants(project, TASK) == [
            {"name": "SECRET-MUTANT", "diff": "- x = 1\n+ x = 2\n"}]
        assert local.changed_paths(project) == ["a.py"]
    text = read(logs_dir)
    assert "make_tests_done passed=1 failed=1 error=False" in text
    assert "первая" not in text
    assert text.count("mutation ran=2 killed=1 survived=1 no_tests=0 crashed=0 score=0.5 "
                      "threshold=0.8 survivors=1") == 1
    assert len(runner.mutmut("run")) == 1
    assert "changed_paths paths=1" in text
    assert "SECRET" not in text and "- x = 1" not in text and "+ x = 2" not in text
    assert not (logs_dir / "errors.log").exists()


def mutation_log(tmp_path, monkeypatch, logs_dir, killed, survived, no_tests, results, task=TASK):
    runner = FakeMutmut(stats=stats(killed=killed, survived=survived, no_tests=no_tests),
                        results=results)
    monkeypatch.setattr(ports, "run", runner)
    with logs.to_files():
        LocalPorts().surviving_mutants(str(make_project(tmp_path)), task)
    return read(logs_dir)


def test_mutation_log_counts_every_kind_with_score_and_threshold(tmp_path, monkeypatch, logs_dir):
    results = "".join(f"    app.m_{i}__mutmut_1: {status}\n" for i, status in enumerate(
        ["survived"] * 3 + ["no tests"] + ["killed"] * 9))
    text = mutation_log(tmp_path, monkeypatch, logs_dir, 9, 3, 1, results)
    assert ("mutation ran=13 killed=9 survived=3 no_tests=1 crashed=0 score=0.69 "
            "threshold=0.8") in text


def test_mutants_log_identifiers_by_kind_without_diffs(tmp_path, monkeypatch, logs_dir):
    results = ("    app.a__mutmut_1: survived\n    app.a__mutmut_2: killed\n"
               "    app.b__mutmut_1: no tests\n    app.c__mutmut_1: segfault\n"
               "    app.c__mutmut_2: check was interrupted by user\n")
    text = mutation_log(tmp_path, monkeypatch, logs_dir, 1, 1, 1, results)
    assert re.search(r"mutants survived_ids=app.a__mutmut_1 no_tests_ids=app.b__mutmut_1 "
                     r"crashed_ids=app.c__mutmut_1,app.c__mutmut_2$", text, re.M)
    assert "- x = 1" not in text and "+ x = 2" not in text


def test_more_than_twenty_remaining_mutants_log_twenty_and_the_rest_as_a_count(
        tmp_path, monkeypatch, logs_dir):
    results = "".join(f"    app.m__mutmut_{i}: survived\n" for i in range(1, 26))
    text = mutation_log(tmp_path, monkeypatch, logs_dir, 0, 25, 0, results)
    (line,) = [line for line in text.splitlines() if " mutants " in line]
    assert line.count("__mutmut_") == 20 and "app.m__mutmut_20" in line
    assert "app.m__mutmut_21" not in line and line.endswith(" more=5")
    assert "mutation ran=25 killed=0 survived=25" in text


@pytest.mark.parametrize("name", ["app/a b.py x", "app.a\x1b[31m__mutmut_1", "a" * 121, "app.é"])
def test_an_identifier_outside_the_pattern_is_dropped_and_the_counts_stay(
        tmp_path, monkeypatch, logs_dir, name):
    results = f"    {name}: survived\n    app.ok__mutmut_1: survived\n"
    text = mutation_log(tmp_path, monkeypatch, logs_dir, 0, 2, 0, results)
    assert "mutation ran=2 killed=0 survived=2" in text
    assert re.search(r"mutants survived_ids=app.ok__mutmut_1$", text, re.M)
    assert name not in text and "a b" not in text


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
    assert err == "warning: logging is unavailable\n"
    assert str(path) not in err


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
    assert len(err) == 2 and err[1].startswith("thread ")
    assert_one_warning(err[0] + "\n", path)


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
    assert capsys.readouterr().err == "warning: logging is unavailable\n"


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


@pytest.mark.parametrize("changed", [["app.py"], []])
def test_a_rejected_path_check_logs_no_paths(capsys, logs_dir, changed):
    fake = FakePorts(changed=[changed], check=[(False, {"failures": ["SECRET-REPORT"]})])
    thread = call(capsys, "start", "/p", "short", "make it", ports=fake)["thread"]
    for _ in range(2):
        out = call(capsys, "resume", thread, "accept", ports=fake)
    assert out["interrupt"]["gate"] == "tests"
    text = read(logs_dir)
    assert "node_done node=check_tests" in text
    assert "offending_paths" not in text and "app.py" not in text
    assert "nothing was written" not in text and "SECRET" not in text
