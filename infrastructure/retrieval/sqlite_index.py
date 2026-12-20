"""Persistent lexical and vector retrieval over an atomically replaced source snapshot."""

import array
import hashlib
import json
import math
import re
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path

from domain.retrieval import (
    MAX_TOP_K,
    Chunk,
    EmbeddingPort,
    EmbeddingProfile,
    RetrievalError,
    RetrievedChunk,
    SearchQuery,
    component,
    doc_type,
)

RRF_K, BRANCH_LIMIT = 60, MAX_TOP_K
SCHEMA_VERSION = "3"


def _vector(values, dimension: int) -> array.array:
    try:
        vector = array.array('f', values)
        if (len(vector) != dimension or not all(math.isfinite(value) for value in vector)
                or not any(vector)):
            raise RetrievalError('embedding_invalid')
    except (OverflowError, TypeError, ValueError) as error:
        raise RetrievalError('embedding_invalid') from error
    return vector


class SqliteIndex:
    def __init__(self, db_path: Path, project: str, embedder: EmbeddingPort | None = None):
        self.db_path = db_path
        self.project = project
        self.embedder = embedder
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            self._prepare_schema(connection)

    @staticmethod
    def _prepare_schema(connection: sqlite3.Connection) -> None:
        connection.execute(
            'CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        version_sql = 'SELECT value FROM meta WHERE key = ?'
        row = connection.execute(version_sql, ('schema',)).fetchone()
        if row is not None and row['value'] == SCHEMA_VERSION:
            return
        connection.execute('BEGIN IMMEDIATE')
        try:
            # Read again under the write lock: another process may have built the schema.
            row = connection.execute(version_sql, ('schema',)).fetchone()
            if row is None or row['value'] != SCHEMA_VERSION:
                # The index is derived data: drop an old one and let the next reindex refill it.
                if connection.execute(
                    'SELECT 1 FROM sqlite_master WHERE type = ? AND name = ?', ('table', 'chunks'),
                ).fetchone():
                    connection.execute('DROP TABLE IF EXISTS chunks_fts')
                    connection.execute('DROP TABLE IF EXISTS chunks')
                connection.execute('DELETE FROM meta')
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS chunks (
                        chunk_id TEXT PRIMARY KEY, path TEXT NOT NULL,
                        start_line INTEGER NOT NULL, end_line INTEGER NOT NULL,
                        part INTEGER NOT NULL, symbol TEXT NOT NULL, kind TEXT NOT NULL,
                        content TEXT NOT NULL, content_sha TEXT NOT NULL,
                        file_sha TEXT NOT NULL, header TEXT NOT NULL, embed_sha TEXT NOT NULL,
                        doc_type TEXT NOT NULL, component TEXT NOT NULL, vector BLOB)
                """)
                connection.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                        chunk_id UNINDEXED, content, symbol, path,
                        tokenize="unicode61 tokenchars '_'")
                """)
                connection.execute(
                    'INSERT INTO meta (key, value) VALUES (?, ?)', ('schema', SCHEMA_VERSION))
            connection.execute('COMMIT')
        except BaseException:
            connection.execute('ROLLBACK')
            raise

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

    def replace(
        self, chunks: list[Chunk], vectors: list[tuple[float, ...]] | None = None,
        profile: EmbeddingProfile | None = None,
    ) -> str:
        blobs = [None] * len(chunks)
        if vectors is not None:
            if profile is None or len(vectors) != len(chunks):
                raise RetrievalError('embedding_invalid')
            blobs = [_vector(vector, profile.dimension).tobytes() for vector in vectors]
        identity = '\n'.join(sorted(chunk.chunk_id for chunk in chunks))
        snapshot = hashlib.sha256(identity.encode('utf-8')).hexdigest()[:32]
        with self._connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            try:
                connection.execute('DELETE FROM chunks')
                connection.execute('DELETE FROM chunks_fts')
                for chunk, blob in zip(chunks, blobs, strict=True):
                    connection.execute(
                        'INSERT INTO chunks (chunk_id, path, start_line, end_line, part, symbol, '
                        'kind, content, content_sha, file_sha, header, embed_sha, doc_type, '
                        'component, vector) '
                        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        (chunk.chunk_id, chunk.path, chunk.start_line, chunk.end_line, chunk.part,
                         chunk.symbol, chunk.kind, chunk.content, chunk.content_sha,
                         chunk.file_sha, chunk.header, chunk.embed_sha, doc_type(chunk.path),
                         component(chunk.path), blob),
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
                connection.execute("DELETE FROM meta WHERE key = 'profile'")
                if vectors is not None:
                    connection.execute(
                        "INSERT INTO meta (key, value) VALUES ('profile', ?)",
                        (json.dumps(asdict(profile), sort_keys=True),),
                    )
                connection.execute('COMMIT')
            except BaseException:
                connection.execute('ROLLBACK')
                raise
        return snapshot

    def vectors_by_content(self, profile: EmbeddingProfile) -> dict[str, tuple[float, ...]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT c.embed_sha, c.vector FROM meta AS m JOIN chunks AS c "
                "WHERE m.key = 'profile' AND m.value = ? AND c.vector IS NOT NULL",
                (json.dumps(asdict(profile), sort_keys=True),),
            ).fetchall()
        return {row['embed_sha']: tuple(self._decode(row['vector'], profile.dimension))
                for row in rows}

    @staticmethod
    def _decode(blob: bytes, dimension: int) -> array.array:
        values = array.array('f')
        try:
            values.frombytes(blob)
        except ValueError as error:
            raise RetrievalError('embedding_invalid') from error
        return _vector(values, dimension)

    def nearest(self, query: SearchQuery) -> list[str]:
        with self._connection() as connection:
            return [row['chunk_id'] for row in self._nearest(query, connection)]

    def _nearest(self, query: SearchQuery, connection: sqlite3.Connection) -> list[sqlite3.Row]:
        if self.embedder is None:
            return []
        profile = self.embedder.profile
        kinds = sorted(query.kinds)
        kind_parameters = kinds + [None] * (4 - len(kinds))
        doc_types = sorted(query.doc_types)
        doc_parameters = doc_types + [None] * (3 - len(doc_types))
        rows = connection.execute(
            "SELECT m.value AS profile, c.*, "
            "(SELECT value FROM meta WHERE key = 'snapshot_id') AS snapshot_id "
            "FROM meta AS m LEFT JOIN chunks AS c ON c.vector IS NOT NULL "
            "AND substr(c.path, 1, ?) = ? "
            "AND (? = 0 OR c.kind IN (?, ?, ?, ?)) "
            "AND (? = 0 OR c.doc_type IN (?, ?, ?)) AND (? = '' OR c.component = ?) "
            "WHERE m.key = 'profile'",
            [len(query.path_prefix), query.path_prefix, len(kinds), *kind_parameters,
             len(doc_types), *doc_parameters, query.component, query.component],
        ).fetchall()
        if not rows:
            return []
        if json.loads(rows[0]['profile']) != asdict(profile):
            raise RetrievalError('profile_mismatch')
        vector = _vector(self.embedder.embed_query(query.text), profile.dimension)
        magnitude = math.hypot(*vector)
        scores = []
        for row in rows:
            if row['chunk_id'] is None:
                continue
            candidate = self._decode(row['vector'], profile.dimension)
            cosine = math.fsum(a * b for a, b in zip(vector, candidate, strict=True))
            cosine /= magnitude * math.hypot(*candidate)
            scores.append((cosine, row))
        scores.sort(key=lambda item: (-item[0], item[1]['chunk_id']))
        return [row for _, row in scores[:BRANCH_LIMIT]]

    def snapshot_id(self) -> str | None:
        with self._connection() as connection:
            row = connection.execute("SELECT value FROM meta WHERE key = 'snapshot_id'").fetchone()
        return row['value'] if row else None

    def search(self, query: SearchQuery) -> list[RetrievedChunk]:
        tokens = list(dict.fromkeys(re.findall(r'\w+', query.text)))[:64]
        expression = ' OR '.join(f'"{token}"' for token in tokens)
        kinds = sorted(query.kinds)
        # SearchQuery restricts kinds to the four domain values.
        kind_parameters = kinds + [None] * (4 - len(kinds))
        doc_types = sorted(query.doc_types)
        doc_parameters = doc_types + [None] * (3 - len(doc_types))
        # The lexical branch never uses the vector BLOB, so it lists its columns instead of c.*.
        sql = """
            SELECT c.chunk_id, c.path, c.start_line, c.end_line, c.part, c.symbol, c.kind,
                   c.content, c.content_sha, c.file_sha, c.header,
                   (SELECT value FROM meta WHERE key = 'snapshot_id') AS snapshot_id
            FROM chunks_fts JOIN chunks AS c ON c.chunk_id = chunks_fts.chunk_id
            WHERE chunks_fts MATCH ? AND substr(c.path, 1, ?) = ?
                AND (? = 0 OR c.kind IN (?, ?, ?, ?))
                AND (? = 0 OR c.doc_type IN (?, ?, ?)) AND (? = '' OR c.component = ?)
            ORDER BY bm25(chunks_fts) ASC, c.chunk_id ASC LIMIT ?
        """
        parameters = [expression, len(query.path_prefix), query.path_prefix,
                      len(kinds), *kind_parameters,
                      len(doc_types), *doc_parameters, query.component, query.component,
                      BRANCH_LIMIT]
        with self._connection() as connection:
            connection.execute('BEGIN')
            lexical = connection.execute(sql, parameters).fetchall() if tokens else []
            semantic = self._nearest(query, connection)
        scores = {}
        candidates = {}
        for branch in (lexical, semantic):
            for rank, row in enumerate(branch, 1):
                chunk_id = row['chunk_id']
                scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (RRF_K + rank)
                candidates[chunk_id] = row
        ranked = sorted(candidates, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
        return [RetrievedChunk(
            chunk_id=row['chunk_id'], doc_id=row['path'], content=row['content'],
            score=scores[row['chunk_id']],
            metadata=dict(project=self.project, **{key: row[key] for key in (
                'path', 'start_line', 'end_line', 'symbol', 'kind', 'header', 'file_sha',
                'snapshot_id',
            )}),
        ) for row in (candidates[chunk_id] for chunk_id in ranked[:query.top_k])]
