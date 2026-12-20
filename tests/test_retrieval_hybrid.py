"""Hybrid search fuses independently filtered lexical and vector rankings."""

import pytest
from fake_embedding import FakeEmbedder
from test_retrieval_vectors import TABLE, chunk

from application.retrieval import index_project
from domain.retrieval import Chunk, RetrievalError, SearchQuery, SourceFile
from infrastructure.retrieval.sqlite_index import SqliteIndex


@pytest.fixture
def corpus(tmp_path):
    files = [SourceFile('docs/adr.md', 'We store runs in SQLite', 's'),
             SourceFile('b.py', 'def send_email(): pass', 's'),
             SourceFile('a.py', 'def parse_config(path): pass', 's')]
    embedder = FakeEmbedder(TABLE)
    index = SqliteIndex(tmp_path / 'index.sqlite', 'project', embedder)
    index_project(files, chunk, index, embedder)
    return index, files


def test_hybrid_scores_combine_both_rankings(corpus):
    index, files = corpus
    results = index.search(SearchQuery('parse_config persist'))
    assert [r.doc_id for r in results] == ['a.py', 'docs/adr.md', 'b.py']
    assert [r.score for r in results] == pytest.approx([1 / 61 + 1 / 62, 1 / 61, 1 / 63])
    assert results[0].score > 1 / 61
    assert results[0].content == files[2].text
    assert results[0].metadata == dict(
        project='project', path='a.py', start_line=1, end_line=1,
        symbol='parse_config', kind='function', header='[Doc: a.py | Section: parse_config]',
        file_sha='s', snapshot_id=index.snapshot_id(),
    )


def test_top_k_is_applied_after_fusion_and_ids_are_unique(corpus):
    index, _ = corpus
    assert [r.doc_id for r in index.search(SearchQuery('parse_config persist', top_k=1))] == [
        'a.py']
    results = index.search(SearchQuery('parse_config persist', top_k=50))
    assert len(results) == len({r.chunk_id for r in results}) == 3


def test_equal_fused_scores_use_chunk_id_deterministically(tmp_path):
    chunks = [Chunk('x.py', 1, 1, '', 'function', 'alpha alpha alpha', 's'),
              Chunk('y.py', 1, 1, '', 'function', 'alpha beta gamma delta', 's')]
    embedder = FakeEmbedder({'alpha alpha': (0.5, 0.5, 0), 'delta': (1, 0, 0),
                             'alpha': (1, 0, 0)})
    index = SqliteIndex(tmp_path / 'index.sqlite', 'project', embedder)
    index.replace(chunks, embedder.embed_documents([c.content for c in chunks]), embedder.profile)
    first = index.search(SearchQuery('alpha'))
    assert [r.chunk_id for r in first] == sorted(c.chunk_id for c in chunks)
    assert [r.score for r in first] == pytest.approx([1 / 61 + 1 / 62] * 2)
    assert index.search(SearchQuery('alpha')) == first


@pytest.mark.parametrize('filters', [
    {'kinds': frozenset({'section'})}, {'path_prefix': 'docs/'},
])
def test_filters_apply_before_branch_ranks(corpus, filters):
    index, _ = corpus
    result, = index.search(SearchQuery('parse_config persist', **filters))
    assert result.doc_id == 'docs/adr.md'
    assert result.score == pytest.approx(1 / 61)


def test_path_filter_reranks_both_branches(corpus):
    index, _ = corpus
    result, = index.search(SearchQuery('parse_config persist', path_prefix='a.py'))
    assert result.doc_id == 'a.py'
    assert result.score == pytest.approx(2 / 61)


@pytest.mark.parametrize('text', ['persist state', '!!!'])
def test_semantic_results_need_no_lexical_tokens_or_overlap(corpus, text):
    index, _ = corpus
    results = index.search(SearchQuery(text))
    assert len(results) == 3
    assert [r.score for r in results] == pytest.approx([1 / 61, 1 / 62, 1 / 63])


def test_without_embedder_uses_only_lexical_results(corpus):
    index, _ = corpus
    plain = SqliteIndex(index.db_path, 'project')
    result, = plain.search(SearchQuery('parse_config persist'))
    assert result.doc_id == 'a.py'
    assert result.score == pytest.approx(1 / 61)


def test_without_stored_profile_uses_only_lexical_results(corpus):
    index, files = corpus
    index.replace([chunk(source)[0] for source in files])
    result, = index.search(SearchQuery('parse_config persist'))
    assert result.doc_id == 'a.py'
    assert result.score == pytest.approx(1 / 61)


@pytest.mark.parametrize('text', ['parse_config persist', '!!!'])
def test_profile_mismatch_propagates(corpus, text):
    index, _ = corpus
    changed = SqliteIndex(index.db_path, 'project', FakeEmbedder(TABLE, digest='d2'))
    with pytest.raises(RetrievalError, match='profile_mismatch'):
        changed.search(SearchQuery(text))


def test_each_branch_contributes_only_fifty_candidates(tmp_path):
    lexical = [Chunk(f'code/{i}.py', 1, 1, '', 'function', 'alpha', 's') for i in range(51)]
    semantic = [Chunk(f'docs/{i}.md', 1, 1, '', 'section', 'beta', 's') for i in range(50)]
    chunks = lexical + semantic
    embedder = FakeEmbedder({'alpha': (1, 0, 0)})
    index = SqliteIndex(tmp_path / 'index.sqlite', 'project', embedder)
    index.replace(chunks, [(0, 1, 0)] * 51 + [(1, 0, 0)] * 50, embedder.profile)
    results = index.search(SearchQuery('alpha', top_k=50))
    assert len(results) == 50
    assert all(r.score <= 1 / 61 for r in results)
    assert {r.metadata['kind'] for r in results} == {'function', 'section'}
