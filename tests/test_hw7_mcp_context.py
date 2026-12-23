"""read_symbol_context re-reads a chunk of the latest search, safely and only inside the project."""

import hashlib
import os
import threading
from dataclasses import replace

import anyio
import pytest
import test_hw7_mcp_server as base
import test_review_tools_race as race
from fake_embedding import FakeEmbedder
from mcp import Client
from test_retrieval_vectors import TABLE

from infrastructure.mcp.server import create_server
from infrastructure.mcp.workflows import WorkflowContext, read_symbol_context

runs, swap = base.runs, race.swap  # fixtures

SEARCH, READ = "search_code_and_adr", "read_symbol_context"
READ_KEYS = {"chunk_id", "path", "symbol", "start_line", "end_line", "file_sha", "snapshot_id",
             "content"}
SECRET = "sk-fake-value"
MARK = "[truncated]"
QUERY = {"query": "parse_config persist"}


def calls(server, *requests):
    """The envelopes of (tool, arguments) requests made in order in one SDK client session."""
    async def run():
        with anyio.fail_after(30):
            async with Client(server) as client:
                return [await client.call_tool(name, arguments) for name, arguments in requests]
    results = anyio.run(run)
    for result in results:
        assert SECRET not in result.content[0].text
    return [base.envelope(result) for result in results]


def search(server, **arguments):
    [body] = calls(server, (SEARCH, {**QUERY, **arguments}))
    assert body["ok"] is True
    return body["data"]["chunks"]


def read(server, chunk_id, **arguments):
    return calls(server, (READ, {"chunk_id": chunk_id, **arguments}))[0]


def refused(body, code):
    assert (body["ok"], body["error_code"], body["retryable"]) == (False, code, False)
    assert set(body["data"]) == {"message"} and body["data"]["message"]
    return body["data"]["message"]


def started(tmp_path, files=base.CORPUS):
    """A project, a server over it, its context and the chunk of each path after one search."""
    project, embedder = base.indexed(tmp_path, files)
    context = WorkflowContext()
    server = create_server(project, embedder, context=context)
    found = {chunk["path"]: chunk for chunk in search(server, limit=10)}
    return project, server, context, found


def test_sdk_lists_read_schema_and_annotations(tmp_path):
    server = create_server(base.make_project(tmp_path, {}), FakeEmbedder(TABLE))

    async def run():
        async with Client(server) as client:
            return (await client.list_tools()).tools

    tools = {tool.name: tool for tool in anyio.run(run)}
    assert set(tools) == {SEARCH, READ}
    tool = tools[READ]
    assert tool.description
    schema = tool.input_schema
    assert set(schema["properties"]) == {"chunk_id", "max_chars"}
    assert schema["required"] == ["chunk_id"] and schema["additionalProperties"] is False
    limit = schema["properties"]["max_chars"]
    assert (limit["type"], limit["default"], limit["minimum"], limit["maximum"]) == (
        "integer", 4000, 1, 8192)
    notes = tool.annotations
    assert (notes.read_only_hint, notes.destructive_hint, notes.idempotent_hint) == (
        True, False, True)


def test_read_context_uses_latest_search_chunk(tmp_path):
    project, server, _, found = started(tmp_path)
    hit = found["a.py"]
    body = read(server, hit["chunk_id"])
    assert (body["ok"], body["error_code"], body["truncated"]) == (True, None, False)
    data = body["data"]
    assert set(data) == READ_KEYS
    assert all(data[key] == hit[key] for key in READ_KEYS - {"content"})
    assert data["content"] == "def parse_config(path):\n    pass"
    assert data["file_sha"] == hashlib.sha256((project / "a.py").read_bytes()).hexdigest()


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_search_then_read_returns_exact_lines_and_truncation(tmp_path, newline):
    lines = ["# odd \u2028 separator", "", "def parse_config(path):",
             '    name = "данные"', "    return name", "", "OTHER = 1", ""]
    project, embedder = base.make_project(tmp_path, {}), FakeEmbedder(TABLE)
    (project / "a.py").write_bytes(newline.join(lines).encode("utf-8"))
    base.reindex(project, embedder)
    server = create_server(project, embedder)
    [hit] = [c for c in search(server, limit=10) if c["symbol"] == "parse_config"]
    expected = "\n".join(lines[2:5])

    whole = read(server, hit["chunk_id"], max_chars=len(expected))
    assert (whole["ok"], whole["truncated"]) == (True, False)
    data = whole["data"]
    assert (data["path"], data["symbol"], data["start_line"], data["end_line"]) == (
        "a.py", "parse_config", 3, 5)
    assert data["content"] == expected

    cut = read(server, hit["chunk_id"], max_chars=30)
    assert (cut["ok"], cut["truncated"]) == (True, True)
    content = cut["data"]["content"]
    assert content.endswith(MARK) and len(content) <= 30 + len(MARK)
    kept = content.removesuffix(MARK)
    assert kept and expected.startswith(kept)


@pytest.mark.parametrize("arguments", [{}, {"max_chars": 8192}], ids=["default", "maximum"])
def test_long_multibyte_context_is_bounded_whole_utf8(tmp_path, arguments):
    line = "persist " + "€" * 10_000
    _, server, _, found = started(tmp_path, {"big.md": line + "\n"})
    body = read(server, found["big.md"]["chunk_id"], **arguments)  # envelope checks 16 KiB
    assert (body["ok"], body["truncated"]) == (True, True)
    content = body["data"]["content"]
    assert content.endswith(MARK)
    kept = content.removesuffix(MARK)
    assert line.startswith(kept)
    assert 3000 < len(kept) <= arguments.get("max_chars", 4000)


def test_huge_symbol_keeps_the_read_bounded(tmp_path):
    _, server, context, _ = started(tmp_path, {"huge.md": "# " + "h" * 24_000 + "\n\npersist\n"})
    body = read(server, next(iter(context.catalog)))
    assert (body["ok"], body["truncated"]) == (True, True)


def test_metadata_that_cannot_fit_is_an_internal_error(tmp_path):
    project, _, context, found = started(tmp_path)
    chunk_id = found["a.py"]["chunk_id"]
    hit = context.catalog[chunk_id]
    context.catalog[chunk_id] = replace(hit, metadata={**hit.metadata, "snapshot_id": "0" * 20_000})
    results = []
    # The handler is called on a daemon thread: an endless loop fails the test, not hangs the run.
    worker = threading.Thread(daemon=True, target=lambda: results.append(
        read_symbol_context(context, project, chunk_id, 4000)))
    worker.start()
    worker.join(timeout=10)
    assert not worker.is_alive(), "read_symbol_context did not return"
    assert (results[0].ok, results[0].error_code) == (False, "internal_error")


@pytest.mark.parametrize("arguments", [
    {}, {"chunk_id": 7}, {"chunk_id": ""}, {"chunk_id": "0" * 31}, {"chunk_id": "0" * 33},
    {"chunk_id": "A" * 32}, {"chunk_id": "g" * 32}, {"chunk_id": "0" * 32 + "\n"},
    {"chunk_id": "0" * 32, "max_chars": 0}, {"chunk_id": "0" * 32, "max_chars": 8193},
    {"chunk_id": "0" * 32, "max_chars": True}, {"chunk_id": "0" * 32, "max_chars": 1.5},
    {"chunk_id": "0" * 32, "max_chars": "10"}, {"chunk_id": "0" * 32, "path": SECRET},
    {"chunk_id": "0" * 32, "root": "/etc"}, {"chunk_id": SECRET},
])
def test_read_rejects_invalid_input(tmp_path, arguments):
    server = create_server(base.make_project(tmp_path, {}), FakeEmbedder(TABLE))
    [body] = calls(server, (READ, arguments))
    refused(body, "invalid_input")


def test_unknown_chunk_suggests_search(tmp_path):
    server = create_server(base.make_project(tmp_path, {}), FakeEmbedder(TABLE))
    assert SEARCH in refused(read(server, "0" * 32), "unknown_chunk")


@pytest.mark.parametrize("component", ["pkg", "nothing"], ids=["replaced", "emptied"])
def test_evicted_chunk_id_is_unknown(tmp_path, component):
    _, server, _, found = started(tmp_path)
    old = found["a.py"]["chunk_id"]
    assert read(server, old)["ok"] is True
    search(server, component=component)
    refused(read(server, old), "unknown_chunk")


def test_catalog_is_session_local(tmp_path):
    project, embedder = base.indexed(tmp_path)
    first, second = create_server(project, embedder), create_server(project, embedder)
    chunk_id = search(first)[0]["chunk_id"]
    refused(read(second, chunk_id), "unknown_chunk")
    assert read(first, chunk_id)["ok"] is True


@pytest.mark.parametrize("text", [
    "def parse_config(path):\n    return 'changed'\n",
    "def parse_config(path):\n    pass\n\n# appended below the chunk\n",
    "",
], ids=["rewritten", "appended", "emptied"])
def test_changed_source_is_stale(tmp_path, text):
    project, server, _, found = started(tmp_path)
    (project / "a.py").write_text(text, encoding="utf-8")
    body = read(server, found["a.py"]["chunk_id"])
    assert "search" in refused(body, "stale_chunk").lower()


@pytest.mark.parametrize("change", [
    lambda path: path.unlink(),
    lambda path: path.rename(path.with_name("moved.py")),  # the same symbol elsewhere
    lambda path: (path.unlink(), path.mkdir()),
    lambda path: (path.unlink(), os.mkfifo(path)),
    lambda path: path.write_bytes(b"#" * (256 * 1024 + 1)),
], ids=["removed", "moved", "directory", "fifo", "oversize"])
def test_vanished_or_unreadable_source_is_unavailable(tmp_path, change):
    project, server, _, found = started(tmp_path)
    change(project / "a.py")
    body = read(server, found["a.py"]["chunk_id"])
    assert "search" in refused(body, "source_unavailable").lower()


@pytest.mark.parametrize("path", [
    "../outside.py", "pkg/../a.py", "ABSOLUTE", ".env.local.py", "id_rsa.py",
    "tests/test_hidden.py", "pkg/helper_test.py", "conftest.py", ".github/notes.md",
    "tasks/notes.md", "notes.txt", "logs/run.py", ".runs/notes.md", "Logs/run.py",
])
def test_context_rejects_traversal_secret_hidden_test_symlink_hardlink(tmp_path, path):
    project, server, context, found = started(tmp_path)
    if path == "ABSOLUTE":
        path = str(tmp_path / "outside.py")
    target = project / path
    target.parent.mkdir(parents=True, exist_ok=True)
    text = f"KEY = '{SECRET}'\n"
    target.write_text(text, encoding="utf-8")
    # A forged catalogue entry whose SHA is right, so only the source rules can refuse it.
    chunk_id = found["a.py"]["chunk_id"]
    hit = context.catalog[chunk_id]
    context.catalog[chunk_id] = replace(hit, metadata={
        **hit.metadata, "path": path, "start_line": 1, "end_line": 1,
        "file_sha": hashlib.sha256(text.encode("utf-8")).hexdigest()})
    refused(read(server, chunk_id), "source_unavailable")


@pytest.mark.parametrize("link", [os.symlink, os.link], ids=["symlink", "hardlink"])
def test_context_rejects_linked_file_with_the_same_content(tmp_path, link):
    project, server, _, found = started(tmp_path)
    source, outside = project / "a.py", tmp_path / "outside.py"
    outside.write_bytes(source.read_bytes())
    source.unlink()
    link(outside, source)
    refused(read(server, found["a.py"]["chunk_id"]), "source_unavailable")


def test_context_rejects_symlinked_directory(tmp_path):
    project, server, _, found = started(tmp_path)
    (project / "pkg").rename(tmp_path / "moved")
    (project / "pkg").symlink_to(tmp_path / "moved")
    refused(read(server, found["pkg/b.py"]["chunk_id"]), "source_unavailable")


@pytest.mark.parametrize("kind, code", [
    ("symlink", "source_unavailable"), ("hardlink", "source_unavailable"),
    ("changed", "stale_chunk"),
])
def test_file_replacement_between_search_and_read_is_safe(tmp_path, swap, kind, code):
    project, server, _, found = started(tmp_path)
    source, outside = project / "a.py", tmp_path / "outside.py"
    outside.write_text(f"KEY = '{SECRET}'\n", encoding="utf-8")

    def action():  # runs right before the server opens the final path component
        source.unlink()
        if kind == "changed":
            source.write_bytes(outside.read_bytes())
        else:
            (os.symlink if kind == "symlink" else os.link)(outside, source)

    arm, fired = swap
    arm("a.py", False, action)
    refused(read(server, found["a.py"]["chunk_id"]), code)  # calls() rejects a leaked secret
    assert fired == ["a.py"]
