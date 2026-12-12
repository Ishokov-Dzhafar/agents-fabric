"""UT-9 review hardening: launch mechanism, clean failures, journal path/number/mode rules.

Assumed rules (decision-free items of the UT-9 review):
- M1: `python -P -m orchestrator.role_tools_server` with PYTHONPATH=<repo> works from a project
  folder that has its own `orchestrator/` and `domain/`.
- M2: from the repo root without PYTHONPATH the server works, or fails with one clean stderr line,
  exit code 2, no traceback, no absolute path; an ImportError is just as clean.
- M4: a journal path/prefix is logged verbatim only if it matches `[\\w.@+-]+(/[\\w.@+-]+)*` with no
  `..` segment (an empty prefix stays empty); anything else is `<masked>`.
- M6: FACTORY_RUNS_DIR empty or relative is a bad launch (exit 2) or falls back to the default,
  never to the working folder.
- L1: run folder 0700, journal 0600 even when they pre-exist wider; a symlinked run folder or
  journal is refused (nothing written through the link).
- L2: huge integers are not logged verbatim.
- L3: a `tools/call` refused before dispatch still writes one record: tool `<invalid>`, ok false.
"""
import errno
import json
import os
import re
import shutil
import stat
import subprocess
import sys

import pytest
from test_make_tests_server import make_dirs
from test_role_tools_mcp import (
    FAKE_CONTAINER,
    KEYS,
    OUTCOME,
    READ,
    ROOT,
    Env,
    Server,
    snapshot,
)

from infrastructure.llm.role_tools import ToolContext, dispatch

SAFE = re.compile(r"[\w.@+-]+(/[\w.@+-]+)*")
MASKED = "<masked>"
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                   "clientInfo": {"name": "t", "version": "0"}}}


@pytest.fixture
def env(tmp_path, logs_dir):
    state = Env(tmp_path, logs_dir)
    yield state
    for server in state.servers:
        server.stop()


def launch(env, argv=("-m", "orchestrator.role_tools_server"), **extra):
    server = Server(env.environ("reviewer", "review", **extra), env.project, argv)
    env.servers.append(server)
    return server


def run_once(cwd, environ, message=INIT):
    return subprocess.run([sys.executable, "-m", "orchestrator.role_tools_server"],
                          input=json.dumps(message) + "\n", capture_output=True, text=True,
                          env=environ, cwd=cwd, timeout=60)


def clean_failure(proc):
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert "Traceback" not in proc.stderr
    assert len(proc.stderr.strip().splitlines()) == 1
    assert str(ROOT) not in proc.stderr
    assert not re.search(r"(?<![\w.])/[\w.-]+/", proc.stderr)


# --- M1: a project with its own packages --------------------------------------------------------

def test_dash_p_launch_works_in_a_project_with_its_own_orchestrator_and_domain(env):
    for name in ("orchestrator", "domain", "infrastructure"):
        (env.project / name).mkdir()
        (env.project / name / "__init__.py").write_text("raise SystemExit(99)\n")
    server = launch(env, argv=("-P", "-m", "orchestrator.role_tools_server"),
                    PYTHONPATH=FAKE_CONTAINER)
    server.initialize()
    assert "read_project_file" in {tool["name"] for tool in server.tools()}
    assert server.call("read_project_file", READ)["ok"] is True


# --- M2: no PYTHONPATH, clean failures ----------------------------------------------------------

def test_from_the_repo_root_without_pythonpath_it_works_or_fails_cleanly(env):
    proc = run_once(ROOT, env.environ("reviewer", "review", PYTHONPATH=None))
    if proc.returncode == 0 and proc.stdout.strip():
        assert "result" in json.loads(proc.stdout.splitlines()[0])
    else:
        clean_failure(proc)


@pytest.mark.parametrize("message", ["secret /Users/bob/private/place", "plain failure"])
def test_an_import_error_in_the_layers_is_clean(env, tmp_path, message):
    # A copy of the entry point in a fake repository whose layers fail to import: the server puts
    # its own repository first on the path, so only a broken repository itself can fail this way.
    fake = tmp_path / "fake"
    (fake / "infrastructure").mkdir(parents=True)
    (fake / "infrastructure" / "__init__.py").write_text(f"raise ImportError({message!r})\n")
    (fake / "orchestrator").mkdir()
    for name in ("__init__.py", "role_tools_server.py"):
        shutil.copy(ROOT / "orchestrator" / name, fake / "orchestrator" / name)
    environ = env.environ("reviewer", "review", PYTHONPATH=str(fake))
    proc = run_once(env.project, environ)  # no container-fake sitecustomize on the path
    clean_failure(proc)
    assert proc.stderr.strip() == "role tools: cannot start"
    assert "bob" not in proc.stderr


# --- M4: journal path masking -------------------------------------------------------------------

HOSTILE = ["C:\\Users\\bob\\secret.txt", "app\\..\\..\\x", "~/.ssh/id_rsa", "file:///etc/passwd",
           "app/a.py /Users/bob/x", "app/../../etc/passwd", "app/a.py\n/Users/bob/x",
           "/Users/bob/x", "app//a.py", "app/ünï.py", "app/a.py;rm -rf", "$HOME/x", "a b/c"]


@pytest.mark.parametrize("path", HOSTILE)
def test_hostile_paths_are_masked_in_every_path_field(env, path):
    server = env.start("developer", "code")
    server.call("read_project_file", {"path": path, "offset": 0, "length": 100})
    server.call("list_project_files", {"prefix": path, "offset": 0, "limit": 5})
    server.call("search_project_files", {"query": "x", "prefix": path, "offset": 0, "limit": 5})
    server.call("write_project_file", {"path": path, "content": "x"})
    server.call("edit_project_file", {"path": path, "old_text": "a", "new_text": "b"})
    server.call("deprecate_project_file", {"path": path, "reason": "r"})
    records = env.records()
    assert len(records) == 6
    text = env.journal.read_text()
    for fragment in ("bob", ".ssh", "passwd", "Users", "id_rsa", "secret.txt", "..", "rm -rf",
                     "HOME"):
        assert fragment not in text, fragment
    for record in records:
        field = "prefix" if record["tool"] in ("list_project_files",
                                               "search_project_files") else "path"
        assert record["arguments"][field] == MASKED


@pytest.mark.parametrize("path", ["app/login.py", "tests/test_login.py", "a-b/c_d.e+f@g"])
def test_safe_relative_paths_are_logged_verbatim(env, path):
    server = env.start("reviewer", "review")
    server.call("read_project_file", {"path": path, "offset": 0, "length": 100})
    server.call("list_project_files", {"prefix": path, "offset": 0, "limit": 5})
    read, listing = env.records()
    assert read["arguments"]["path"] == path and listing["arguments"]["prefix"] == path
    assert SAFE.fullmatch(path)


# --- M6: the runs folder ------------------------------------------------------------------------

@pytest.mark.parametrize("runs", ["", "relative/runs", "./runs", "runs"])
def test_an_empty_or_relative_runs_dir_never_means_the_working_folder(env, runs):
    env.run_id = "ut9-m6-run"
    default = ROOT / ".runs" / env.run_id
    assert not default.exists()
    before = snapshot(env.project)
    proc = run_once(env.project, env.environ("reviewer", "review", FACTORY_RUNS_DIR=runs),
                    {"jsonrpc": "2.0", "id": 1, "method": "ping"})
    try:
        if proc.returncode != 0:
            clean_failure(proc)
    finally:
        if default.exists():
            for item in default.iterdir():
                item.unlink()
            default.rmdir()
    assert snapshot(env.project) == before
    assert not list(env.project.rglob("*journal*"))


# --- L1: modes and links ------------------------------------------------------------------------

def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_journal_folder_and_file_are_private_even_when_they_pre_exist_wider(env):
    run = env.runs / env.run_id
    run.mkdir(parents=True)
    env.runs.chmod(0o777)
    run.chmod(0o777)
    env.journal.write_text("")
    env.journal.chmod(0o666)
    env.start("reviewer", "review").call("read_project_file", READ)
    assert mode(run) == 0o700 and mode(env.journal) == 0o600


def test_a_fresh_journal_is_private(env):
    env.start("reviewer", "review").call("read_project_file", READ)
    assert mode(env.runs / env.run_id) == 0o700 and mode(env.journal) == 0o600


def test_a_symlinked_run_folder_is_refused(env, tmp_path):
    target = tmp_path / "elsewhere"
    target.mkdir()
    env.runs.mkdir()
    (env.runs / env.run_id).symlink_to(target)
    proc = run_once(env.project, env.environ("reviewer", "review"))
    assert proc.returncode != 0 and proc.stdout == ""
    assert list(target.iterdir()) == []


def test_a_symlinked_journal_file_is_not_written_through(env, tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep\n")
    (env.runs / env.run_id).mkdir(parents=True)
    env.journal.symlink_to(victim)
    proc = run_once(env.project, env.environ("reviewer", "review"), {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "read_project_file", "arguments": READ}})
    assert victim.read_text() == "keep\n"
    assert proc.returncode != 0 or "result" in json.loads(proc.stdout.splitlines()[0])


# --- L2: huge integers --------------------------------------------------------------------------

def test_huge_integers_are_not_logged_verbatim(env):
    server = env.start("reviewer", "review")
    huge = int("7" * 4000)
    server.call("read_project_file", {"path": "app/login.py", "offset": huge, "length": huge})
    server.call("list_project_files", {"prefix": "", "offset": huge, "limit": huge})
    server.call("search_project_files", {"query": "x", "prefix": "", "offset": huge,
                                         "limit": huge})
    text = env.journal.read_text()
    assert "7" * 50 not in text
    assert all(len(line) < 2000 for line in text.splitlines())
    assert len(env.records()) == 3


# --- L3: refused before dispatch ----------------------------------------------------------------

@pytest.mark.parametrize("params", [None, [], "x", 5, {}, {"name": None}, {"name": 7},
                                    {"name": ["a"]}, {"name": {"a": 1}},
                                    {"name": "read_project_file", "arguments": [1]}])
def test_a_call_refused_before_dispatch_still_writes_one_record(env, params):
    server = env.start("reviewer", "review")
    reply = server.rpc("tools/call", params)
    assert "error" in reply or reply["result"]["isError"] is True
    [record] = env.records()
    assert record["ok"] is None  # write-ahead: no outcome in the record
    if not (isinstance(params, dict) and isinstance(params.get("name"), str)):
        assert record["tool"] == "<invalid>"
    assert set(record) >= {"ts", "run_id", "role", "stage", "tool", "arguments", "ok"}


# --- M3: write-ahead journal --------------------------------------------------------------------
# Decisions: the one record per call is written before dispatch; its keys stay the full set and the
# five outcome keys (ok, code, truncated, result_bytes, duration_ms) are null. If the write fails
# the call is refused with internal_error and nothing runs.

REFUSED = {"ok": False, "data": None, "error": {"code": "internal_error"}, "truncated": False}
LIMITED = ("import resource, runpy; resource.setrlimit(resource.RLIMIT_FSIZE, ({0}, {0})); "
           "runpy.run_module('orchestrator.role_tools_server', run_name='__main__')")


def limited(env, role, stage, size, **extra):
    """A server whose files cannot grow past `size` bytes: the journal write fails or is short."""
    server = Server(env.environ(role, stage, **extra), env.project, ("-c", LIMITED.format(size)))
    env.servers.append(server)
    server.initialize()
    return server


def test_the_record_is_written_before_dispatch_with_null_outcome(env):
    server = env.start("developer", "code")
    server.call("write_project_file", {"path": "app/new.py", "content": "n = 1\n"})
    [record] = env.records()
    assert set(record) == KEYS and all(record[key] is None for key in OUTCOME)
    assert record["tool"] == "write_project_file" and record["arguments"]["path"] == "app/new.py"


@pytest.mark.parametrize("size", [1, 50, 120])
def test_a_failing_journal_write_refuses_the_call_and_changes_nothing(env, size):
    server = limited(env, "developer", "code", size)
    before = snapshot(env.project)
    for name, args in (("write_project_file", {"path": "app/new.py", "content": "n = 1\n"}),
                       ("edit_project_file", {"path": "app/old.py", "old_text": "old",
                                              "new_text": "new"}),
                       ("deprecate_project_file", {"path": "app/old.py", "reason": "r"}),
                       ("make_tests", {})):
        assert server.call(name, args) == REFUSED
    assert snapshot(env.project) == before
    assert server.rpc("ping")["result"] == {}  # still running, still answering
    assert server.proc.poll() is None
    assert server.call("read_project_file", READ) == REFUSED
    stderr = server.stop()
    assert "Traceback" not in stderr and str(env.runs) not in stderr
    assert str(env.project) not in "".join(server.lines.queue)


def test_make_tests_does_not_run_when_the_journal_cannot_be_written(env, tmp_path):
    project, workspace = make_dirs(tmp_path / "real")
    runs_file = tmp_path / "runs.json"
    server = limited(env, "developer", "code", 1, FACTORY_TOOLS_ROOT=str(workspace),
                     FACTORY_WORKSPACE=str(workspace), FACTORY_PROJECT=str(project),
                     FACTORY_RUNS_FILE=str(runs_file))
    assert server.call("make_tests", {}) == REFUSED
    assert not runs_file.exists()


def test_every_call_after_the_journal_fills_up_is_refused(env):
    server = limited(env, "developer", "code", 2500)
    outcomes = []
    for index in range(30):
        envelope = server.call("write_project_file",
                               {"path": f"app/n{index}.py", "content": "n = 1\n"})
        outcomes.append(envelope["ok"])
        assert envelope["ok"] is True or envelope == REFUSED
        assert (env.project / f"app/n{index}.py").exists() is envelope["ok"]
    assert outcomes[0] is True and outcomes[-1] is False
    assert outcomes == sorted(outcomes, reverse=True)  # once full, every later call is refused
    assert server.proc.poll() is None
    assert "Traceback" not in server.stop()


# --- M5: search text is never logged ------------------------------------------------------------

@pytest.mark.parametrize("query", ["def login", "/Users/bob/x", "TOKEN=abc", "q" * 200, "é"])
def test_the_search_text_is_logged_only_as_its_length(env, query):
    server = env.start("reviewer", "review")
    server.call("search_project_files", {"query": query, "prefix": "app", "offset": 0, "limit": 5})
    [record] = env.records()
    assert record["arguments"] == {"prefix": "app", "offset": 0, "limit": 5,
                                   "query_chars": len(query)}
    for fragment in (query, "bob", "TOKEN"):
        assert fragment not in env.journal.read_text()


def test_a_non_string_query_logs_a_null_length(env):
    server = env.start("reviewer", "review")
    server.call("search_project_files", {"query": 5, "prefix": "", "offset": 0, "limit": 5})
    [record] = env.records()
    assert record["arguments"]["query_chars"] is None and "query" not in record["arguments"]


# --- L5: deprecations persist -------------------------------------------------------------------
# Decision: at most MAX_DEPRECATIONS = 1000 entries per run; role_tools has no such limit, so this
# one is new. The 1001st successful deprecation is refused with tool_limit and not stored.

MAX_DEPRECATIONS = 1000
REASON = "CANARY_REASON_UT9_aa77e1"


def deprecations(env):
    path = env.runs / env.run_id / "deprecations.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_a_deprecation_is_stored_for_the_factory_after_the_server_exits(env):
    server = env.start("developer", "code")
    arguments = {"path": "app/old.py", "reason": REASON}
    direct = dispatch("developer", "code", ToolContext(env.twin, deprecations=[]),
                      "deprecate_project_file", arguments)
    assert server.call("deprecate_project_file", arguments) == direct
    server.stop()
    [entry] = deprecations(env)
    assert entry["path"] == "app/old.py" and entry["reason"] == REASON
    path = env.runs / env.run_id / "deprecations.jsonl"
    assert mode(path) == 0o600 and mode(path.parent) == 0o700
    assert (env.project / "app/old.py").read_text() == "old = 1\n"  # only marked, not deleted


def test_the_reason_goes_only_to_the_deprecations_file(env, logs_dir):
    server = env.start("developer", "code")
    server.call("deprecate_project_file", {"path": "app/old.py", "reason": REASON})
    stderr = server.stop()
    stdout = "".join(server.lines.queue)
    assert REASON not in env.journal.read_text() and REASON not in stderr + stdout
    [record] = env.records()
    assert record["arguments"] == {"path": "app/old.py", "reason_chars": len(REASON)}
    for path in logs_dir.rglob("*"):
        assert not path.is_file() or REASON not in path.read_text()
    assert REASON in (env.runs / env.run_id / "deprecations.jsonl").read_text()


def test_a_refused_deprecation_stores_nothing(env):
    server = env.start("developer", "code")
    for arguments in ({"path": "app/none.py", "reason": "r"},
                      {"path": "tests/test_login.py", "reason": "r"},
                      {"path": "app/old.py"}, {"path": ".env", "reason": REASON}):
        assert server.call("deprecate_project_file", arguments)["ok"] is False
    server.stop()
    path = env.runs / env.run_id / "deprecations.jsonl"
    assert not path.exists() or path.read_text() == ""
    assert len(env.records()) == 4


def test_a_stage_without_the_deprecate_tool_stores_nothing(env):
    server = env.start("reviewer", "review")
    assert server.call("deprecate_project_file", {"path": "app/old.py", "reason": "r"})[
        "error"] == {"code": "unknown_tool"}
    assert not (env.runs / env.run_id / "deprecations.jsonl").exists()


def test_deprecations_append_across_restarts_in_order(env):
    for index in range(2):
        server = env.start("developer", "code")
        server.call("deprecate_project_file", {"path": "app/old.py", "reason": f"r{index}"})
        server.stop()
    assert [entry["reason"] for entry in deprecations(env)] == ["r0", "r1"]


def test_the_deprecations_file_is_private_even_when_it_pre_exists_wider(env):
    (env.runs / env.run_id).mkdir(parents=True)
    path = env.runs / env.run_id / "deprecations.jsonl"
    path.write_text("")
    path.chmod(0o666)
    env.start("developer", "code").call("deprecate_project_file",
                                        {"path": "app/old.py", "reason": "r"})
    assert mode(path) == 0o600


def test_a_symlinked_deprecations_file_is_not_written_through(env, tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep\n")
    (env.runs / env.run_id).mkdir(parents=True)
    (env.runs / env.run_id / "deprecations.jsonl").symlink_to(victim)
    proc = subprocess.run(
        [sys.executable, "-m", "orchestrator.role_tools_server"], capture_output=True, text=True,
        env=env.environ("developer", "code"), cwd=env.project, timeout=60,
        input=json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
            "name": "deprecate_project_file",
            "arguments": {"path": "app/old.py", "reason": "r"}}}) + "\n")
    assert victim.read_text() == "keep\n"
    assert "Traceback" not in proc.stderr


def test_the_number_of_stored_deprecations_is_bounded(env):
    server = env.start("developer", "code")
    arguments = {"path": "app/old.py", "reason": "r"}
    for _ in range(MAX_DEPRECATIONS):
        assert server.call("deprecate_project_file", arguments)["ok"] is True
    assert server.call("deprecate_project_file", arguments)["error"] == {"code": "tool_limit"}
    server.stop()
    assert len(deprecations(env)) == MAX_DEPRECATIONS


# --- M-A: a torn line does not spoil the next record --------------------------------------------
# Unit level, in process: `Journal(dir_fd, run_id, role, stage).before(name, arguments)` -> bool and
# `DeprecationStore` with `.dir_fd` and `.append(entry)`. Decision: after a failed write the writer
# marks itself dirty and starts the next record with "\n"; nothing is truncated.

def torn_once(monkeypatch, target_fd, kept=5):
    """The next os.write to `target_fd` writes `kept` bytes, then fails like a full disk."""
    real, state = os.write, {"armed": True}

    def flaky(fd, data):
        if fd == target_fd and state["armed"]:
            state["armed"] = False
            real(fd, bytes(data[:kept]))
            raise OSError(errno.ENOSPC, "no space")
        return real(fd, data)

    monkeypatch.setattr(os, "write", flaky)


def run_dir(tmp_path):
    folder = tmp_path / "rundir"
    folder.mkdir()
    return folder, os.open(folder, os.O_RDONLY | os.O_DIRECTORY)


def parsed_lines(path):
    """(records, number of lines that do not parse) of a JSON-lines file; it ends with a newline."""
    raw = path.read_text()
    assert raw.endswith("\n")
    records, bad = [], 0
    for line in raw.split("\n")[:-1]:
        try:
            records.append(json.loads(line))
        except ValueError:
            bad += 1
    return records, bad


def test_the_journal_recovers_after_a_torn_write(tmp_path, monkeypatch):
    from infrastructure.llm.role_tools_mcp import Journal
    folder, dir_fd = run_dir(tmp_path)
    journal = Journal(dir_fd, "run", "reviewer", "review")
    assert journal.before("read_project_file", {"path": "app/a.py"}) is True
    torn_once(monkeypatch, journal.fd)
    assert journal.before("read_project_file", {"path": "app/b.py"}) is False
    assert journal.before("read_project_file", {"path": "app/c.py"}) is True
    assert journal.before("read_project_file", {"path": "app/d.py"}) is True
    records, bad = parsed_lines(folder / "tool-journal.jsonl")
    assert bad == 1
    assert [record["arguments"]["path"] for record in records] == ["app/a.py", "app/c.py",
                                                                    "app/d.py"]
    assert '{"ts"' in (folder / "tool-journal.jsonl").read_text()  # the torn bytes stay


def test_the_deprecations_file_recovers_after_a_torn_write(tmp_path, monkeypatch):
    from infrastructure.llm.role_tools_mcp import DeprecationStore
    folder, dir_fd = run_dir(tmp_path)
    store = DeprecationStore()
    store.dir_fd = dir_fd
    entry = {"path": "app/a.py", "role": "developer", "stage": "code", "reason": "r"}
    store.append({**entry, "path": "app/a.py"})
    torn_once(monkeypatch, store.fd)
    with pytest.raises(Exception):  # noqa: B017, PT011  (any failure is a refusal upstream)
        store.append({**entry, "path": "app/b.py"})
    store.append({**entry, "path": "app/c.py"})
    store.append({**entry, "path": "app/d.py"})
    records, bad = parsed_lines(folder / "deprecations.jsonl")
    assert bad == 1
    assert [record["path"] for record in records] == ["app/a.py", "app/c.py", "app/d.py"]
    assert [item["path"] for item in store] == ["app/a.py", "app/c.py", "app/d.py"]


# --- M-B: the bound is per run, not per process -------------------------------------------------

def seed_deprecations(env, count):
    (env.runs / env.run_id).mkdir(parents=True)
    path = env.runs / env.run_id / "deprecations.jsonl"
    path.write_text("".join(json.dumps({"path": "app/old.py", "reason": "r"}) + "\n"
                            for _ in range(count)))
    path.chmod(0o600)
    return path


def test_a_seeded_full_deprecations_file_is_already_at_the_bound(env):
    path = seed_deprecations(env, MAX_DEPRECATIONS)
    server = env.start("developer", "code")
    assert server.call("deprecate_project_file", {"path": "app/old.py", "reason": "r"})[
        "error"] == {"code": "tool_limit"}
    server.stop()
    assert len(path.read_text().splitlines()) == MAX_DEPRECATIONS


def test_a_restarted_server_only_allows_what_is_left_of_the_run_bound(env):
    arguments = {"path": "app/old.py", "reason": "r"}
    server = env.start("developer", "code")
    for _ in range(600):
        assert server.call("deprecate_project_file", arguments)["ok"] is True
    server.stop()
    server = env.start("developer", "code")
    for _ in range(400):
        assert server.call("deprecate_project_file", arguments)["ok"] is True
    assert server.call("deprecate_project_file", arguments)["error"] == {"code": "tool_limit"}
    server.stop()
    assert len(deprecations(env)) == MAX_DEPRECATIONS


# --- M-C: the deprecations file cannot be written while the journal can -------------------------

def test_an_unwritable_deprecations_file_refuses_only_the_deprecation(env):
    (env.runs / env.run_id / "deprecations.jsonl").mkdir(parents=True)  # a folder in its place
    server = env.start("developer", "code")
    assert server.call("deprecate_project_file", {"path": "app/old.py", "reason": "r"}) == REFUSED
    assert (env.runs / env.run_id / "deprecations.jsonl").is_dir()
    assert server.call("read_project_file", READ)["ok"] is True  # the server and journal live on
    assert server.proc.poll() is None
    stderr = server.stop()
    assert "Traceback" not in stderr and str(env.runs) not in stderr
    assert len(env.records()) == 2


# --- L-1: the store cannot be changed except by append ------------------------------------------

def test_the_deprecation_store_allows_no_mutation_except_append(tmp_path):
    from infrastructure.llm.role_tools_mcp import DeprecationStore
    _, dir_fd = run_dir(tmp_path)
    store = DeprecationStore()
    store.dir_fd = dir_fd
    store.append({"path": "app/a.py", "reason": "r"})
    mutations = {
        "extend": lambda: store.extend([{"x": 1}]), "insert": lambda: store.insert(0, {"x": 1}),
        "remove": lambda: store.remove(store[0]), "pop": store.pop, "clear": store.clear,
        "sort": store.sort, "reverse": store.reverse,
        "setitem": lambda: store.__setitem__(0, {"x": 1}),
        "setslice": lambda: store.__setitem__(slice(0, 0), [{"x": 1}]),
        "delitem": lambda: store.__delitem__(0), "iadd": lambda: store.__iadd__([{"x": 1}]),
        "imul": lambda: store.__imul__(2)}
    for name, mutate in mutations.items():
        with pytest.raises(Exception):  # noqa: B017, PT011
            mutate()
        assert len(store) == 1, name
    assert store[0] == {"path": "app/a.py", "reason": "r"}


@pytest.mark.parametrize(("role", "stage"), [("developer", "code"), ("qa", "tests")])
def test_a_server_built_without_launch_creates_no_files(tmp_path, monkeypatch, role, stage):
    from infrastructure.llm.role_tools_mcp import RoleToolsServer
    cwd, root = tmp_path / "cwd", tmp_path / "root"
    cwd.mkdir()
    root.mkdir()
    (root / "app").mkdir()
    (root / "app/old.py").write_text("old = 1\n")
    monkeypatch.chdir(cwd)
    server = RoleToolsServer(role, stage, root)
    assert list(cwd.iterdir()) == []
    envelope = dispatch(role, stage, server.context, "deprecate_project_file",
                        {"path": "app/old.py", "reason": "r"})
    assert envelope["ok"] is False
    assert list(cwd.iterdir()) == [] and list(root.iterdir()) == [root / "app"]


# --- L-2: planted FIFOs and hard links ----------------------------------------------------------

def plant(kind, path, tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep\n")
    victim.chmod(0o644)
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "fifo":
        os.mkfifo(path)
    else:
        os.link(victim, path)
    return victim


@pytest.mark.parametrize("kind", ["fifo", "hardlink"])
def test_a_planted_journal_fails_the_launch_fast(env, tmp_path, kind):
    victim = plant(kind, env.journal, tmp_path)
    proc = subprocess.run([sys.executable, "-m", "orchestrator.role_tools_server"], input="",
                          capture_output=True, text=True, env=env.environ("reviewer", "review"),
                          cwd=env.project, timeout=20)
    assert proc.returncode != 0 and proc.stdout == ""
    assert victim.read_text() == "keep\n" and mode(victim) == 0o644
    assert "Traceback" not in proc.stderr


@pytest.mark.parametrize("kind", ["fifo", "hardlink"])
def test_a_planted_deprecations_file_refuses_the_deprecation_fast(env, tmp_path, kind):
    victim = plant(kind, env.runs / env.run_id / "deprecations.jsonl", tmp_path)
    proc = subprocess.run(
        [sys.executable, "-m", "orchestrator.role_tools_server"], capture_output=True, text=True,
        env=env.environ("developer", "code"), cwd=env.project, timeout=20,
        input=json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
            "name": "deprecate_project_file",
            "arguments": {"path": "app/old.py", "reason": "r"}}}) + "\n")
    assert victim.read_text() == "keep\n" and mode(victim) == 0o644
    assert "Traceback" not in proc.stderr
    answers = [json.loads(line) for line in proc.stdout.splitlines()]
    assert all(json.loads(a["result"]["content"][0]["text"])["ok"] is False for a in answers)


# --- L-3: our layers win over earlier path entries ----------------------------------------------

def test_a_layer_package_earlier_on_pythonpath_does_not_shadow_ours(env, tmp_path):
    shadow = tmp_path / "shadow"
    for name in ("domain", "application", "infrastructure"):
        (shadow / name).mkdir(parents=True)
        (shadow / name / "__init__.py").write_text("raise SystemExit(99)\n")
    server = launch(env, argv=("-P", "-m", "orchestrator.role_tools_server"),
                    PYTHONPATH=os.pathsep.join([str(shadow), str(ROOT)]))
    server.initialize()
    assert server.call("read_project_file", READ)["ok"] is True


# --- L-4: an unexpected internal failure ends the server cleanly --------------------------------

INJECTED = ("import runpy\n"
            "from infrastructure.llm import role_tools_mcp as m\n"
            "real = m.RoleToolsServer.handle\n"
            "def boom(self, message):\n"
            "    if isinstance(message, dict) and message.get('method') == 'tools/call':\n"
            "        raise {0}('secret /Users/bob/x')\n"
            "    return real(self, message)\n"
            "m.RoleToolsServer.handle = boom\n"
            "runpy.run_module('orchestrator.role_tools_server', run_name='__main__')\n")


@pytest.mark.parametrize("error", ["RuntimeError", "ValueError", "KeyError", "RecursionError",
                                   "MemoryError"])
def test_an_internal_failure_gives_one_fixed_line_and_exit_one(env, error):
    environ = env.environ("reviewer", "review", PYTHONPATH=str(ROOT))
    lines = [INIT, {"jsonrpc": "2.0", "method": "notifications/initialized"},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
              "params": {"name": "read_project_file", "arguments": READ}}]
    proc = subprocess.run([sys.executable, "-c", INJECTED.format(error)],
                          input="".join(json.dumps(line) + "\n" for line in lines),
                          capture_output=True, text=True, env=environ, cwd=env.project,
                          timeout=60)
    assert proc.returncode == 1
    assert len(proc.stderr.strip().splitlines()) == 1 and len(proc.stderr) < 100
    for leaked in ("Traceback", "bob", "secret", "/"):
        assert leaked not in proc.stderr
    answers = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [answer["id"] for answer in answers] == [1]  # no parse error or other answer
