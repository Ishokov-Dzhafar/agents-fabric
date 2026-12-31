"""EC-02, EC-16: `/retrieval` in the console runs `index`, `search` and `explain` on the project
chosen with `/projects`, through the checks of `python -m orchestrator retrieval`.

The console is entered through `codefab_main`; the embedding service and the Reviewer are fakes.
"""
import json
import sys
from types import SimpleNamespace

import pytest
from fake_agent import FakeAgent
from fake_embedding import FakeEmbedder
from prompt_toolkit import PromptSession
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from test_codefab_history import project_dir, saved_checkpoints, started
from test_retrieval_explain_cli import BEFORE, DIFF, record_ports, reply

from application.run_history import list_threads
from infrastructure import bootstrap
from infrastructure.retrieval import commands
from infrastructure.retrieval.project import index_path
from orchestrator.__main__ import codefab_main

SELECT = ("/projects", "/projects 2")  # the first project after "All projects"


@pytest.fixture(autouse=True)
def fakes(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setattr(commands, "OllamaEmbedder", lambda: FakeEmbedder({}))


@pytest.fixture
def project(tmp_path, capsys):
    """A project with one saved run, so `/projects` lists it."""
    folder = project_dir(tmp_path / "one")
    (folder / "README.md").write_text("# Storage\nPersistent notes\n")
    (folder / "a.py").write_text(BEFORE)
    started(capsys, folder)
    return folder


@pytest.fixture
def diff(tmp_path):
    source = tmp_path / "my change.diff"  # typed in quotes
    source.write_text(DIFF)
    return source


def indexed(capsys, project):
    assert commands.main(["index", str(project)]) == 0
    capsys.readouterr()


def console(capsys, monkeypatch, *lines):
    """Type the lines into one console. What each line printed, errors included."""
    pending, outputs, typed = [*lines, "/quit"], [], []

    def collect():
        captured = capsys.readouterr()
        return captured.out + captured.err

    def prompt(session, *args, **kwargs):
        if typed:
            outputs.append(collect())
        else:
            collect()
        typed.append(pending.pop(0))
        return typed[-1]

    with monkeypatch.context() as patch, create_pipe_input() as pipe, create_app_session(
            input=pipe, output=DummyOutput()):
        patch.setattr(PromptSession, "prompt", prompt)
        patch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
        patch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
        assert codefab_main([]) == 0
    assert not pending, "the console closed before the last line"
    return outputs


def printed_json(output):
    assert "{" in output, output
    return json.loads(output[output.index("{"):output.rindex("}") + 1])


def runs():
    """What a retrieval command must leave as it was: checkpoints and `updated_at` included."""
    return saved_checkpoints(), list_threads(bootstrap.saved_states())


def test_search_shows_the_chunks_and_leaves_the_runs_as_they_were(project, diff, capsys,
                                                                  monkeypatch):
    indexed(capsys, project)
    before = runs()

    *_, shown = console(capsys, monkeypatch, *SELECT, f'/retrieval search --diff "{diff}"')

    found = printed_json(shown)
    assert found["status"] == "ok"
    assert "a.py" in [chunk["path"] for chunk in found["chunks"]]
    assert runs() == before


def test_index_indexes_the_chosen_project_only(project, tmp_path, capsys, monkeypatch):
    other = project_dir(tmp_path / "two")
    (other / "README.md").write_text("# Other\n")
    started(capsys, other)
    before = runs()

    *_, shown = console(capsys, monkeypatch, "/projects", "/projects 3", "/retrieval index")

    assert printed_json(shown)["status"] == "indexed"
    assert index_path(other).is_file()
    assert not index_path(project).exists()
    assert runs() == before


def test_explain_asks_the_reviewer_and_shows_the_cited_answer(project, diff, capsys,
                                                              monkeypatch):
    indexed(capsys, project)
    assert commands.main(["search", str(project), "--diff", str(diff)]) == 0
    chunk = printed_json(capsys.readouterr().out)["chunks"][0]["chunk_id"]
    agent = FakeAgent(output=reply([chunk]))
    record_ports(monkeypatch, agent)
    before = runs()

    *_, shown = console(capsys, monkeypatch, *SELECT, f'/retrieval explain --diff "{diff}"')

    answer = printed_json(shown)
    assert answer["status"] == "ok"
    assert [source["chunk_id"] for source in answer["sources"]] == [chunk]
    assert [(role, stage) for role, stage, _ in agent.calls] == [("reviewer", "explain")]
    assert runs() == before


def test_explain_with_a_provider_the_project_forbids_calls_no_agent(project, diff, capsys,
                                                                    monkeypatch):
    indexed(capsys, project)
    (project / "pyproject.toml").write_text('[tool.factory.llm]\nproviders = ["claude"]\n')
    agent = FakeAgent()
    record_ports(monkeypatch, agent)

    *_, refused, help_text = console(
        capsys, monkeypatch, *SELECT,
        f'/retrieval explain --diff "{diff}" --provider codex', "/help")

    assert "codex" in refused and "unavailable" not in refused, refused
    assert agent.calls == []
    assert "/quit" in help_text


def test_a_missing_file_and_wrong_forms_return_to_the_console(project, tmp_path, capsys,
                                                              monkeypatch):
    indexed(capsys, project)
    before = runs()

    *_, missing, unknown, quote, extra, help_text = console(
        capsys, monkeypatch, *SELECT, f"/retrieval search --error {tmp_path / 'absent'}",
        "/retrieval drop", '/retrieval search --diff "unclosed', "/retrieval index elsewhere",
        "/help")

    assert "bad input file" in missing, missing
    for output in (unknown, quote, extra):
        assert "/retrieval index" in output and "/retrieval search" in output, output
    assert "/quit" in help_text
    assert runs() == before


def test_ctrl_c_during_retrieval_returns_to_the_console(project, capsys, monkeypatch):
    class Interrupted(FakeEmbedder):
        def embed_documents(self, texts):
            raise KeyboardInterrupt

    monkeypatch.setattr(commands, "OllamaEmbedder", lambda: Interrupted({}))
    before = runs()

    *_, stopped, help_text = console(capsys, monkeypatch, *SELECT, "/retrieval index", "/help")

    assert "Interrupted" in stopped, stopped
    assert "/quit" in help_text
    assert runs() == before


def test_without_a_chosen_project_nothing_runs(project, capsys, monkeypatch):
    [shown] = console(capsys, monkeypatch, "/retrieval index")

    assert "/projects" in shown, shown
    assert not index_path(project).exists()


def test_retrieval_without_arguments_offers_the_three_operations(capsys, monkeypatch):
    [shown] = console(capsys, monkeypatch, "/retrieval")

    for operation in ("index", "search", "explain"):
        assert f"/retrieval {operation}" in shown, shown
