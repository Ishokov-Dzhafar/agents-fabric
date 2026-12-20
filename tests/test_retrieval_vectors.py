"""Vector indexing reuses texts and publishes only complete valid snapshots."""

import pytest
from fake_embedding import FakeEmbedder

from application.retrieval import index_project
from domain.retrieval import Chunk, RetrievalError, SearchQuery, SourceFile
from infrastructure.retrieval.project import open_index, reindex
from infrastructure.retrieval.sqlite_index import SqliteIndex

TABLE = {"persist": (1, 0, 0), "SQLite": (0.9, 0.1, 0),
         "email": (0, 1, 0), "parse_config": (0.5, 0.5, 0)}


def chunk(source):
    symbols = {"b.py": "send_email", "a.py": "parse_config"}
    symbol = symbols.get(source.path, "")
    kind = "function" if source.path.endswith(".py") else "section"
    return [Chunk(source.path, 1, 1, symbol, kind, source.text, source.file_sha)]


@pytest.fixture
def corpus(tmp_path):
    files = [SourceFile("docs/adr.md", "We store runs in SQLite", "s"),
             SourceFile("b.py", "def send_email(): pass", "s"),
             SourceFile("a.py", "def parse_config(path): pass", "s")]
    embedder = FakeEmbedder(TABLE)
    index = SqliteIndex(tmp_path / "index.sqlite", "project", embedder)
    return files, embedder, index


def test_semantic_search_persists_and_reuses_unchanged_vectors(corpus):
    files, embedder, index = corpus
    first = index_project(files, chunk, index, embedder)
    expected = [chunk(source)[0].chunk_id for source in (files[0], files[2], files[1])]
    assert first.embedded == 3
    assert index.nearest(SearchQuery("persist state")) == expected
    reopened = SqliteIndex(index.db_path, "project", embedder)
    assert reopened.nearest(SearchQuery("persist state")) == expected
    assert index_project(files, chunk, reopened, embedder).embedded == 0
    assert len(embedder.calls) == 1
    changed = [SourceFile(files[0].path, "Changed SQLite text", "new"), *files[1:]]
    assert index_project(changed, chunk, index, embedder).embedded == 1
    assert embedder.calls[-1] == ["[Doc: docs/adr.md | Component: docs]\nChanged SQLite text"]


def test_identical_embedded_text_is_embedded_once(corpus):
    files, embedder, index = corpus
    duplicate = SourceFile("copy.md", files[0].text, "copy")
    report = index_project([files[0], duplicate], chunk, index, embedder)
    assert report.chunks == 2
    assert report.embedded == 2
    assert embedder.calls == [[
        "[Doc: docs/adr.md | Component: docs]\nWe store runs in SQLite",
        "[Doc: copy.md]\nWe store runs in SQLite",
    ]]


def test_profile_change_reembeds_every_text(corpus):
    files, embedder, index = corpus
    index_project(files, chunk, index, embedder)
    replacement = FakeEmbedder(TABLE, digest="d2")
    reopened = SqliteIndex(index.db_path, "project", replacement)
    with pytest.raises(RetrievalError, match="profile_mismatch"):
        reopened.nearest(SearchQuery("persist state"))
    assert index_project(files, chunk, reopened, replacement).embedded == 3
    assert replacement.calls == [[chunk(source)[0].embed_text for source in files]]
    assert reopened.nearest(SearchQuery("persist state"))


@pytest.mark.parametrize("vectors", [
    [(0, 0, 0)], [(float("nan"), 1, 0)], [(float("inf"), 1, 0)], [(1, 0)], [],
    [(1e40, 0, 0)], [(1e-100, 0, 0)],
])
def test_invalid_embedding_preserves_snapshot(corpus, vectors):
    files, embedder, index = corpus
    before = index_project(files, chunk, index, embedder)
    expected = index.nearest(SearchQuery("persist state"))

    class InvalidEmbedder(FakeEmbedder):
        def embed_documents(self, texts):
            return vectors

    invalid = InvalidEmbedder(TABLE)
    with pytest.raises(RetrievalError, match="embedding_invalid"):
        index_project([SourceFile("new.md", "New text", "new")], chunk, index, invalid)
    assert index.snapshot_id() == before.snapshot_id
    assert index.nearest(SearchQuery("persist state")) == expected


def test_embedding_outage_preserves_snapshot(corpus):
    files, embedder, index = corpus
    before = index_project(files, chunk, index, embedder)

    class UnavailableEmbedder(FakeEmbedder):
        def embed_documents(self, texts):
            raise RetrievalError("embedding_unavailable")

    with pytest.raises(RetrievalError, match="embedding_unavailable"):
        index_project([SourceFile("new.md", "New text", "new")], chunk, index,
                      UnavailableEmbedder(TABLE))
    assert index.snapshot_id() == before.snapshot_id
    assert index.nearest(SearchQuery("persist state"))


def test_reindex_passes_embedder_and_plain_reindex_removes_vectors(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    (project / "README.md").write_text("# Storage\nSQLite\n")
    embedder = FakeEmbedder(TABLE)
    assert reindex(project, embedder).embedded == 1
    assert open_index(project, embedder).nearest(SearchQuery("persist state"))
    assert reindex(project, embedder).embedded == 0
    assert reindex(project).embedded == 0
    assert open_index(project, embedder).nearest(SearchQuery("persist state")) == []


def test_empty_project_skips_embedding(corpus):
    _, embedder, index = corpus
    report = index_project([], chunk, index, embedder)
    assert report.embedded == report.files == report.chunks == 0
    assert embedder.calls == []
    assert index.nearest(SearchQuery("persist state")) == []
