"""Prepare a complete source snapshot before publishing it to the index."""

import math
from collections.abc import Callable
from dataclasses import dataclass

from domain.retrieval import MAX_TEXT_BYTES, Chunk, EmbeddingPort, RetrievalError, SourceFile


@dataclass(frozen=True)
class IndexReport:
    files: int
    chunks: int
    snapshot_id: str
    embedded: int = 0


def index_project(
    files: list[SourceFile], chunk: Callable[[SourceFile], list[Chunk]], index,
    embedder: EmbeddingPort | None = None,
) -> IndexReport:
    chunks = [item for source in files for item in chunk(source)]
    if embedder is None:
        snapshot_id = index.replace(chunks)
        return IndexReport(files=len(files), chunks=len(chunks), snapshot_id=snapshot_id)

    profile = embedder.profile
    cached = index.vectors_by_content(profile)
    new_content = {item.content_sha: item.content for item in chunks
                   if item.content_sha not in cached}
    texts = list(new_content.values())
    fresh = embedder.embed_documents(texts) if texts else []
    if len(fresh) != len(texts):
        raise RetrievalError("embedding_invalid")
    cached.update(zip(new_content, fresh, strict=True))
    vectors = [cached[item.content_sha] for item in chunks]
    for vector in vectors:
        if (len(vector) != profile.dimension
                or not all(math.isfinite(value) for value in vector)
                or not any(vector)):
            raise RetrievalError("embedding_invalid")
    snapshot_id = index.replace(chunks, vectors=vectors, profile=profile)
    return IndexReport(files=len(files), chunks=len(chunks), snapshot_id=snapshot_id,
                       embedded=len(texts))


def build_query(source: str, text: str) -> str | None:
    if source == "diff":
        kept = [line for line in text.splitlines(keepends=True)
                if line.startswith(("+", "-", "@@", "diff --git"))]
        data = "".join(kept).encode("utf-8")[:MAX_TEXT_BYTES]
    elif source == "error":
        data = text.encode("utf-8")[-MAX_TEXT_BYTES:]
    else:
        raise ValueError(source)
    # A truncated boundary may split a character; errors="ignore" drops only it.
    query = data.decode("utf-8", errors="ignore").strip()
    return query or None
