"""Vector persistence, filtered candidates and atomic replacement."""

import array
import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from domain.retrieval import Chunk, EmbeddingProfile, RetrievalError, SearchQuery
from infrastructure.retrieval.sqlite_index import SqliteIndex


class QueryEmbedder:
    profile = EmbeddingProfile('fake', 'model', 'd1', 3, 'prep')
    vector = (1.0, 0.0, 0.0)

    def embed_query(self, text):
        return self.vector


@pytest.fixture
def vector_index(tmp_path):
    embedder = QueryEmbedder()
    index = SqliteIndex(tmp_path / 'index.sqlite', 'project', embedder)
    chunks = [Chunk(f'{i}.py', 1, 1, '', 'function', f'text {i}', 's') for i in range(60)]
    index.replace(chunks, [(1.0, 0.0, 0.0)] * len(chunks), embedder.profile)
    return index, chunks, embedder


def test_candidates_limit_ties_and_float32_storage(vector_index):
    index, chunks, embedder = vector_index
    assert index.nearest(SearchQuery('meaning', top_k=1)) == sorted(
        chunk.chunk_id for chunk in chunks)[:50]
    assert index.vectors_by_content(embedder.profile) == {
        chunk.content_sha: (1.0, 0.0, 0.0) for chunk in chunks}
    with closing(sqlite3.connect(index.db_path)) as connection:
        vector, = connection.execute('SELECT vector FROM chunks LIMIT 1').fetchone()
    assert vector == array.array('f', [1, 0, 0]).tobytes()


def test_filters_and_reopen(vector_index):
    index, chunks, embedder = vector_index
    assert index.nearest(SearchQuery('meaning', path_prefix='1.py')) == [chunks[1].chunk_id]
    assert index.nearest(SearchQuery('meaning', kinds=frozenset({'section'}))) == []
    reopened = SqliteIndex(index.db_path, 'project', embedder)
    assert reopened.nearest(SearchQuery('meaning')) == index.nearest(SearchQuery('meaning'))
    assert SqliteIndex(index.db_path, 'project').nearest(SearchQuery('meaning')) == []


def test_profile_mismatch_and_vectorless_replacement(vector_index):
    index, chunks, embedder = vector_index
    embedder.profile = replace(embedder.profile, digest='other')
    assert index.vectors_by_content(embedder.profile) == {}
    with pytest.raises(RetrievalError, match='profile_mismatch'):
        index.nearest(SearchQuery('meaning'))
    index.replace(chunks)
    assert index.nearest(SearchQuery('meaning')) == []
    assert index.vectors_by_content(embedder.profile) == {}


@pytest.mark.parametrize('vector', [(0, 0, 0), (float('nan'), 0, 0),
                                   (float('inf'), 0, 0), (1, 0), (1e40, 0, 0),
                                   (1e-50, 0, 0)])
def test_invalid_queries(vector_index, vector):
    index, _, embedder = vector_index
    embedder.vector = vector
    with pytest.raises(RetrievalError, match='embedding_invalid'):
        index.nearest(SearchQuery('meaning'))


def test_replace_validation_and_atomic_profile(vector_index):
    index, chunks, embedder = vector_index
    snapshot = index.snapshot_id()
    with pytest.raises(RetrievalError, match='embedding_invalid'):
        index.replace(chunks, [(0, 0, 0)] * len(chunks), embedder.profile)
    with pytest.raises(RetrievalError, match='embedding_invalid'):
        index.replace(chunks, [], embedder.profile)
    with pytest.raises(sqlite3.IntegrityError):
        index.replace([chunks[0], chunks[0]], [(1, 0, 0)] * 2,
                      replace(embedder.profile, digest='other'))
    assert index.snapshot_id() == snapshot
    assert index.nearest(SearchQuery('meaning'))


def test_filtered_corrupt_vector_is_not_scored(vector_index):
    index, chunks, _ = vector_index
    with closing(sqlite3.connect(index.db_path)) as connection:
        connection.execute('UPDATE chunks SET vector = ? WHERE chunk_id = ?',
                           (b'x', chunks[0].chunk_id))
        connection.commit()
    assert index.nearest(SearchQuery('meaning', path_prefix='1.py')) == [chunks[1].chunk_id]
    with pytest.raises(RetrievalError, match='embedding_invalid'):
        index.nearest(SearchQuery('meaning'))


def test_cosine_retains_zero_and_negative_candidates(vector_index):
    index, chunks, embedder = vector_index
    index.replace(chunks[:3], [(0, 1, 0), (-1, 0, 0), (1, 0, 0)], embedder.profile)
    assert index.nearest(SearchQuery('meaning')) == [
        chunks[2].chunk_id, chunks[0].chunk_id, chunks[1].chunk_id,
    ]
