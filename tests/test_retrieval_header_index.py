"""The chunk header is embedded, stored and returned as metadata."""

import re
import sqlite3
import threading
from contextlib import closing, contextmanager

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


def make_old_database(path):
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


def test_old_schema_is_recreated(tmp_path):
    path = tmp_path / "index.sqlite"
    make_old_database(path)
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


class HookedConnection:
    """Delegates to a connection and calls `hook` around every statement."""

    def __init__(self, connection, hook):
        self._connection = connection
        self._hook = hook

    def __getattr__(self, name):
        return getattr(self._connection, name)

    def execute(self, sql, *args):
        statement = " ".join(sql.split())
        self._hook(statement, before=True)
        cursor = self._connection.execute(sql, *args)
        self._hook(statement, before=False)
        return cursor


def hook_statements(monkeypatch, hook):
    real_connection = SqliteIndex._connection

    @contextmanager
    def hooked(self):
        with real_connection(self) as connection:
            yield HookedConnection(connection, hook)

    monkeypatch.setattr(SqliteIndex, "_connection", hooked)


@pytest.mark.parametrize(("old", "drops"), [(False, 0), (True, 1)])
def test_second_opener_does_not_drop_tables_being_created(tmp_path, monkeypatch, old, drops):
    path = tmp_path / "index.sqlite"
    if old:
        make_old_database(path)
    statements, errors, threads = [], [], []

    def open_second():
        try:
            SqliteIndex(path, "project")
        except Exception as error:
            errors.append(error)

    def hook(statement, before):
        if before:
            statements.append(statement)
        elif not threads and re.match(r"CREATE TABLE (IF NOT EXISTS )?chunks \(", statement):
            threads.append(threading.Thread(target=open_second))
            threads[0].start()
            # A correct second opener waits for the first one, so do not join without a limit.
            threads[0].join(timeout=1)

    hook_statements(monkeypatch, hook)
    SqliteIndex(path, "project")
    threads[0].join(timeout=10)
    assert not threads[0].is_alive()
    assert errors == []
    assert sum(sql == "DROP TABLE IF EXISTS chunks" for sql in statements) == drops


def test_other_schema_version_is_recreated(tmp_path):
    index = SqliteIndex(tmp_path / "index.sqlite", "project")
    index.replace([Chunk("a.py", 1, 1, "", "function", "x", "s")])
    with closing(sqlite3.connect(index.db_path)) as connection:
        connection.execute("UPDATE meta SET value = '1' WHERE key = 'schema'")
        connection.commit()
    reopened = SqliteIndex(index.db_path, "project")
    assert reopened.snapshot_id() is None
    assert reopened.search(SearchQuery("x")) == []
    with closing(sqlite3.connect(index.db_path)) as connection:
        assert connection.execute(
            "SELECT value FROM meta WHERE key = 'schema'").fetchone() == ("2",)


def test_failed_recreation_keeps_the_old_index(tmp_path, monkeypatch):
    path = tmp_path / "index.sqlite"
    make_old_database(path)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("INSERT INTO chunks VALUES "
                           "('id', 'a.py', 1, 1, 0, '', 'function', 'x', 'c', 'f', NULL)")
        connection.commit()

    def hook(statement, before):
        if before and statement.startswith("CREATE VIRTUAL TABLE"):
            raise RuntimeError("recreation failed")

    hook_statements(monkeypatch, hook)
    with pytest.raises(RuntimeError, match="recreation failed"):
        SqliteIndex(path, "project")
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT chunk_id FROM chunks").fetchall() == [("id",)]
        assert connection.execute(
            "SELECT key, value FROM meta").fetchall() == [("snapshot_id", "old")]
