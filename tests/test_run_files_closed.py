"""Run-file descriptors are released: `_Appender.close`, `RoleToolsServer.close`, `main`/`serve`.

Rules: close() closes `fd` once and sets it to None, a second call is a no-op. A closed Journal
refuses (before -> False, the call does not run); a closed DeprecationStore does not reopen
silently: append raises the way a failed write does (OSError).
"""
import errno
import io
import json
import os
import sys
from pathlib import Path

import pytest

from infrastructure.llm import role_tools_mcp as mcp


def assert_closed(fd):
    with pytest.raises(OSError) as info:
        os.fstat(fd)
    assert info.value.errno == errno.EBADF


@pytest.fixture
def dir_fd(tmp_path):
    (tmp_path / "run").mkdir()
    fd = os.open(tmp_path / "run", os.O_RDONLY | os.O_DIRECTORY)
    yield fd
    try:
        os.close(fd)
    except OSError:
        pass


def test_appender_close_closes_fd_and_clears_it(dir_fd):
    journal = mcp.Journal(dir_fd, "r1", "reviewer", "review")
    saved = journal.fd
    os.fstat(saved)
    journal.close()
    assert journal.fd is None
    assert_closed(saved)


def test_appender_close_twice_does_not_close_a_reused_descriptor(dir_fd, tmp_path):
    journal = mcp.Journal(dir_fd, "r1", "reviewer", "review")
    saved = journal.fd
    journal.close()
    other = os.open(tmp_path / "other", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        assert other == saved  # the lowest free number is reused
        journal.close()
        os.fstat(other)
    finally:
        os.close(other)


def test_close_without_an_open_file_is_safe():
    store = mcp.DeprecationStore()
    store.close()
    store.close()
    assert store.fd is None


def test_journal_before_after_close_is_false_and_writes_nothing(dir_fd, tmp_path):
    journal = mcp.Journal(dir_fd, "r1", "reviewer", "review")
    assert journal.before("read_file", {}) is True
    journal.close()
    assert journal.before("read_file", {}) is False
    assert len((tmp_path / "run" / "tool-journal.jsonl").read_text().splitlines()) == 1


def test_deprecation_append_after_close_raises_and_does_not_reopen(dir_fd, tmp_path):
    store = mcp.DeprecationStore()
    store.dir_fd = dir_fd
    store.append({"path": "a.py", "reason": "x"})
    store.close()
    with pytest.raises(OSError):
        store.append({"path": "b.py", "reason": "y"})
    assert store.fd is None
    assert list(store) == [{"path": "a.py", "reason": "x"}]
    assert len((tmp_path / "run" / "deprecations.jsonl").read_text().splitlines()) == 1


def make_server(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    env = {"FACTORY_TOOLS_ROLE": "reviewer", "FACTORY_TOOLS_STAGE": "review",
           "FACTORY_TOOLS_ROOT": str(root), "FACTORY_RUN_ID": "run-close",
           "FACTORY_RUNS_DIR": str(tmp_path / "runs")}
    return mcp.launch(env, lambda role, stage: None)


def test_server_close_closes_both_files(tmp_path):
    server = make_server(tmp_path)
    server.deprecations.append({"path": "a.py", "reason": "x"})
    journal_fd, dep_fd = server.journal.fd, server.deprecations.fd
    server.close()
    assert_closed(journal_fd)
    assert_closed(dep_fd)
    assert server.journal.fd is None and server.deprecations.fd is None
    server.close()


def test_server_close_before_the_run_folder_is_open():
    server = mcp.RoleToolsServer("reviewer", "review", Path("."))
    assert server.journal is None
    server.close()
    server.close()


def test_server_close_with_the_deprecations_file_never_opened(tmp_path):
    server = make_server(tmp_path)
    journal_fd = server.journal.fd
    assert server.deprecations.fd is None
    server.close()
    assert_closed(journal_fd)


def run_main(monkeypatch, tmp_path, stdin):
    """Run `main` with the real launch; return the saved descriptors and main's result."""
    saved = {}
    real = mcp.launch

    def spy(env, make_tests_for):
        server = real(env, make_tests_for)
        server.deprecations.append({"path": "a.py", "reason": "x"})
        saved["journal"], saved["deprecations"] = server.journal.fd, server.deprecations.fd
        return server

    root = tmp_path / "project"
    root.mkdir()
    for key, value in {"FACTORY_TOOLS_ROLE": "reviewer", "FACTORY_TOOLS_STAGE": "review",
                       "FACTORY_TOOLS_ROOT": str(root), "FACTORY_RUN_ID": "run-main",
                       "FACTORY_RUNS_DIR": str(tmp_path / "runs")}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(mcp, "launch", spy)
    monkeypatch.setattr(sys, "stdin", type("S", (), {"buffer": stdin})())
    monkeypatch.setattr(sys, "stdout", type("S", (), {"buffer": io.BytesIO()})())
    return saved, mcp.main(lambda role, stage: None)


def test_main_releases_both_descriptors_when_the_loop_ends_normally(monkeypatch, tmp_path):
    ping = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode() + b"\n"
    saved, code = run_main(monkeypatch, tmp_path, io.BytesIO(ping))
    assert code == 0
    assert_closed(saved["journal"])
    assert_closed(saved["deprecations"])


def test_main_releases_both_descriptors_when_the_loop_fails(monkeypatch, tmp_path):
    class Broken:
        def readline(self, *_):
            raise RuntimeError("boom")

    saved, code = run_main(monkeypatch, tmp_path, Broken())
    assert code == 1
    assert_closed(saved["journal"])
    assert_closed(saved["deprecations"])


def _force_close(*fds):
    for fd in fds:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass


def test_server_close_survives_a_failing_journal_close(tmp_path, monkeypatch):
    server = make_server(tmp_path)
    server.deprecations.append({"path": "a.py", "reason": "x"})
    journal_fd = server.journal.fd
    dep_fd, run_fd = server.deprecations.fd, server.dir_fd

    def failing_close():
        raise OSError(errno.EIO, "disk")

    monkeypatch.setattr(server.journal, "close", failing_close)
    try:
        server.close()
        assert_closed(dep_fd)
        assert_closed(run_fd)
        assert server.dir_fd is None
    finally:
        _force_close(journal_fd, dep_fd, run_fd)


def test_server_close_survives_a_failing_dir_fd_close(tmp_path, monkeypatch):
    server = make_server(tmp_path)
    journal_fd, run_fd = server.journal.fd, server.dir_fd
    real_close = os.close

    def failing_close(fd):
        real_close(fd)
        if fd == run_fd:
            raise OSError(errno.EIO, "disk")

    monkeypatch.setattr(os, "close", failing_close)
    server.close()
    assert_closed(journal_fd)
    assert server.dir_fd is None


def test_server_close_clears_and_closes_the_run_folder(tmp_path):
    server = make_server(tmp_path)
    saved = server.dir_fd
    os.fstat(saved)
    server.close()
    assert server.dir_fd is None
    assert_closed(saved)


def test_deprecation_close_clears_the_run_folder(dir_fd):
    store = mcp.DeprecationStore()
    store.dir_fd = dir_fd
    store.close()
    assert store.dir_fd is None


def test_deprecation_append_after_close_never_writes_into_a_reused_descriptor(dir_fd, tmp_path):
    store = mcp.DeprecationStore()
    store.dir_fd = dir_fd
    store.append({"path": "a.py", "reason": "x"})
    saved = store.fd
    store.close()
    other = os.open(tmp_path / "other", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        assert other == saved
        with pytest.raises(OSError):
            store.append({"path": "b.py", "reason": "y"})
        assert store.dir_fd is None
        assert (tmp_path / "other").read_bytes() == b""
    finally:
        os.close(other)


@pytest.mark.parametrize("serve_fails, expected", [(False, 0), (True, 1)])
def test_main_keeps_its_exit_code_when_close_raises(monkeypatch, tmp_path, capsys,
                                                    serve_fails, expected):
    def failing_close(self):
        raise RuntimeError("secret-close-text /private/path")

    monkeypatch.setattr(mcp.RoleToolsServer, "close", failing_close)

    class Broken:
        def readline(self, *_):
            raise RuntimeError("boom")

    stdin = Broken() if serve_fails else io.BytesIO(b"")
    saved, code = run_main(monkeypatch, tmp_path, stdin)
    _force_close(*saved.values())
    assert code == expected
    captured = capsys.readouterr()
    assert "secret-close-text" not in captured.out + captured.err
    assert "/private/path" not in captured.out + captured.err


def test_launch_closes_the_run_folder_when_the_journal_cannot_be_built(tmp_path, monkeypatch):
    seen = []
    real = mcp.open_run_folder

    def spy(runs, run_id):
        fd = real(runs, run_id)
        seen.append(fd)
        return fd

    def broken(*_):
        raise OSError("no journal")

    monkeypatch.setattr(mcp, "open_run_folder", spy)
    monkeypatch.setattr(mcp, "Journal", broken)
    try:
        with pytest.raises(mcp.LaunchError):
            make_server(tmp_path)
        assert len(seen) == 1
        assert_closed(seen[0])
    finally:
        _force_close(*seen)
