"""The chunk header is embedded, stored and returned as metadata."""

import sqlite3
from contextlib import closing

import pytest
from fake_embedding import FakeEmbedder
from test_retrieval_vectors import TABLE, chunk

from application.retrieval import index_project
from domain.retrieval import Chunk, SearchQuery, SourceFile
from infrastructure.retrieval.sqlite_index import SqliteIndex


@pytest.fixture
def corpus(tmp_path):
    files = [SourceFile("docs/adr.md", "We store runs in SQLite", "s"),
             SourceFile("b.py", "def send_email(): pass", "s"),
             SourceFile("a.py", "def parse_config(path): pass", "s")]
    embedder = FakeEmbedder(TABLE)
    index = SqliteIndex(tmp_path / "index.sqlite", "project", embedder)
    return files, embedder, index


def test_documents_are_embedded_with_their_header(corpus):
    files, embedder, index = corpus
    report = index_project(files, chunk, index, embedder)
    assert embedder.calls == [[
        "[Doc: docs/adr.md | Component: docs]\nWe store runs in SQLite",
        "[Doc: b.py | Section: send_email]\ndef send_email(): pass",
        "[Doc: a.py | Section: parse_config]\ndef parse_config(path): pass",
    ]]
    assert report.embedded == 3
    assert index.nearest(SearchQuery("persist state")) == [
        chunk(source)[0].chunk_id for source in (files[0], files[2], files[1])]


def test_unchanged_files_are_not_embedded_again(corpus):
    files, embedder, index = corpus
    index_project(files, chunk, index, embedder)
    assert index_project(files, chunk, index, embedder).embedded == 0


def test_renamed_file_is_embedded_again(corpus):
    files, embedder, index = corpus
    index_project(files, chunk, index, embedder)
    renamed = [*files[:2], SourceFile("a2.py", files[2].text, "s")]
    assert index_project(renamed, chunk, index, embedder).embedded == 1
    assert embedder.calls[-1] == ["[Doc: a2.py]\ndef parse_config(path): pass"]


def test_search_returns_header_as_metadata_only(corpus):
    files, embedder, index = corpus
    index_project(files, chunk, index, embedder)
    result = index.search(SearchQuery("parse_config"))[0]
    assert result.metadata["header"] == "[Doc: a.py | Section: parse_config]"
    assert result.content == "def parse_config(path): pass"


def test_vectors_are_cached_by_embedded_text(corpus):
    files, embedder, index = corpus
    index_project(files, chunk, index, embedder)
    assert set(index.vectors_by_content(embedder.profile)) == {
        chunk(source)[0].embed_sha for source in files}


def test_old_schema_is_recreated(tmp_path):
    path = tmp_path / "index.sqlite"
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript("""
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE chunks (
                chunk_id TEXT PRIMARY KEY, path TEXT NOT NULL, start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL, part INTEGER NOT NULL, symbol TEXT NOT NULL,
                kind TEXT NOT NULL, content TEXT NOT NULL, content_sha TEXT NOT NULL,
                file_sha TEXT NOT NULL, vector BLOB);
            CREATE VIRTUAL TABLE chunks_fts USING fts5(
                chunk_id UNINDEXED, content, symbol, path,
                tokenize="unicode61 tokenchars '_'");
            INSERT INTO meta (key, value) VALUES ('snapshot_id', 'old');
        """)
    index = SqliteIndex(path, "project")
    assert index.snapshot_id() is None
    assert index.search(SearchQuery("x")) == []
    item = Chunk("a.py", 1, 1, "", "function", "x", "s")
    index.replace([item])
    assert [result.chunk_id for result in index.search(SearchQuery("x"))] == [item.chunk_id]
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute(
            "SELECT value FROM meta WHERE key = 'schema'").fetchone() == ("2",)


def test_current_schema_is_kept_on_reopen(tmp_path):
    index = SqliteIndex(tmp_path / "index.sqlite", "project")
    snapshot = index.replace([Chunk("a.py", 1, 1, "", "function", "x", "s")])
    assert SqliteIndex(index.db_path, "project").snapshot_id() == snapshot
