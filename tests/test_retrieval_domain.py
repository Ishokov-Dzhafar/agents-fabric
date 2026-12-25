"""Public retrieval contracts and deterministic source identities."""

import pytest

from domain.retrieval import SearchQuery


def test_query_defaults():
    query = SearchQuery("a")
    assert query.top_k == 5
    assert query.path_prefix == ""
    assert query.kinds == frozenset()


@pytest.mark.parametrize("text", ["", "  \n", "я" * 1501])
def test_query_rejects_empty_or_oversized_text(text):
    with pytest.raises(ValueError):
        SearchQuery(text)


def test_query_accepts_utf8_byte_limit():
    assert SearchQuery("я" * 1500).text == "я" * 1500


@pytest.mark.parametrize("top_k", [0, 51, True, "5", 5.0])
def test_query_rejects_invalid_top_k(top_k):
    with pytest.raises(ValueError):
        SearchQuery("a", top_k=top_k)


@pytest.mark.parametrize("top_k", [1, 50])
def test_query_accepts_top_k_boundaries(top_k):
    assert SearchQuery("a", top_k=top_k).top_k == top_k


def test_query_rejects_unknown_kind():
    with pytest.raises(ValueError):
        SearchQuery("a", kinds=frozenset({"x"}))


def test_query_preserves_filters():
    query = SearchQuery("a", path_prefix="src/", kinds=frozenset({"function", "section"}))
    assert query.path_prefix == "src/"
    assert query.kinds == frozenset({"function", "section"})


def test_chunk_hashes_and_identity():
    from dataclasses import replace

    from domain.retrieval import Chunk

    chunk = Chunk("a.py", 1, 2, "f", "function", "def f():\n    pass", "s")
    assert chunk.content_sha == "58b8ff3ff924b02c66c91368ec126913ff191a1ced8ef88c3a0b1b9236218fd1"
    assert chunk.chunk_id == "92ff9fb756a90c4c9efd340719dd75b5"
    assert replace(chunk).chunk_id == chunk.chunk_id
    assert replace(chunk, content="changed").chunk_id != chunk.chunk_id
    assert replace(chunk, start_line=2).chunk_id != chunk.chunk_id
    assert replace(chunk, part=1).chunk_id != chunk.chunk_id
    assert replace(chunk, file_sha="different").chunk_id == chunk.chunk_id


@pytest.mark.parametrize("code", ["index_missing", "fts5_unavailable", "index_busy",
                                 "profile_mismatch", "embedding_unavailable", "embedding_invalid"])
def test_retrieval_error_exposes_only_its_code(code):
    from domain.retrieval import RetrievalError

    error = RetrievalError(code)
    assert isinstance(error, RuntimeError)
    assert error.code == code
    assert str(error) == code


def test_retrieval_error_rejects_unknown_code():
    from domain.retrieval import RetrievalError

    with pytest.raises(ValueError):
        RetrievalError("x")
