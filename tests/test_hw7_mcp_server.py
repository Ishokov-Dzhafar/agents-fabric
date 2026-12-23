"""The SDK server exposes bounded, closed-code search_code_and_adr over the hybrid index."""

import json
import sqlite3
from contextlib import closing

import anyio
import pytest
from fake_embedding import FakeEmbedder
from mcp import Client
from test_retrieval_vectors import TABLE

from domain.retrieval import RetrievalError, SearchQuery
from infrastructure.mcp.server import create_server
from infrastructure.mcp.workflows import WorkflowContext
from infrastructure.retrieval.project import index_path, open_index, reindex

TOOL = "search_code_and_adr"
LIMIT_BYTES = 16 * 1024
CHUNK_KEYS = {"chunk_id", "path", "start_line", "end_line", "symbol", "score", "file_sha",
              "snapshot_id", "content"}
CORPUS = {"docs/adr/0001.md": "We store runs in SQLite\n",
          "pkg/b.py": "def send_email():\n    pass\n",
          "a.py": "def parse_config(path):\n    pass\n"}


class BreakableEmbedder(FakeEmbedder):
    """Indexes normally; raises `failure` on queries once it is set."""

    failure: Exception | None = None

    def embed_query(self, text):
        if self.failure:
            raise self.failure
        return super().embed_query(text)


@pytest.fixture(autouse=True)
def runs(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))


def make_project(tmp_path, files):
    root = tmp_path / "project"
    root.mkdir()
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root


def indexed(tmp_path, files=CORPUS):
    project, embedder = make_project(tmp_path, files), BreakableEmbedder(TABLE)
    reindex(project, embedder)
    return project, embedder


def session(server, *calls):
    """The results of the argument dicts, called in order in one SDK client session."""
    async def run():
        with anyio.fail_after(30):
            async with Client(server) as client:
                return [await client.call_tool(TOOL, arguments) for arguments in calls]
    return anyio.run(run)


def envelope(result):
    """The ToolResult envelope, checked to be bounded and equal in both result channels."""
    body = result.structured_content
    assert set(body) == {"ok", "data", "error_code", "retryable", "truncated"}
    assert json.loads(result.content[0].text) == body
    assert len(result.content[0].text.encode("utf-8")) <= LIMIT_BYTES
    assert result.is_error is (not body["ok"])
    return body


def ids(body):
    return [chunk["chunk_id"] for chunk in body["data"]["chunks"]]


def test_sdk_lists_search_schema_and_annotations(tmp_path):
    server = create_server(make_project(tmp_path, {}), FakeEmbedder(TABLE))

    async def run():
        async with Client(server) as client:
            return (await client.list_tools()).tools

    [tool] = [tool for tool in anyio.run(run) if tool.name == TOOL]
    assert tool.name == TOOL and tool.description
    schema = tool.input_schema
    assert set(schema["properties"]) == {"query", "limit", "doc_type", "component"}
    assert schema["required"] == ["query"]
    assert schema["additionalProperties"] is False
    limit = schema["properties"]["limit"]
    assert (limit["type"], limit["default"], limit["minimum"], limit["maximum"]) == (
        "integer", 5, 1, 10)
    doc_types = json.dumps(schema["properties"]["doc_type"])
    assert all(f'"{name}"' in doc_types for name in ("code", "doc", "adr"))
    notes = tool.annotations
    assert (notes.read_only_hint, notes.destructive_hint, notes.idempotent_hint) == (
        True, False, True)


def test_sdk_search_uses_hybrid_index_with_fake_embedding(tmp_path):
    project, embedder = indexed(tmp_path)
    expected = open_index(project, embedder).search(SearchQuery("parse_config persist"))
    everything, adr, package = map(envelope, session(
        create_server(project, embedder),
        {"query": "parse_config persist"},
        {"query": "parse_config persist", "doc_type": "adr"},
        {"query": "parse_config persist", "component": "pkg", "limit": 1},
    ))
    assert (everything["ok"], everything["error_code"], everything["truncated"]) == (
        True, None, False)
    chunks = everything["data"]["chunks"]
    assert [c["path"] for c in chunks] == [r.doc_id for r in expected]
    assert ids(everything) == [r.chunk_id for r in expected]
    assert [c["score"] for c in chunks] == pytest.approx([r.score for r in expected])
    for chunk, hit in zip(chunks, expected, strict=True):
        assert set(chunk) == CHUNK_KEYS
        assert chunk["content"] == hit.content
        assert all(chunk[key] == hit.metadata[key] for key in (
            "path", "start_line", "end_line", "symbol", "file_sha", "snapshot_id"))
    assert [c["path"] for c in adr["data"]["chunks"]] == ["docs/adr/0001.md"]
    assert [c["path"] for c in package["data"]["chunks"]] == ["pkg/b.py"]


@pytest.mark.parametrize("arguments", [
    {}, {"query": ""}, {"query": "  "}, {"query": "é" * 1501}, {"query": 7},
    {"query": "q", "limit": 0}, {"query": "q", "limit": 11}, {"query": "q", "limit": True},
    {"query": "q", "limit": 1.5}, {"query": "q", "limit": "5"},
    {"query": "q", "doc_type": "notes"}, {"query": "q", "component": "a/b"},
    {"query": "q", "root": "/etc"},
])
def test_search_rejects_invalid_limit_and_filters(tmp_path, arguments):
    project, embedder = indexed(tmp_path)
    [result] = session(create_server(project, embedder), arguments)
    body = envelope(result)
    assert (body["ok"], body["error_code"]) == (False, "invalid_input")


def test_invalid_input_is_not_retryable(tmp_path):
    project, embedder = indexed(tmp_path)
    [result] = session(create_server(project, embedder),
                       {"query": "q", "limit": 99, "secret": "sk-fake-value"})
    body = envelope(result)
    assert (body["error_code"], body["retryable"]) == ("invalid_input", False)
    assert body["data"]["message"]
    text = result.content[0].text
    assert "sk-fake-value" not in text and "pydantic" not in text and "Traceback" not in text


@pytest.mark.parametrize("failure, code", [
    (None, "index_missing"),
    (RetrievalError("embedding_unavailable"), "internal_error"),
    (RetrievalError("embedding_invalid"), "internal_error"),
    (RuntimeError("sk-fake-value at /Users/somebody/private"), "internal_error"),
])
def test_search_errors_are_closed_codes_without_host_paths(tmp_path, failure, code):
    if failure:
        project, embedder = indexed(tmp_path)
        embedder.failure = failure
    else:
        project, embedder = make_project(tmp_path, CORPUS), FakeEmbedder(TABLE)
    [result] = session(create_server(project, embedder), {"query": "persist"})
    body = envelope(result)
    assert (body["ok"], body["error_code"], body["retryable"]) == (False, code, False)
    assert body["data"]["message"]
    text = result.content[0].text
    for secret in (str(tmp_path), "/Users/", "sk-fake-value", "Traceback", "Error("):
        assert secret not in text
    if not failure:
        assert embedder.calls == []  # a missing index is not rebuilt by a search


def test_search_response_marks_truncation(tmp_path):
    files = {f"doc{n}.md": f"# Title {n}\n\npersist " + "данные " * 300 + "\n" for n in range(10)}
    project, embedder = indexed(tmp_path, files)
    context = WorkflowContext()
    [result] = session(create_server(project, embedder, context=context),
                       {"query": "persist", "limit": 10})
    body = envelope(result)
    assert (body["ok"], body["truncated"]) == (True, True)
    chunks = body["data"]["chunks"]
    assert chunks and all(set(chunk) == CHUNK_KEYS for chunk in chunks)
    assert any(chunk["content"].endswith("[truncated]") for chunk in chunks)
    assert set(ids(body)) <= set(context.catalog) and len(context.catalog) <= 10


def test_empty_search_is_actionable(tmp_path):
    project, embedder = indexed(tmp_path)
    [result] = session(create_server(project, embedder),
                       {"query": "persist", "component": "nothing"})
    body = envelope(result)
    assert (body["ok"], body["error_code"], body["data"]["chunks"]) == (True, None, [])
    assert "query" in body["data"]["message"].lower()


def test_search_replaces_session_catalog(tmp_path):
    project, embedder = indexed(tmp_path)
    context, other = WorkflowContext(), WorkflowContext()
    server = create_server(project, embedder, context=context)
    create_server(project, embedder, context=other)

    def search(**arguments):
        return envelope(session(server, {"query": "persist", **arguments})[0])

    first = search()
    assert list(context.catalog) == ids(first) and len(ids(first)) == 3
    hit = context.catalog[ids(first)[0]]
    assert hit.chunk_id == ids(first)[0]
    assert hit.metadata["path"] == first["data"]["chunks"][0]["path"]
    second = search(component="pkg")
    assert list(context.catalog) == ids(second) and len(ids(second)) == 1
    assert search(limit=11)["ok"] is False  # a failed search keeps the last successful one
    assert list(context.catalog) == ids(second)
    search(component="nothing")
    assert list(context.catalog) == [] and list(other.catalog) == []


def other_schema_version(path):
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("UPDATE meta SET value = '2' WHERE key = 'schema'")


@pytest.mark.parametrize("damage", [
    other_schema_version,
    lambda path: path.write_bytes(b""),
    lambda path: path.write_bytes(b"this is not a SQLite database\n" * 200),
], ids=["other_schema_version", "empty_file", "garbage_file"])
def test_search_never_modifies_an_unusable_index(tmp_path, damage):
    project, embedder = indexed(tmp_path)
    damage(index_path(project))
    before = index_path(project).read_bytes()
    embedder.failure = RuntimeError("the embedder was called")  # would give internal_error
    [result] = session(create_server(project, embedder), {"query": "persist"})
    body = envelope(result)
    assert (body["ok"], body["error_code"]) == (False, "index_missing")
    assert index_path(project).read_bytes() == before


@pytest.mark.parametrize("key, path, text", [
    ("symbol", "huge.md", "# " + "h" * 24_000 + "\n\npersist\n"),
    ("path", f"{'d' * 200}/{'e' * 200}/deep.md", "persist deep\n"),
], ids=["huge_heading", "huge_path"])
def test_huge_metadata_is_bounded_and_keeps_every_hit(tmp_path, key, path, text):
    project, embedder = indexed(tmp_path, {path: text, "small.md": "persist\n"})
    expected = open_index(project, embedder).search(SearchQuery("persist", top_k=10))
    [result] = session(create_server(project, embedder), {"query": "persist", "limit": 10})
    body = envelope(result)
    assert (body["ok"], body["truncated"]) == (True, True)
    assert ids(body) == [hit.chunk_id for hit in expected]
    chunks = body["data"]["chunks"]
    assert "small.md" in [chunk["path"] for chunk in chunks]
    assert all(len(chunk[name]) <= 300 + len("[truncated]")
               for chunk in chunks for name in ("symbol", "path"))
    assert any(chunk[key].endswith("[truncated]") for chunk in chunks)
