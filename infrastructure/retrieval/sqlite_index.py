"""Persistent lexical retrieval over an atomically replaced source snapshot."""

import hashlib
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from domain.retrieval import Chunk, RetrievalError, RetrievedChunk, SearchQuery


class SqliteIndex:
    def __init__(self, db_path: Path, project: str):
        self.db_path = db_path
        self.project = project
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY, path TEXT NOT NULL, start_line INTEGER NOT NULL,
                    end_line INTEGER NOT NULL, part INTEGER NOT NULL, symbol TEXT NOT NULL,
                    kind TEXT NOT NULL, content TEXT NOT NULL, content_sha TEXT NOT NULL,
                    file_sha TEXT NOT NULL, vector BLOB);
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    chunk_id UNINDEXED, content, symbol, path,
                    tokenize="unicode61 tokenchars '_'");
            """)

    @contextmanager
    def _connection(self):
        try:
            with closing(sqlite3.connect(
                self.db_path, timeout=5, isolation_level=None,
            )) as connection:
                connection.row_factory = sqlite3.Row
                yield connection
        except sqlite3.OperationalError as error:
            message = str(error).lower()
            if 'locked' in message:
                raise RetrievalError('index_busy') from error
            if 'no such module' in message:
                raise RetrievalError('fts5_unavailable') from error
            raise

    def replace(self, chunks: list[Chunk]) -> str:
        identity = '\n'.join(sorted(chunk.chunk_id for chunk in chunks))
        snapshot = hashlib.sha256(identity.encode('utf-8')).hexdigest()[:32]
        with self._connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            try:
                connection.execute('DELETE FROM chunks')
                connection.execute('DELETE FROM chunks_fts')
                for chunk in chunks:
                    connection.execute(
                        'INSERT INTO chunks (chunk_id, path, start_line, end_line, part, symbol, '
                        'kind, content, content_sha, file_sha) '
                        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        (chunk.chunk_id, chunk.path, chunk.start_line, chunk.end_line, chunk.part,
                         chunk.symbol, chunk.kind, chunk.content, chunk.content_sha,
                         chunk.file_sha),
                    )
                    connection.execute(
                        'INSERT INTO chunks_fts (chunk_id, content, symbol, path) '
                        'VALUES (?, ?, ?, ?)',
                        (chunk.chunk_id, chunk.content, chunk.symbol, chunk.path),
                    )
                connection.execute(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES ('snapshot_id', ?)",
                    (snapshot,),
                )
                connection.execute('COMMIT')
            except BaseException:
                connection.execute('ROLLBACK')
                raise
        return snapshot

    def snapshot_id(self) -> str | None:
        with self._connection() as connection:
            row = connection.execute("SELECT value FROM meta WHERE key = 'snapshot_id'").fetchone()
        return row['value'] if row else None

    def search(self, query: SearchQuery) -> list[RetrievedChunk]:
        tokens = list(dict.fromkeys(re.findall(r'\w+', query.text)))[:64]
        if not tokens:
            return []
        expression = ' OR '.join(f'"{token}"' for token in tokens)
        kinds = sorted(query.kinds)
        # SearchQuery restricts kinds to the four domain values.
        kind_parameters = kinds + [None] * (4 - len(kinds))
        sql = """
            SELECT c.*, (SELECT value FROM meta WHERE key = 'snapshot_id') AS snapshot_id
            FROM chunks_fts JOIN chunks AS c ON c.chunk_id = chunks_fts.chunk_id
            WHERE chunks_fts MATCH ? AND substr(c.path, 1, ?) = ?
                AND (? = 0 OR c.kind IN (?, ?, ?, ?))
            ORDER BY bm25(chunks_fts) ASC, c.chunk_id ASC LIMIT ?
        """
        parameters = [expression, len(query.path_prefix), query.path_prefix,
                      len(kinds), *kind_parameters, query.top_k]
        with self._connection() as connection:
            rows = connection.execute(sql, parameters).fetchall()
        return [RetrievedChunk(
            chunk_id=row['chunk_id'], doc_id=row['path'], content=row['content'],
            score=1 / (60 + rank),
            metadata=dict(project=self.project, **{key: row[key] for key in (
                'path', 'start_line', 'end_line', 'symbol', 'kind', 'file_sha', 'snapshot_id',
            )}),
        ) for rank, row in enumerate(rows, 1)]
