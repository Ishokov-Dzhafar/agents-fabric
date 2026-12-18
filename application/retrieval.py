"""Prepare a complete source snapshot before publishing it to the index."""

from collections.abc import Callable
from dataclasses import dataclass

from domain.retrieval import Chunk, SourceFile


@dataclass(frozen=True)
class IndexReport:
    files: int
    chunks: int
    snapshot_id: str


def index_project(
    files: list[SourceFile], chunk: Callable[[SourceFile], list[Chunk]], index,
) -> IndexReport:
    chunks = [item for source in files for item in chunk(source)]
    snapshot_id = index.replace(chunks)
    return IndexReport(files=len(files), chunks=len(chunks), snapshot_id=snapshot_id)
