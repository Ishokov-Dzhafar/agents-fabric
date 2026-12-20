"""Characterization: reindexing a project is idempotent, follows edits and deletions."""

import sqlite3
from contextlib import closing

import pytest
from fake_embedding import FakeEmbedder

from domain.retrieval import SearchQuery
from infrastructure.retrieval import project as retrieval

TABLE = {"alpha": (1, 0, 0), "beta": (0, 1, 0)}


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    (root / "a.py").write_text("def alpha_fn():\n    return 1\n")
    (root / "docs").mkdir()
    (root / "docs" / "adr.md").write_text("# Storage\nUse durableledger.\n")
    return root


def counts(root):
    with closing(sqlite3.connect(retrieval.index_path(root))) as connection:
        return tuple(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                     for table in ("chunks", "chunks_fts"))


def rows_with(root, text):
    like = (f"%{text}%",)
    with closing(sqlite3.connect(retrieval.index_path(root))) as connection:
        return tuple(connection.execute(sql, like).fetchone()[0] for sql in (
            "SELECT COUNT(*) FROM chunks WHERE content LIKE ?",
            "SELECT COUNT(*) FROM chunks_fts WHERE content LIKE ?"))


def test_reindex_twice_is_a_noop(project):
    first = retrieval.reindex(project)
    rows = counts(project)
    second = retrieval.reindex(project)
    assert (first.files, first.chunks) == (2, 2)
    assert second.snapshot_id == first.snapshot_id
    assert rows == counts(project) == (2, 2)


def test_reindex_twice_with_embedder_embeds_nothing_the_second_time(project):
    embedder = FakeEmbedder(TABLE)
    first = retrieval.reindex(project, embedder)
    second = retrieval.reindex(project, embedder)
    assert (first.embedded, second.embedded) == (2, 0)
    assert second.snapshot_id == first.snapshot_id
    assert counts(project) == (2, 2)


def test_edited_file_replaces_old_content(project):
    first = retrieval.reindex(project)
    (project / "a.py").write_text("def omega_fn():\n    return 2\n")
    second = retrieval.reindex(project)
    index = retrieval.open_index(project)
    assert second.snapshot_id != first.snapshot_id
    assert counts(project) == (2, 2)
    assert rows_with(project, "alpha_fn") == (0, 0)
    assert rows_with(project, "omega_fn") == (1, 1)
    assert index.search(SearchQuery("alpha_fn")) == []
    assert [r.doc_id for r in index.search(SearchQuery("omega_fn"))] == ["a.py"]


def test_deleted_file_leaves_no_rows(project):
    retrieval.reindex(project)
    (project / "docs" / "adr.md").unlink()
    second = retrieval.reindex(project)
    index = retrieval.open_index(project)
    assert second.files == 1
    assert counts(project) == (1, 1)
    assert rows_with(project, "durableledger") == (0, 0)
    assert index.search(SearchQuery("durableledger")) == []
    assert index.snapshot_id() == second.snapshot_id
