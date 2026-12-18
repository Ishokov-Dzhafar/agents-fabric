"""Whole-project retrieval snapshots and project isolation."""

import hashlib
from pathlib import Path

import pytest

from domain.retrieval import SearchQuery, SourceFile
from infrastructure.retrieval import project as retrieval


@pytest.fixture
def project(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    return project


def test_reindex_searches_python_and_markdown(project):
    (project / "service.py").write_text("def calculate_total():\n    return 42\n")
    (project / "docs").mkdir()
    (project / "docs" / "adr.md").write_text("# Storage\nUse durableledger.\n")

    report = retrieval.reindex(project)
    index = retrieval.open_index(project)

    assert report.files == 2
    assert report.chunks == 2
    assert report.snapshot_id == index.snapshot_id()
    assert [hit.doc_id for hit in index.search(SearchQuery("calculate_total"))] == ["service.py"]
    assert [hit.doc_id for hit in index.search(SearchQuery("durableledger"))] == ["docs/adr.md"]


def test_reindex_searches_mixed_python_kotlin_and_scripts(project):
    (project / "service.py").write_text("def python_total():\n    return 42\n")
    (project / "Service.kt").write_text(
        "class Service {\n  fun kotlinTotal(): Int {\n    return 42\n  }\n}\n")
    (project / "build.kts").write_text('println("scriptmarker")\n')

    report = retrieval.reindex(project)
    index = retrieval.open_index(project)

    assert report.files == 3
    for query, path, start, end, symbol, kind in [
        ("python_total", "service.py", 1, 2, "python_total", "function"),
        ("kotlinTotal", "Service.kt", 2, 4, "Service.kotlinTotal", "function"),
        ("scriptmarker", "build.kts", 1, 2, "", "module"),
    ]:
        hit, = index.search(SearchQuery(query))
        assert hit.doc_id == path
        assert hit.metadata["start_line"] == start
        assert hit.metadata["end_line"] == end
        assert hit.metadata["symbol"] == symbol
        assert hit.metadata["kind"] == kind


def test_reindex_replaces_modified_content(project):
    source = project / "service.py"
    source.write_text('def calculate():\n    return "oldword"\n')
    before = retrieval.reindex(project)
    index = retrieval.open_index(project)
    assert index.search(SearchQuery("oldword"))

    source.write_text('def calculate():\n    return "newword"\n')
    after = retrieval.reindex(project)

    assert after.snapshot_id != before.snapshot_id
    assert index.search(SearchQuery("oldword")) == []
    assert index.search(SearchQuery("newword"))


def test_reindex_preserves_same_line_kotlin_symbols_and_stable_snapshot(project):
    (project / "Service.kt").write_text("class C { fun a()=1; fun b()=2; }")

    first = retrieval.reindex(project)
    index = retrieval.open_index(project)
    before = index.search(SearchQuery("class"))
    second = retrieval.reindex(project)
    after = index.search(SearchQuery("class"))

    assert first == second
    assert first.chunks == 3
    assert {hit.metadata["symbol"] for hit in before} == {"C", "C.a", "C.b"}
    assert len({hit.chunk_id for hit in before}) == 3
    assert all(hit.metadata["start_line"] == hit.metadata["end_line"] == 1 for hit in before)
    assert before == after


def test_reindex_tracks_rename_and_deletion(project):
    source = project / "service.py"
    source.write_text("def calculate_total():\n    return 42\n")
    retrieval.reindex(project)
    index = retrieval.open_index(project)
    assert [hit.doc_id for hit in index.search(SearchQuery("calculate_total"))] == ["service.py"]

    renamed = project / "renamed.py"
    source.rename(renamed)
    retrieval.reindex(project)
    assert [hit.doc_id for hit in index.search(SearchQuery("calculate_total"))] == ["renamed.py"]

    renamed.unlink()
    report = retrieval.reindex(project)
    assert report.files == report.chunks == 0
    assert index.search(SearchQuery("calculate_total")) == []


def test_reindex_unchanged_project_has_stable_snapshot_without_duplicates(project):
    (project / "service.py").write_text("def calculate_total():\n    return 42\n")
    (project / "README.md").write_text("# calculate_total\nDocumentation.\n")
    first = retrieval.reindex(project)
    second = retrieval.reindex(project)
    hits = retrieval.open_index(project).search(SearchQuery("calculate_total"))

    assert first == second
    assert len(hits) == len({hit.chunk_id for hit in hits}) == 2


def test_chunking_failure_preserves_previous_snapshot(project, monkeypatch):
    (project / "service.py").write_text("def calculate_total():\n    return 42\n")
    before = retrieval.reindex(project)
    index = retrieval.open_index(project)
    previous = index.search(SearchQuery("calculate_total"))
    (project / "README.md").write_text("# Changed\nNew content.\n")
    (project / "service.py").write_text("def changed_function():\n    return 0\n")
    original = retrieval.chunk_file
    visited = []

    def fail_later(source):
        visited.append(source.path)
        if len(visited) == 2:
            raise RuntimeError("chunking failed")
        return original(source)

    monkeypatch.setattr(retrieval, "chunk_file", fail_later)
    with pytest.raises(RuntimeError, match="chunking failed"):
        retrieval.reindex(project)

    assert len(visited) == 2
    assert index.snapshot_id() == before.snapshot_id
    assert index.search(SearchQuery("calculate_total")) == previous
    assert index.search(SearchQuery("changed_function")) == []


def test_reindex_excludes_test_files(project):
    (project / "tests").mkdir()
    (project / "tests" / "test_x.py").write_text('secretword = "hiddenword"\n')
    (project / "service.py").write_text('visibleword = "publicword"\n')
    report = retrieval.reindex(project)
    index = retrieval.open_index(project)

    assert report.files == 1
    assert index.search(SearchQuery("hiddenword")) == []
    assert index.search(SearchQuery("publicword"))


def test_projects_have_separate_indexes(project):
    other = project.parent / "other"
    other.mkdir()
    (project / "README.md").write_text("# firstprojectword\n")
    (other / "README.md").write_text("# secondprojectword\n")
    retrieval.reindex(project)
    retrieval.reindex(other)
    first = retrieval.open_index(project)
    second = retrieval.open_index(other)

    assert retrieval.index_path(project) != retrieval.index_path(other)
    assert first.search(SearchQuery("firstprojectword"))
    assert first.search(SearchQuery("secondprojectword")) == []
    assert second.search(SearchQuery("secondprojectword"))
    assert second.search(SearchQuery("firstprojectword")) == []


def test_index_path_uses_canonical_project_outside_project(project, monkeypatch):
    monkeypatch.chdir(project.parent)
    digest = hashlib.sha256(str(project.resolve()).encode("utf-8")).hexdigest()[:16]
    expected = project.parent / "runs" / "retrieval" / digest / "index.sqlite"

    assert retrieval.index_path(project) == expected
    assert not expected.is_relative_to(project)
    relative = Path(project.name)
    assert retrieval.index_path(relative) == expected
    index = retrieval.open_index(relative)
    assert index.db_path == expected
    assert index.project == str(project.resolve())


@pytest.mark.parametrize("path,text,kind,symbol", [
    ("source.py", "def calculate():\n    return 42\n", "function", "calculate"),
    ("README.md", "# Storage\nDurability.\n", "section", "Storage"),
    ("source.kt", "fun calculate() = 42\n", "function", "calculate"),
    ("source.kts", "println(1)\n", "module", ""),
])
def test_chunk_file_dispatches_supported_types(path, text, kind, symbol):
    source = SourceFile(path, text, "file-sha")
    chunks = retrieval.chunk_file(source)

    assert len(chunks) == 1
    assert chunks[0].kind == kind
    assert chunks[0].symbol == symbol
    assert chunks[0].path == path
    assert chunks[0].file_sha == source.file_sha


@pytest.mark.parametrize("path", ["README.txt"])
def test_chunk_file_skips_unsupported_types(path):
    assert retrieval.chunk_file(SourceFile(path, "literal text", "sha")) == []


def test_empty_project_has_a_persisted_empty_snapshot(project):
    report = retrieval.reindex(project)
    index = retrieval.open_index(project)

    assert report.files == report.chunks == 0
    assert report.snapshot_id == index.snapshot_id()
    assert report.snapshot_id
    assert index.search(SearchQuery("anything")) == []
