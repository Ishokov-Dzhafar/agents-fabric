"""AM-11: save_patch_proposal writes one private Markdown artifact into the trusted run folder.

The factory passes `run_id` to create_server; the folder is `runs_dir()/<run_id>`, made by the
tool on the first save. Real SDK sessions on a temporary run.
"""
import errno
import os
import stat
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
from fake_embedding import FakeEmbedder
from mcp import Client
from test_hw7_mcp_check import assert_failure, listed, tree
from test_hw7_mcp_server import envelope
from test_retrieval_vectors import TABLE

from domain.agent import ToolResult
from infrastructure.mcp.server import create_server

TOOL = "save_patch_proposal"
LEAF = "patch-proposal.md"
RUN = "diag-20261224-1"
LIMIT = 64 * 1024
SECRET = "FIXTURE_SECRET_7f3a"
TEXT = f"# Fix\n\n```diff\n--- a/a.py\n+++ b/a.py\n-x = 1\n+x = 2\n```\n{SECRET}\n"


@pytest.fixture
def env(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    runs = tmp_path / "runs"
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(runs))
    return SimpleNamespace(project=project, runs=runs, run=runs / RUN,
                           leaf=runs / RUN / LEAF, tmp=tmp_path)


def serve(env, run_id=RUN, **kwargs):
    return create_server(env.project, FakeEmbedder(TABLE), run_id=run_id, **kwargs)


def session(server, *calls):
    """The results of save_patch_proposal for the argument dicts, in one SDK client session."""
    async def run():
        with anyio.fail_after(30):
            async with Client(server) as client:
                return [await client.call_tool(TOOL, arguments) for arguments in calls]
    return anyio.run(run)


def save(server, content=TEXT):
    [result] = session(server, {"content_markdown": content})
    body = envelope(result)
    return body, result.content[0].text


def saved(size):
    return {"ok": True, "error_code": None, "retryable": False, "truncated": False,
            "data": {"artifact_name": LEAF, "bytes": size, "saved": True}}


def assert_closed(env, body, text, code):
    """Not retryable, and neither host paths nor the proposal go out."""
    assert_failure(body, code, retryable=False)
    assert SECRET not in text and str(env.tmp) not in text


def mode(path):
    return stat.S_IMODE(os.lstat(path).st_mode)


def in_run(env, fd):
    """Whether `fd` is a regular file of the run folder, under whatever name it is written."""
    info = os.fstat(fd)
    return stat.S_ISREG(info.st_mode) and env.run.is_dir() and any(
        os.lstat(path).st_ino == info.st_ino for path in env.run.iterdir())


def test_sdk_saves_markdown_in_trusted_run_artifacts(env):
    before = tree(env.project)
    server = serve(env)
    assert [tool.name for tool in listed(server)][-1] == TOOL
    assert not env.leaf.exists()  # neither assembly nor listing writes: HITL stops before this
    body, text = save(server)
    assert body == saved(len(TEXT.encode()))
    assert str(env.tmp) not in text and SECRET not in text
    assert env.leaf.read_bytes() == TEXT.encode()
    assert [path.name for path in env.run.iterdir()] == [LEAF]
    assert tree(env.project) == before  # the patch in the text is not applied


def test_proposal_tool_is_destructive(env):
    tools = listed(serve(env, run_tests_result=lambda: ToolResult(True, {})))
    assert [tool.name for tool in tools] == [
        "search_code_and_adr", "read_symbol_context", "run_readonly_check", TOOL]
    tool = tools[-1]
    assert tool.description
    assert set(tool.input_schema["properties"]) == {"content_markdown"}
    assert tool.input_schema["properties"]["content_markdown"]["type"] == "string"
    assert tool.input_schema["required"] == ["content_markdown"]
    assert tool.input_schema["additionalProperties"] is False
    notes = tool.annotations
    assert (notes.read_only_hint, notes.destructive_hint, notes.idempotent_hint) == (
        False, True, False)


def test_without_a_run_id_the_tool_is_not_offered(env):
    server = create_server(env.project, FakeEmbedder(TABLE))
    assert TOOL not in [tool.name for tool in listed(server)]
    body, text = save(server)
    assert_closed(env, body, text, "invalid_input")
    assert not env.runs.exists()


@pytest.mark.parametrize("run_id", ["", ".", "..", "../x", "a/b", "/abs", "-x", "a\n", "a" * 129])
def test_invalid_run_id_is_rejected_at_assembly(env, run_id):
    with pytest.raises(ValueError):
        serve(env, run_id)
    assert not env.runs.exists()


def test_existing_proposal_is_conflict_without_overwrite(env):
    server = serve(env)
    first, second = session(server, {"content_markdown": "first"},
                            {"content_markdown": f"second {SECRET}"})
    assert envelope(first) == saved(5)
    assert_closed(env, envelope(second), second.content[0].text, "conflict")
    assert_closed(env, *save(serve(env)), "conflict")  # a new server over the same run
    assert env.leaf.read_bytes() == b"first"


@pytest.mark.parametrize("content", [
    "x", "a" * LIMIT, "д" * (LIMIT // 2), "# t\r\n\tend without newline", '{"a": 1}', "null"])
def test_proposal_bytes_exact_and_content_limits(env, content):
    body, _ = save(serve(env), content)
    assert body == saved(len(content.encode()))
    assert env.leaf.read_bytes() == content.encode()


@pytest.mark.parametrize("arguments", [
    {},
    {"content_markdown": ""},
    {"content_markdown": "a" * (LIMIT + 1)},
    {"content_markdown": "д" * (LIMIT // 2) + "a"},  # under the limit in characters, not bytes
    {"content_markdown": f"{SECRET}\0"},
    {"content_markdown": 1},
    {"content_markdown": None},
    {"content_markdown": [SECRET]},
    {"content_markdown": SECRET, "path": "/etc/x"},
    {"content_markdown": SECRET, "filename": "a.py"},
    {"content_markdown": SECRET, "run_id": "other"},
])
def test_invalid_arguments_write_nothing(env, arguments):
    [result] = session(serve(env), arguments)
    assert_closed(env, envelope(result), result.content[0].text, "invalid_input")
    assert not env.leaf.exists()


@pytest.mark.parametrize("umask", [0, 0o277])
def test_proposal_and_run_folder_are_private(env, umask):
    env.run.mkdir(parents=True)
    env.run.chmod(0o777)
    old = os.umask(umask)
    try:
        body, _ = save(serve(env))
    finally:
        os.umask(old)
    assert body["ok"] is True
    assert (mode(env.run), mode(env.leaf)) == (0o700, 0o600)
    assert stat.S_ISREG(os.lstat(env.leaf).st_mode) and os.lstat(env.leaf).st_nlink == 1


@pytest.mark.parametrize("layout", ["runs_in_target", "runs_is_target", "runs_links_into_target",
                                    "target_in_run"])
def test_root_inside_target_is_rejected(env, monkeypatch, layout):
    project, runs = env.project, env.project / ".runs"
    if layout == "runs_is_target":
        runs = project
    elif layout == "runs_links_into_target":
        runs = env.tmp / "link"
        runs.symlink_to(env.project, target_is_directory=True)
    elif layout == "target_in_run":
        runs, project = env.runs, env.run / "source"
        project.mkdir(parents=True)
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(runs))
    before = tree(env.tmp)
    with pytest.raises(ValueError):
        create_server(project, FakeEmbedder(TABLE), run_id=RUN)
    assert tree(env.tmp) == before


@pytest.mark.parametrize("kind", ["symlink", "dangling", "hardlink", "fifo", "directory"])
def test_proposal_rejects_symlink_hardlink_fifo_and_leaves_target_unchanged(env, kind):
    victim = env.project / "a.py"
    env.run.mkdir(parents=True)
    if kind == "symlink":
        env.leaf.symlink_to(victim)
    elif kind == "dangling":
        env.leaf.symlink_to(env.project / "new.py")
    elif kind == "hardlink":
        os.link(victim, env.leaf)
    elif kind == "fifo":
        os.mkfifo(env.leaf)
    else:
        env.leaf.mkdir()
    planted, before = os.lstat(env.leaf), tree(env.project)
    victim_mode = mode(victim)
    assert_closed(env, *save(serve(env)), "conflict")
    assert tree(env.project) == before and mode(victim) == victim_mode
    now = os.lstat(env.leaf)
    assert (now.st_ino, now.st_mode) == (planted.st_ino, planted.st_mode)


@pytest.mark.parametrize("kind", ["link_to_target", "link_outside", "file"])
def test_unusable_run_folder_is_a_closed_error(env, kind):
    server = serve(env)  # the folder is replaced after assembly
    outside = env.tmp / "outside"
    outside.mkdir()
    env.runs.mkdir()
    if kind == "file":
        env.run.write_text("keep")
    else:
        env.run.symlink_to(env.project if kind == "link_to_target" else outside,
                           target_is_directory=True)
    before = tree(env.project)
    assert_closed(env, *save(server), "internal_error")
    assert tree(env.project) == before and list(outside.iterdir()) == []
    if kind == "file":
        assert env.run.read_text() == "keep"


def test_short_writes_keep_every_byte(env, monkeypatch):
    real = os.write
    monkeypatch.setattr(os, "write", lambda fd, data: real(
        fd, data[:3] if in_run(env, fd) else data))
    body, _ = save(serve(env))
    assert body == saved(len(TEXT.encode()))
    assert env.leaf.read_bytes() == TEXT.encode()


def other_artifact(env):
    env.run.mkdir(parents=True)
    (env.run / "usage.jsonl").write_text("{}\n")


def test_write_failure_leaves_no_partial_proposal(env, monkeypatch):
    other_artifact(env)
    real, written = os.write, []

    def write(fd, data):
        if not in_run(env, fd):
            return real(fd, data)
        if written:
            raise OSError(errno.ENOSPC, f"{SECRET} {env.leaf}")
        written.append(real(fd, data[:3]))
        return written[0]

    server = serve(env)
    with monkeypatch.context() as patch:
        patch.setattr(os, "write", write)
        assert_closed(env, *save(server), "internal_error")
    assert written == [3]
    assert [path.name for path in env.run.iterdir()] == ["usage.jsonl"]
    assert (env.run / "usage.jsonl").read_text() == "{}\n"
    assert save(server)[0]["ok"] is True  # nothing was left that would make it a conflict


def test_unknown_write_completion_is_not_retried(env, monkeypatch):
    other_artifact(env)
    real, attempts = os.fsync, []

    def fsync(fd):
        if not in_run(env, fd):
            return real(fd)
        attempts.append(fd)
        raise OSError(errno.EIO, f"{SECRET} {env.leaf}")

    monkeypatch.setattr(os, "fsync", fsync)
    assert_closed(env, *save(serve(env)), "internal_error")
    assert len(attempts) == 1
    assert [path.name for path in env.run.iterdir()] == ["usage.jsonl"]


def test_default_runs_dir_is_not_allowed_to_hold_the_factory_as_target(monkeypatch):
    monkeypatch.delenv("FACTORY_RUNS_DIR", raising=False)
    with pytest.raises(ValueError):
        create_server(Path(__file__).resolve().parents[1], FakeEmbedder(TABLE), run_id=RUN)
