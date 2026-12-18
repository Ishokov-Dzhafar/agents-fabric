"""The indexing use case prepares the complete snapshot before replacing it."""

from dataclasses import FrozenInstanceError

import pytest

from application.retrieval import IndexReport, index_project
from domain.retrieval import Chunk, SourceFile


class RecordingIndex:
    def __init__(self):
        self.replacements = []

    def replace(self, chunks):
        self.replacements.append(chunks)
        return "snapshot"


def test_index_project_replaces_once_with_all_chunks_and_reports_input_files():
    files = [SourceFile("a.py", "alpha", "a"), SourceFile("b.md", "beta", "b"),
             SourceFile("empty.kt", "", "c")]
    chunks = [Chunk("a.py", 1, 1, "alpha", "function", "alpha", "a"),
              Chunk("b.md", 1, 1, "beta", "section", "beta", "b")]
    index = RecordingIndex()
    seen = []

    def chunk(source):
        seen.append(source)
        return [item for item in chunks if item.path == source.path]

    report = index_project(files, chunk, index)

    assert seen == files
    assert index.replacements == [chunks]
    assert report == IndexReport(files=3, chunks=2, snapshot_id="snapshot")
    with pytest.raises(FrozenInstanceError):
        report.files = 0


def test_empty_project_replaces_with_empty_snapshot():
    index = RecordingIndex()

    def chunk(source):
        pytest.fail("empty project must not invoke chunker")

    assert index_project([], chunk, index) == IndexReport(0, 0, "snapshot")
    assert index.replacements == [[]]


def test_chunking_failure_does_not_replace_partial_snapshot():
    files = [SourceFile("a.py", "alpha", "a"), SourceFile("b.py", "beta", "b")]
    index = RecordingIndex()

    def chunk(source):
        if source.path == "b.py":
            raise RuntimeError("chunking failed")
        return [Chunk(source.path, 1, 1, "alpha", "function", source.text, source.file_sha)]

    with pytest.raises(RuntimeError, match="chunking failed"):
        index_project(files, chunk, index)

    assert index.replacements == []


def test_replace_failure_propagates():
    class FailingIndex:
        def replace(self, chunks):
            raise RuntimeError("replace failed")

    with pytest.raises(RuntimeError, match="replace failed"):
        index_project([], lambda source: [], FailingIndex())
