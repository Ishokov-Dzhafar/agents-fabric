"""`retrieval search` takes `--doc-type` and `--component` after the input file."""

import json

import pytest
from fake_embedding import FakeEmbedder
from test_retrieval_search_cli import BEFORE, DIFF

from infrastructure.retrieval import commands
from infrastructure.retrieval.project import index_path


@pytest.fixture
def project(tmp_path, monkeypatch):
    folder = tmp_path / "project"
    (folder / "pkg").mkdir(parents=True)
    (folder / "README.md").write_text("# Storage\nPersistent notes\n")
    (folder / "a.py").write_text(BEFORE)
    (folder / "pkg" / "m.py").write_text("def helper(): pass\n")
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    return folder


@pytest.fixture
def diff_file(tmp_path):
    source = tmp_path / "change.diff"
    source.write_text(DIFF)
    return source


@pytest.fixture
def search(project, diff_file, capsys):
    assert commands.main(["index", str(project)], FakeEmbedder({})) == 0
    capsys.readouterr()

    def run(*options):
        args = ["search", str(project), "--diff", str(diff_file), *options]
        assert commands.main(args, FakeEmbedder({})) == 0
        return json.loads(capsys.readouterr().out)

    return run


def paths(payload):
    assert payload["status"] == "ok"
    return {chunk["path"] for chunk in payload["chunks"]}


def test_search_without_options_returns_every_file(search):
    assert paths(search()) == {"README.md", "a.py", "pkg/m.py"}


def test_doc_type_option_filters_and_repeats(search):
    assert paths(search("--doc-type", "doc")) == {"README.md"}
    assert paths(search("--doc-type", "code")) == {"a.py", "pkg/m.py"}
    assert paths(search("--doc-type", "code", "--doc-type", "doc")) == {
        "README.md", "a.py", "pkg/m.py"}


def test_component_option_filters(search):
    assert paths(search("--component", "pkg")) == {"pkg/m.py"}
    assert search("--component", "pkg", "--doc-type", "doc") == {
        "status": "no_evidence", "chunks": []}


def test_options_before_the_input_file_are_rejected(project, diff_file, capsys):
    args = ["search", str(project), "--doc-type", "doc", "--diff", str(diff_file)]
    assert commands.main(args, FakeEmbedder({})) == 2
    assert capsys.readouterr() == ("", commands.USAGE + "\n")


@pytest.fixture
def rejected(project, diff_file, capsys, monkeypatch):
    """Runs a search on a project with no index; nothing may be indexed."""
    def forbidden(*args, **kwargs):
        raise AssertionError("reindex must not be called")

    monkeypatch.setattr(commands, "reindex", forbidden)

    def run(*options):
        args = ["search", str(project), "--diff", str(diff_file), *options]
        assert commands.main(args, FakeEmbedder({})) == 2
        assert not index_path(project).exists()
        return capsys.readouterr()

    return run


@pytest.mark.parametrize("options", [("--doc-type", "pdf"), ("--component", "a/b")])
def test_bad_filter_value(rejected, options):
    assert rejected(*options) == ("", "bad filter\n")


@pytest.mark.parametrize("options", [
    ("--doc-type",), ("--component",), ("--component", "x", "--component", "y"),
    ("--unknown", "1"),
])
def test_bad_filter_arguments(rejected, options):
    assert rejected(*options) == ("", commands.USAGE + "\n")


def test_usage_lists_the_filter_options():
    assert "[--doc-type code|doc|adr]... [--component <folder>]" in commands.USAGE
