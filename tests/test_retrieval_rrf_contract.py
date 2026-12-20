"""Characterization: the hybrid score is exactly the reciprocal-rank sum with k=60."""

import pytest
from fake_embedding import FakeEmbedder

from domain.retrieval import Chunk, SearchQuery
from infrastructure.retrieval.sqlite_index import SqliteIndex

A = Chunk("a.py", 1, 1, "", "function", "alpha alpha alpha", "s")
B = Chunk("b.py", 1, 1, "", "function", "alpha beta gamma delta", "s")
C = Chunk("c.py", 1, 1, "", "function", "zeta", "s")


@pytest.fixture
def index(tmp_path):
    embedder = FakeEmbedder({"alpha": (1, 0, 0)})
    index = SqliteIndex(tmp_path / "index.sqlite", "project", embedder)
    index.replace([A, B, C], [(0, 1, 0), (0.8, 0.6, 0), (1, 0.1, 0)], embedder.profile)
    return index


def test_vector_branch_order_is_c_b_a(index):
    assert index.nearest(SearchQuery("alpha")) == [C.chunk_id, B.chunk_id, A.chunk_id]


def test_scores_are_exact_rrf_sums(index):
    results = index.search(SearchQuery("alpha"))
    assert [r.doc_id for r in results] == ["a.py", "b.py", "c.py"]
    assert [r.score for r in results] == pytest.approx(
        [1 / (60 + 1) + 1 / (60 + 3), 1 / (60 + 2) + 1 / (60 + 2), 1 / (60 + 1)], abs=1e-12)


def test_document_in_both_branches_beats_document_in_one(index):
    scores = {r.doc_id: r.score for r in index.search(SearchQuery("alpha"))}
    assert scores["a.py"] > scores["c.py"]
    assert scores["b.py"] > scores["c.py"]
