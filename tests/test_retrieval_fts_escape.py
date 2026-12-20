"""Characterization: no query text can break the FTS5 expression or reach SQL."""

import sqlite3
from contextlib import closing

import pytest

from domain.retrieval import Chunk, SearchQuery
from infrastructure.retrieval.sqlite_index import SqliteIndex


@pytest.fixture
def index(tmp_path):
    index = SqliteIndex(tmp_path / "index.sqlite", "project")
    index.replace([
        Chunk("a.py", 1, 1, "alpha_fn", "function", "def alpha_fn(): beta", "s"),
        Chunk("b.py", 1, 1, "", "function", "gamma NOT delta", "s"),
        Chunk("c.md", 1, 1, "Unicode", "section", "привет мир 日本語", "s"),
    ])
    return index


ADVERSARIAL = ['"', '""', '"alpha', "alpha'", "'", "-", "-alpha", "alpha-beta", "a:b",
               "content:alpha", "path:a.py", "*", "alpha*", "^alpha", "AND", "OR", "NOT", "NEAR",
               "NEAR(", "NEAR(alpha beta)", "alpha AND", "OR beta", "(", ")", "(alpha", "alpha)",
               "{alpha}", "[alpha]", "\\", "\\\\", "alpha\x00beta", ".,;!?", "🙂", "%", "_",
               "'; DROP TABLE chunks; --", '" OR 1=1 --', "alpha " * 100]


@pytest.mark.parametrize("text", ADVERSARIAL)
def test_adversarial_text_never_raises(index, text):
    assert isinstance(index.search(SearchQuery(text)), list)


@pytest.mark.parametrize("text", ['"', "-", "*", "(", ".,;!?", "🙂", "''"])
def test_text_without_word_characters_finds_nothing(index, text):
    assert index.search(SearchQuery(text)) == []


@pytest.mark.parametrize(("text", "path"), [
    ("alpha-beta", "a.py"), ("content:alpha_fn", "a.py"), ("NEAR(alpha_fn beta)", "a.py"),
    ("delta AND", "b.py"), ("привет", "c.md"), ("日本語", "c.md"), ("alpha_fn*", "a.py"),
])
def test_operators_are_plain_terms(index, text, path):
    assert path in {r.doc_id for r in index.search(SearchQuery(text))}


def test_not_is_a_term_not_an_operator(index):
    assert [r.doc_id for r in index.search(SearchQuery("gamma NOT"))] == ["b.py"]


def test_injection_text_leaves_tables_intact(index):
    index.search(SearchQuery("'; DROP TABLE chunks; --"))
    with closing(sqlite3.connect(index.db_path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM chunks").fetchone() == (3,)
        assert connection.execute("SELECT COUNT(*) FROM chunks_fts").fetchone() == (3,)
