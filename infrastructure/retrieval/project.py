"""Index a target project's allowed Python, Kotlin and Markdown files."""

import hashlib
from pathlib import Path

from application.retrieval import IndexReport, index_project
from domain.retrieval import Chunk, EmbeddingPort, SourceFile
from infrastructure.retrieval.chunks_kotlin import kotlin_chunks
from infrastructure.retrieval.chunks_markdown import markdown_chunks
from infrastructure.retrieval.chunks_python import python_chunks
from infrastructure.retrieval.files import project_files
from infrastructure.retrieval.sqlite_index import SqliteIndex
from infrastructure.run_dirs import runs_dir


def index_path(project: Path) -> Path:
    identity = hashlib.sha256(str(Path(project).resolve()).encode("utf-8")).hexdigest()[:16]
    return Path(runs_dir()) / "retrieval" / identity / "index.sqlite"


def chunk_file(source: SourceFile) -> list[Chunk]:
    suffix = Path(source.path).suffix
    if suffix == ".py":
        return python_chunks(source)
    if suffix == ".md":
        return markdown_chunks(source)
    if suffix in {".kt", ".kts"}:
        return kotlin_chunks(source)
    return []


def open_index(project: Path, embedder: EmbeddingPort | None = None) -> SqliteIndex:
    return SqliteIndex(index_path(project), str(project.resolve()), embedder)


def reindex(project: Path, embedder: EmbeddingPort | None = None) -> IndexReport:
    return index_project(
        project_files(project), chunk_file, open_index(project, embedder), embedder,
    )
