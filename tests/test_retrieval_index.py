"""SQLite retrieval persistence, query safety and atomic replacement."""

import hashlib
import re
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from domain.retrieval import MAX_TOP_K, Chunk, EmbeddingProfile, RetrievalError, SearchQuery
from infrastructure.retrieval.sqlite_index import SqliteIndex


class RecordingConnection:
    """Delegates to a connection and records every statement it executes."""

    def __init__(self, connection, statements):
        self._connection = connection
        self.statements = statements

    def __getattr__(self, name):
        return getattr(self._connection, name)

    def execute(self, sql, *args, **kwargs):
        self.statements.append(' '.join(sql.split()))
        return self._connection.execute(sql, *args, **kwargs)


@pytest.fixture
def statements(monkeypatch):
    """SQL text of every statement the index issues, as issued."""
    recorded = []
    real_connection = SqliteIndex._connection

    @contextmanager
    def recording(self):
        with real_connection(self) as connection:
            yield RecordingConnection(connection, recorded)

    monkeypatch.setattr(SqliteIndex, '_connection', recording)
    return recorded


class QueryEmbedder:
    profile = EmbeddingProfile('fake', 'model', 'd1', 3, 'prep')

    def embed_query(self, text):
        return (1.0, 0.0, 0.0)


def lexical_statement(statements):
    """The statement of the lexical FTS branch, as opposed to the vector one."""
    selects = [sql for sql in statements if sql.upper().startswith('SELECT')]
    lexical, = [sql for sql in selects if 'chunks_fts MATCH' in sql]
    return lexical


def selected_columns(statement):
    """What a SELECT asks SQLite for: either every column or an explicit list."""
    projection, = re.match(r'SELECT (.+) FROM ', statement).groups()
    return [part.split('.')[-1].strip() for part in projection.split(',')]


@pytest.fixture
def corpus():
    return [
        Chunk('a.py', 1, 2, 'parse_config', 'function', 'def parse_config(path): ...', 'a'),
        Chunk('b.py', 3, 4, 'send_email', 'function', 'def send_email(): ...', 'b'),
        Chunk('docs/adr.md', 1, 1, 'Storage', 'section', 'We store runs in SQLite', 'c'),
    ]


@pytest.fixture
def index(tmp_path, corpus):
    index = SqliteIndex(tmp_path / 'nested' / 'index.sqlite', 'project')
    assert index.snapshot_id() is None
    assert index.search(SearchQuery('def')) == []
    index.replace(corpus)
    return index


def test_search_metadata_and_score(index, corpus):
    result, = index.search(SearchQuery('parse_config'))
    assert result.chunk_id == corpus[0].chunk_id
    assert result.doc_id == 'a.py'
    assert result.content == corpus[0].content
    assert result.score == pytest.approx(1 / 61)
    assert result.metadata == dict(project='project', path='a.py', start_line=1, end_line=2,
                                   symbol='parse_config', kind='function',
                                   header='[Doc: a.py | Section: parse_config]', file_sha='a',
                                   snapshot_id=index.snapshot_id())


@pytest.mark.parametrize('text', ['kubernetes', '\"*()', 'parse', 'config'])
def test_no_matches_and_punctuation(index, text):
    assert index.search(SearchQuery(text)) == []


def test_limit_filters_and_safe_syntax(index):
    assert len(index.search(SearchQuery('def', top_k=1))) == 1
    assert [r.doc_id for r in index.search(SearchQuery('SQLite def', path_prefix='docs/'))] == [
        'docs/adr.md']
    results = index.search(SearchQuery('SQLite def', kinds=frozenset({'function'})))
    assert {r.doc_id for r in results} == {'a.py', 'b.py'}
    assert index.search(SearchQuery('"parse_config" OR *'))[0].doc_id == 'a.py'
    assert index.search(SearchQuery('def', path_prefix="' OR 1=1 --")) == []


def test_persistence_and_replacement(index, corpus):
    snapshot = index.snapshot_id()
    reopened = SqliteIndex(index.db_path, 'project')
    assert reopened.snapshot_id() == snapshot
    assert reopened.search(SearchQuery('def')) == index.search(SearchQuery('def'))
    assert index.replace(list(reversed(corpus))) == snapshot
    assert index.replace(corpus[1:]) != snapshot
    assert index.search(SearchQuery('parse_config')) == []


def test_snapshot_and_empty_replacement(index, corpus):
    identity = '\n'.join(sorted(c.chunk_id for c in corpus))
    expected = hashlib.sha256(identity.encode()).hexdigest()[:32]
    assert index.snapshot_id() == expected
    assert index.replace([]) == hashlib.sha256(b'').hexdigest()[:32]
    assert index.search(SearchQuery('def')) == []


def test_duplicate_rolls_back(index, corpus):
    snapshot = index.snapshot_id()
    results = index.search(SearchQuery('def'))
    with pytest.raises(sqlite3.IntegrityError):
        index.replace([corpus[0], corpus[0]])
    assert index.snapshot_id() == snapshot
    assert index.search(SearchQuery('def')) == results
    assert index.replace(corpus) == snapshot


def test_locked_writer(index, corpus):
    with closing(sqlite3.connect(index.db_path, isolation_level=None)) as connection:
        connection.execute('BEGIN IMMEDIATE')
        with pytest.raises(RetrievalError, match='index_busy') as error:
            index.replace([])
        assert error.value.code == 'index_busy'
        connection.execute('ROLLBACK')
    assert index.search(SearchQuery('parse_config'))


def test_literal_prefix_and_filters_before_limit(index, corpus):
    chunks = [replace(corpus[0], path='src_%/a.py'), replace(corpus[0], path='srcXY/a.py')]
    index.replace(chunks)
    results = index.search(SearchQuery('def', top_k=1, path_prefix='src_%/'))
    assert [r.doc_id for r in results] == ['src_%/a.py']
    index.replace([replace(corpus[0], kind='module'), corpus[1]])
    results = index.search(SearchQuery('def', top_k=1, kinds=frozenset({'function'})))
    assert results[0].doc_id == 'b.py'


def test_ties_and_rank_scores(index, corpus):
    chunks = [replace(corpus[0], path=f'{i}.py') for i in range(4)]
    index.replace(chunks)
    results = index.search(SearchQuery('def'))
    assert [r.chunk_id for r in results] == sorted(c.chunk_id for c in chunks)
    assert [r.score for r in results] == [1 / (60 + rank) for rank in range(1, 5)]


def test_tokens_are_unique_and_capped(index, corpus):
    index.replace([replace(corpus[0], content='last_token', symbol='')])
    first = [f'token{i}' for i in range(64)]
    assert index.search(SearchQuery(' '.join(first + ['last_token']))) == []
    assert index.search(SearchQuery(' '.join(['repeat'] * 64 + ['last_token'])))


@pytest.mark.parametrize(('message', 'code'), [
    ('database is locked', 'index_busy'), ('no such module: fts5', 'fts5_unavailable'),
])
def test_operational_errors_are_translated(tmp_path, monkeypatch, message, code):
    def fail(*args, **kwargs):
        raise sqlite3.OperationalError(message)
    monkeypatch.setattr(sqlite3, 'connect', fail)
    with pytest.raises(RetrievalError) as error:
        SqliteIndex(tmp_path / 'index.sqlite', 'project')
    assert error.value.code == code


def test_other_operational_errors_propagate(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise sqlite3.OperationalError('disk I/O error')
    monkeypatch.setattr(sqlite3, 'connect', fail)
    with pytest.raises(sqlite3.OperationalError, match='disk I/O error'):
        SqliteIndex(tmp_path / 'index.sqlite', 'project')


def test_lexical_search_does_not_read_the_vector_column(index, statements):
    index.search(SearchQuery('def'))
    columns = selected_columns(lexical_statement(statements))
    assert columns != ['*'], 'the lexical branch must list its columns, not SELECT c.*'
    assert 'vector' not in columns
    used = {'path', 'start_line', 'end_line', 'symbol', 'kind', 'content', 'file_sha'}
    assert used <= set(columns)
    assert index.search(SearchQuery('def'))


def test_nearest_bound_is_the_domain_constant_not_a_literal(tmp_path):
    """`nearest` caps candidates at MAX_TOP_K, so the two bounds cannot drift apart."""
    source = (Path(__file__).resolve().parent.parent
              / 'infrastructure/retrieval/sqlite_index.py').read_text()
    assert 'MAX_TOP_K' in source, 'nearest must bound its candidates with the domain constant'
    index = SqliteIndex(tmp_path / 'index.sqlite', 'project', QueryEmbedder())
    chunks = [Chunk(f'{i}.py', 1, 1, '', 'function', f'text {i}', 's') for i in range(60)]
    index.replace(chunks, [(1.0, 0.0, 0.0)] * len(chunks), QueryEmbedder.profile)
    assert len(index.nearest(SearchQuery('meaning'))) == MAX_TOP_K


def test_multiple_kind_filter(index, corpus):
    index.replace([*corpus, replace(corpus[0], path='module.py', kind='module')])
    results = index.search(SearchQuery('SQLite def', kinds=frozenset({'function', 'section'})))
    assert {row.doc_id for row in results} == {'a.py', 'b.py', 'docs/adr.md'}
