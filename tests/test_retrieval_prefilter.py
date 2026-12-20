"""Document type and component filter both search branches inside SQL."""

import sqlite3
from contextlib import closing

import pytest
from fake_embedding import FakeEmbedder

from domain.retrieval import Chunk, SearchQuery
from infrastructure.retrieval.sqlite_index import SqliteIndex


def make_chunk(path, content, kind="function"):
    return Chunk(path, 1, 1, "", kind, content, "s")


def make_index(db_path, rows, project="project"):
    """An index over (path, content, vector) rows with explicit vectors."""
    embedder = FakeEmbedder({"alpha": (1, 0, 0)})
    index = SqliteIndex(db_path, project, embedder)
    chunks = [make_chunk(path, content) for path, content, _ in rows]
    index.replace(chunks, [vector for _, _, vector in rows], embedder.profile)
    return index


@pytest.fixture
def docs_corpus(tmp_path):
    rows = [(f"code/{i}.py", "alpha code", (1, 0, 0)) for i in range(51)]
    rows.append(("docs/guide.md", "zeta guide", (0.5, 0.5, 0)))
    return make_index(tmp_path / "i.sqlite", rows)


def doc_ids(index, **filters):
    return [result.doc_id for result in index.search(SearchQuery("alpha", **filters))]


def test_filter_values_are_validated():
    with pytest.raises(ValueError, match="unknown doc type"):
        SearchQuery("x", doc_types=frozenset({"pdf"}))
    for value in ("a/b", 5):
        with pytest.raises(ValueError, match="component must be one folder name"):
            SearchQuery("x", component=value)
    SearchQuery("x", doc_types=frozenset({"code", "doc", "adr"}), component="core")


def test_doc_type_filters_before_the_branch_limit(docs_corpus):
    unfiltered = doc_ids(docs_corpus, top_k=50)
    assert len(unfiltered) == 50
    assert "docs/guide.md" not in unfiltered
    result, = docs_corpus.search(
        SearchQuery("alpha", top_k=1, doc_types=frozenset({"doc"})))
    assert result.doc_id == "docs/guide.md"
    assert result.score == pytest.approx(1 / 61)
    assert docs_corpus.nearest(SearchQuery("alpha", doc_types=frozenset({"doc"}))) == [
        result.chunk_id]
    code, = doc_ids(docs_corpus, top_k=1, doc_types=frozenset({"code"}))
    assert code.startswith("code/")
    assert doc_ids(docs_corpus, doc_types=frozenset({"adr"})) == []


def test_component_filters_before_the_branch_limit(tmp_path):
    rows = [(f"core/x{i}.py", "alpha core", (1, 0, 0)) for i in range(51)]
    rows.append(("ui/w.py", "zeta ui", (0.5, 0.5, 0)))
    index = make_index(tmp_path / "i.sqlite", rows)
    assert doc_ids(index, top_k=1, component="ui") == ["ui/w.py"]
    core = doc_ids(index, top_k=50, component="core")
    assert core
    assert all(path.startswith("core/") for path in core)
    assert doc_ids(index, component="none") == []
    assert "ui/w.py" not in doc_ids(index, top_k=50)


def test_doc_type_and_component_are_combined_with_and(tmp_path):
    rows = [(path, "alpha", (1, 0, 0))
            for path in ("docs/a.md", "docs/adr/b.md", "api/c.md")]
    index = make_index(tmp_path / "i.sqlite", rows)
    assert doc_ids(index, doc_types=frozenset({"doc"}), component="docs") == ["docs/a.md"]
    assert sorted(doc_ids(index, doc_types=frozenset({"doc", "adr"}), component="docs")) == [
        "docs/a.md", "docs/adr/b.md"]


def test_projects_are_isolated_by_their_index(tmp_path):
    first = make_index(tmp_path / "a.sqlite", [("a.py", "gamma", (0.5, 0.5, 0)),
                                               ("a2.py", "delta", (0, 1, 0))], "A")
    second = make_index(tmp_path / "b.sqlite", [("b_only.py", "alpha secret", (1, 0, 0))], "B")
    results = first.search(SearchQuery("alpha"))
    assert [result.doc_id for result in results] == ["a.py", "a2.py"]
    assert [result.score for result in results] == pytest.approx([1 / 61, 1 / 62])
    assert all(result.metadata["project"] == "A" for result in results)
    other, = second.search(SearchQuery("alpha"))
    assert other.doc_id == "b_only.py"
    assert other.score == pytest.approx(1 / 61 + 1 / 61)
    shared = make_index(tmp_path / "c.sqlite", [("core/x.py", "alpha", (1, 0, 0)),
                                                ("ui/x.py", "alpha", (1, 0, 0))])
    assert doc_ids(shared, component="core") == ["core/x.py"]


def test_filters_are_part_of_both_sql_statements(docs_corpus, monkeypatch):
    real = sqlite3.connect
    statements = []

    def traced(*args, **kwargs):
        connection = real(*args, **kwargs)
        connection.set_trace_callback(statements.append)
        return connection

    monkeypatch.setattr(sqlite3, "connect", traced)
    docs_corpus.search(SearchQuery("alpha", doc_types=frozenset({"doc"}), component="docs"))
    lexical, = [sql for sql in statements if "MATCH" in sql]
    vector, = [sql for sql in statements if "FROM meta AS m" in sql]
    for sql in (lexical, vector):
        assert "c.doc_type IN ('doc'" in sql
        assert "c.component = 'docs'" in sql
    assert lexical.index("c.doc_type IN") < lexical.index("LIMIT 50")


def test_filtered_rows_are_not_scored(docs_corpus, monkeypatch):
    original = SqliteIndex._decode
    decoded = []

    def counting(blob, dimension):
        decoded.append(blob)
        return original(blob, dimension)

    monkeypatch.setattr(SqliteIndex, "_decode", staticmethod(counting))
    docs_corpus.search(SearchQuery("alpha", doc_types=frozenset({"doc"})))
    assert len(decoded) == 1
    decoded.clear()
    docs_corpus.search(SearchQuery("alpha"))
    assert len(decoded) == 52


def test_version_two_index_is_recreated_with_filter_columns(tmp_path):
    path = tmp_path / "index.sqlite"
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript("""
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE chunks (
                chunk_id TEXT PRIMARY KEY, path TEXT NOT NULL, start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL, part INTEGER NOT NULL, symbol TEXT NOT NULL,
                kind TEXT NOT NULL, content TEXT NOT NULL, content_sha TEXT NOT NULL,
                file_sha TEXT NOT NULL, header TEXT NOT NULL, embed_sha TEXT NOT NULL,
                vector BLOB);
            CREATE VIRTUAL TABLE chunks_fts USING fts5(
                chunk_id UNINDEXED, content, symbol, path,
                tokenize="unicode61 tokenchars '_'");
            INSERT INTO meta (key, value) VALUES ('schema', '2'), ('snapshot_id', 'old');
        """)
    index = SqliteIndex(path, "project")
    assert index.snapshot_id() is None
    index.replace([make_chunk("docs/adr/1.md", "x", "section")])
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute(
            "SELECT doc_type, component FROM chunks").fetchall() == [("adr", "docs")]
        assert connection.execute(
            "SELECT value FROM meta WHERE key = 'schema'").fetchone() == ("3",)
