"""EC-08, EC-12: `/model` and `/effort` show which choices of the selected thread are verified,
and why the others are not. Both only read.

The console is entered through `codefab_main`. The catalog is a fake factory model file and a
fake pinned Codex catalog; the admission is fake qualification records and a fake client version.

Every choice is one line that names it and says `available` or `unavailable: <reason>`.
"""
import hashlib
import json
import re
from datetime import UTC, datetime

import pytest
from test_codefab_history import project_dir, saved_checkpoints, started
from test_codefab_retrieval import console

from application.agent import RoleSettings, RunProfile
from infrastructure import bootstrap, interactive
from infrastructure.llm import codex, qualification

SELECT = ("/threads", "/status 1")
VERSION = "1.0"
ROLES = ("po", "qa", "developer", "reviewer")  # an effort is chosen for all of a full workflow


@pytest.fixture(autouse=True)
def fakes(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, **kwargs: VERSION)


@pytest.fixture
def project(tmp_path, capsys):
    """A project with one saved run of the claude CLI."""
    folder = project_dir(tmp_path / "one")
    started(capsys, folder)
    return folder


def factory(factory_models, claude=(), codex_models=()):
    """Write the factory's lists of allowed CLI models."""
    text = ""
    for client, names in (("claude", claude), ("codex", codex_models)):
        if names:
            listed = ", ".join(f'"{name}"' for name in names)
            text += f"[{client}.{client}]\nallowed = [{listed}]\n"
    factory_models.write_text(text)


def pinned(tmp_path, monkeypatch, **levels):
    """The pinned Codex catalog: the effort levels each model's metadata declares."""
    folder = tmp_path / "catalog"
    folder.mkdir()
    digests = {}
    for slug, efforts in levels.items():
        raw = json.dumps({"slug": slug, "supported_reasoning_levels":
                          [{"effort": effort} for effort in efforts]}).encode()
        (folder / f"{slug}.json").write_bytes(raw)
        digests[slug] = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(codex, "CATALOG_DIR", folder)
    monkeypatch.setattr(codex, "CATALOGS", digests)


def qualify(client, model, effort=None, passed=True):
    """Record the self-test and the evals of a CLI model, with an effort if one is given."""
    roles = {role: RoleSettings(model, effort) for role in ROLES} if effort else {}
    profile = RunProfile(client, client, "e2-v1", None, roles)
    for kind in ("self_test", "evals"):
        qualification.record_result(bootstrap.qualification_store(), profile, kind, passed,
                                    datetime.now(UTC), model=model, version=VERSION)


def choice(output, name):
    """The only line of the choice: (selectable, the rest of the line in lower case)."""
    lines = [line for line in output.splitlines()
             if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", line)]
    assert len(lines) == 1, f"expected one line for {name}; output:\n{output}"
    line = lines[0].lower()
    assert re.search(r"\b(un)?available\b", line), line
    return re.search(r"\bunavailable\b", line) is None, line


def refused(output, name, reason):
    selectable, line = choice(output, name)
    assert not selectable and reason in line, line


def offered(output, name):
    selectable, line = choice(output, name)
    assert selectable, line


def test_model_shows_the_qualified_model_and_why_the_others_are_refused(
        project, factory_models, tmp_path, monkeypatch, capsys):
    factory(factory_models, claude=["claude-good", "claude-new"], codex_models=["codex-unpinned"])
    pinned(tmp_path, monkeypatch)
    qualify("claude", "claude-good")
    qualify("codex", "codex-unpinned")
    before = saved_checkpoints()

    *_, shown = console(capsys, monkeypatch, *SELECT, "/model")

    offered(shown, "claude-good")
    refused(shown, "claude-new", "qualif")
    refused(shown, "codex-unpinned", "catalog")
    assert saved_checkpoints() == before


def test_model_refuses_a_provider_the_project_policy_forbids(
        project, factory_models, tmp_path, monkeypatch, capsys):
    factory(factory_models, claude=["claude-good"], codex_models=["codex-a"])
    pinned(tmp_path, monkeypatch, **{"codex-a": ["high"]})
    qualify("claude", "claude-good")
    qualify("codex", "codex-a")
    (project / "pyproject.toml").write_text('[tool.factory.llm]\nproviders = ["claude"]\n')

    *_, shown = console(capsys, monkeypatch, *SELECT, "/model")

    offered(shown, "claude-good")
    refused(shown, "codex-a", "policy")


def test_model_does_not_offer_a_reviewer_only_client_for_the_workflow(
        project, factory_models, monkeypatch, capsys):
    factory(factory_models, claude=["claude-good"])
    qualify("claude", "claude-good")
    (project / "pyproject.toml").write_text(
        '[tool.factory.llm]\nproviders = ["claude"]\n'
        '[tool.factory.llm.models.claude.api]\nreviewer = "api-model"\n')
    api = RunProfile("claude", "api", "e2-v1", None, {"reviewer": RoleSettings("api-model")})
    for kind in ("self_test", "evals"):  # qualified as a Reviewer, which is not enough
        qualification.record_result(bootstrap.qualification_store(), api, kind, True,
                                    datetime.now(UTC))

    *_, shown = console(capsys, monkeypatch, *SELECT, "/model")

    refused(shown, "api-model", "reviewer")


def test_model_reads_the_admission_again_after_it_is_revoked(
        project, factory_models, monkeypatch, capsys):
    factory(factory_models, claude=["claude-good"])
    qualify("claude", "claude-good")
    *_, shown = console(capsys, monkeypatch, *SELECT, "/model")
    offered(shown, "claude-good")

    qualify("claude", "claude-good", passed=False)
    *_, shown = console(capsys, monkeypatch, *SELECT, "/model")

    refused(shown, "claude-good", "qualif")


def test_effort_offers_only_verified_levels_and_checks_them_again_for_another_model(
        project, factory_models, tmp_path, monkeypatch, capsys):
    factory(factory_models, codex_models=["codex-a", "codex-b"])
    pinned(tmp_path, monkeypatch, **{"codex-a": ["low", "high"], "codex-b": ["high"]})
    qualify("codex", "codex-a", effort="high")  # a record of one effort covers only that one
    (project / "pyproject.toml").write_text(  # without it the policy allows only claude
        '[tool.factory.llm]\nproviders = ["claude", "codex"]\n')
    before = saved_checkpoints()

    *_, first, second = console(capsys, monkeypatch, *SELECT,
                                "/effort codex-a", "/effort codex-b")

    offered(first, "high")
    refused(first, "low", "qualif")  # declared by the metadata, never qualified
    assert not re.search(r"\bmedium\b", first), first  # not declared: nothing is assumed
    refused(second, "high", "qualif")
    assert not re.search(r"\blow\b", second), second  # the levels of the other model are gone
    assert saved_checkpoints() == before


def test_effort_the_client_runs_is_available_from_a_record_of_the_model_alone(
        project, factory_models, tmp_path, monkeypatch, capsys):
    factory(factory_models, codex_models=["codex-a"])
    pinned(tmp_path, monkeypatch, **{"codex-a": ["low", "medium"]})
    qualify("codex", "codex-a")  # no roles in the record: it covers every effort
    (project / "pyproject.toml").write_text('[tool.factory.llm]\nproviders = ["codex"]\n')

    *_, shown = console(capsys, monkeypatch, *SELECT, "/effort codex-a")

    offered(shown, "medium")
    offered(shown, "low")


def test_effort_offers_every_claude_level_from_a_record_of_the_model_alone(
        project, factory_models, monkeypatch, capsys):
    factory(factory_models, claude=["claude-good", "claude-new"])
    qualify("claude", "claude-good")

    *_, good, new = console(capsys, monkeypatch, *SELECT,
                            "/effort claude-good", "/effort claude-new")

    for level in ("low", "medium", "high", "xhigh", "max"):
        offered(good, level)
        refused(new, level, "qualif")
    assert not re.search(r"\bultra\b", good), good


def test_effort_is_blocked_when_the_support_of_the_model_is_unknown(
        project, factory_models, tmp_path, monkeypatch, capsys):
    factory(factory_models, codex_models=["codex-unpinned"])
    pinned(tmp_path, monkeypatch)
    qualify("codex", "codex-unpinned")

    *_, shown = console(capsys, monkeypatch, *SELECT, "/effort codex-unpinned")

    assert "no effort can be chosen" in shown.lower(), shown
    assert not re.search(r"\bavailable\b", shown.lower()), shown


def test_effort_refuses_ultra_even_with_a_qualification_record(
        project, factory_models, tmp_path, monkeypatch, capsys):
    factory(factory_models, codex_models=["codex-a"])
    pinned(tmp_path, monkeypatch, **{"codex-a": ["ultra"]})
    qualify("codex", "codex-a", effort="ultra")
    (project / "pyproject.toml").write_text('[tool.factory.llm]\nproviders = ["codex"]\n')

    *_, shown = console(capsys, monkeypatch, *SELECT, "/effort codex-a")

    refused(shown, "ultra", "delegation")


def test_bare_effort_lists_the_levels_of_the_saved_model_of_the_thread(
        project, factory_models, monkeypatch, capsys):
    factory(factory_models, claude=["claude-good"])
    qualify("claude", "claude-good")
    [thread] = bootstrap.saved_states()
    saved = {role: RoleSettings("claude-good") for role in ROLES}
    bootstrap.save_profile(thread, RunProfile("claude", "claude", "e2-v1", None, saved).to_dict())
    before = saved_checkpoints()

    *_, shown = console(capsys, monkeypatch, *SELECT, "/effort")

    assert "unknown" not in shown.lower(), shown
    assert "claude-good" in shown, shown
    for level in ("low", "medium", "high", "xhigh", "max"):
        offered(shown, level)
    assert saved_checkpoints() == before


def test_bare_effort_without_a_selected_thread_says_how_to_select_one(monkeypatch, capsys):
    [shown] = console(capsys, monkeypatch, "/effort")

    assert shown.strip() == interactive.NO_SELECTION
