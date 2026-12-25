"""Retrieval CLI indexes without launching roles or project code."""

import json
from unittest.mock import Mock

import pytest
from fake_embedding import FakeEmbedder

from application.agent import AgentError
from domain.retrieval import RetrievalError
from infrastructure.retrieval import commands
from infrastructure.retrieval.project import index_path
from orchestrator import __main__ as cli


@pytest.fixture
def project(tmp_path, monkeypatch):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "README.md").write_text("# Storage\nPersistent notes\n")
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    return folder


def test_index_json_and_unchanged_vector_reuse(project, capsys):
    embedder = FakeEmbedder({})
    assert commands.main(["index", str(project)], embedder) == 0
    first = json.loads(capsys.readouterr().out)
    assert first == {"status": "indexed", "files": 1, "chunks": 1,
                     "embedded": 1, "snapshot_id": first["snapshot_id"]}
    assert isinstance(first["snapshot_id"], str) and first["snapshot_id"]
    assert index_path(project).is_file()
    assert commands.main(["index", str(project)], embedder) == 0
    second = json.loads(capsys.readouterr().out)
    assert second == {**first, "embedded": 0}


@pytest.mark.parametrize("args", [[], ["index"], ["x", "y"], ["index", "a", "b"]])
def test_invalid_arguments(args, capsys):
    assert commands.main(args, FakeEmbedder({})) == 2
    assert capsys.readouterr() == ("", commands.USAGE + "\n")


@pytest.mark.parametrize("name", ["missing", "README.md"])
def test_non_directory_has_no_index(project, name, capsys):
    target = project / name
    assert commands.main(["index", str(target)], FakeEmbedder({})) == 2
    assert capsys.readouterr() == ("", "not a directory\n")
    assert not index_path(target).exists()


@pytest.mark.parametrize("code", ["embedding_unavailable", "embedding_invalid", "index_busy"])
def test_retrieval_failure_is_safe(project, capsys, monkeypatch, code):
    monkeypatch.setattr(commands, "reindex", Mock(side_effect=RetrievalError(code)))
    assert commands.main(["index", str(project)], FakeEmbedder({})) == 2
    assert capsys.readouterr() == ("", f"retrieval failed: {code}\n")


def test_embedding_outage(project, capsys):
    embedder = FakeEmbedder({})
    embedder.embed_documents = Mock(side_effect=RetrievalError("embedding_unavailable"))
    assert commands.main(["index", str(project)], embedder) == 2
    assert capsys.readouterr() == ("", "retrieval failed: embedding_unavailable\n")


def test_policy_failure_precedes_index_and_embedder(project, monkeypatch, capsys):
    policy = Mock(side_effect=AgentError("policy refused"))
    index = Mock()
    constructor = Mock()
    monkeypatch.setattr(commands.llm_config, "load_policy", policy)
    monkeypatch.setattr(commands, "reindex", index)
    monkeypatch.setattr(commands, "OllamaEmbedder", constructor)
    assert commands.main(["index", str(project)]) == 2
    assert capsys.readouterr() == ("", "policy refused\n")
    policy.assert_called_once_with(project)
    index.assert_not_called()
    constructor.assert_not_called()
    assert not index_path(project).exists()


def test_default_embedder_and_policy_before_index(project, monkeypatch, capsys):
    events = []
    embedder = FakeEmbedder({})
    constructor = Mock(return_value=embedder)
    monkeypatch.setattr(commands.llm_config, "load_policy", lambda path: events.append(path))
    monkeypatch.setattr(commands, "OllamaEmbedder", constructor)
    original = commands.reindex

    def reindex(path, selected):
        assert events == [project]
        assert selected is embedder
        return original(path, selected)

    monkeypatch.setattr(commands, "reindex", reindex)
    assert commands.main(["index", str(project)]) == 0
    assert json.loads(capsys.readouterr().out)["embedded"] == 1
    constructor.assert_called_once_with()


def test_retrieval_dispatch_precedes_factory_options(monkeypatch, capsys):
    monkeypatch.setattr(cli, "split_options", Mock(side_effect=AssertionError("factory options")))
    assert cli.main(["retrieval"]) == 2
    assert capsys.readouterr() == ("", commands.USAGE + "\n")


def test_system_argv_dispatch(monkeypatch):
    dispatch = Mock(return_value=7)
    monkeypatch.setattr(commands, "main", dispatch)
    monkeypatch.setattr(cli.sys, "argv", ["orchestrator", "retrieval", "index", "project"])
    assert cli.main() == 7
    dispatch.assert_called_once_with(["index", "project"])


def test_index_json_is_indented(project, capsys):
    assert commands.main(["index", str(project)], FakeEmbedder({})) == 0
    out = capsys.readouterr().out
    report = json.loads(out)
    assert report["status"] == "indexed" and report["files"] == 1
    assert out == json.dumps(report, indent=2) + "\n"
    assert out.startswith('{\n  "status": "indexed",\n')
