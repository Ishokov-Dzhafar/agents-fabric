"""UT-14 Stage C: the admission of a CLI model before a run (bootstrap).

Design these tests pin (human-approved 2026-12-13):

- `cli_version(client, run=process.run)` runs `[client, "--version"]` as an argument list and
  returns the stripped stdout; a failure or empty output is a policy AgentError (fail closed).
- `check_cli_admission(policy, profile, env, now=None, store=None, version=None, catalog=None)`
  does nothing unless the policy declares a CLI list for the profile's (provider, client).
  Otherwise it admits `env["FACTORY_MODEL"]` at the client version through the qualification
  record, or raises a policy AgentError that never names the requested model, lists up to 5
  qualified models of the list (never the requested one) or says none is qualified, and for
  codex only adds "not in the client's catalog" when `catalog()` is given and lacks the model.
  It never changes FACTORY_MODEL or the profile. A model in the catalog is not admitted by that.
- `codex_catalog(run=process.run)` runs `codex debug models --bundled`, parses its JSON
  ({"models": [{"slug": ...}]}) into a set of slugs, and returns None on any error.
- `start` and `resume` call it after `check_run`: a refusal exits 2 before any run file.
"""
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_cli_model_policy import PINNED, declared, factory, listed_project, policy_of, project
from test_orchestrator_cli import (  # noqa: F401
    FakePorts,
    call,
    chosen,
    paused,
    refused_start,
    saved_values,
)

from application.agent import AgentError, ErrorCategory, RunProfile
from infrastructure import bootstrap
from infrastructure.llm import qualification
from orchestrator.__main__ import main

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
CLAUDE = RunProfile("claude", "claude", "e2-v1")
CODEX = RunProfile("codex", "codex", "e2-v1")
V = "2.0.0"
REQUESTED = "requested-private-model"
ALLOWED = [f"claude-fake-{n}" for n in range(1, 9)]


def qualify(store, profile, model, version=V):
    for kind in ("self_test", "evals"):
        qualification.record_result(store, profile, kind, True, NOW, model=model, version=version)


def admission(tmp_path, env, profile=CLAUDE, allowed=ALLOWED, version=V, catalog=None):
    provider = profile.provider
    policy = policy_of(tmp_path, declared(allowed, provider, provider))
    return bootstrap.check_cli_admission(policy, profile, env, now=NOW, store=tmp_path / "q",
                                         version=version, catalog=catalog)


def refusal(tmp_path, env, **kwargs):
    with pytest.raises(AgentError) as caught:
        admission(tmp_path, env, **kwargs)
    assert caught.value.category is ErrorCategory.POLICY
    message = str(caught.value)
    assert env["FACTORY_MODEL"] not in message
    return message


# ---- cli_version -------------------------------------------------------------------------------

def test_cli_version_runs_the_client_with_an_argument_list_and_strips_the_output():
    seen = []

    def run(cmd, **kwargs):
        seen.append(cmd)
        return SimpleNamespace(stdout=" 2.0.1 (Claude Code)\n", returncode=0)

    assert bootstrap.cli_version("claude", run=run) == "2.0.1 (Claude Code)"
    assert seen == [["claude", "--version"]]


@pytest.mark.parametrize("stdout", ["", "  \n"])
def test_cli_version_fails_closed_on_empty_output(stdout):
    with pytest.raises(AgentError) as caught:
        bootstrap.cli_version("claude", run=lambda cmd, **kw: SimpleNamespace(stdout=stdout))
    assert caught.value.category is ErrorCategory.POLICY


@pytest.mark.parametrize("error", [OSError("no such file"),
                                   subprocess.CalledProcessError(1, "claude"),
                                   subprocess.TimeoutExpired("claude", 1)])
def test_cli_version_fails_closed_when_the_client_fails(error):
    def run(cmd, **kwargs):
        raise error

    with pytest.raises(AgentError) as caught:
        bootstrap.cli_version("claude", run=run)
    assert caught.value.category is ErrorCategory.POLICY


# ---- check_cli_admission -----------------------------------------------------------------------

def test_without_a_declared_list_it_is_refused_and_never_asks_for_the_version(
        tmp_path, monkeypatch):
    def boom(client, **kwargs):
        raise AssertionError("the version must not be probed")

    monkeypatch.setattr(bootstrap, "cli_version", boom)
    policy = policy_of(tmp_path, "")
    for env in ({}, {"FACTORY_MODEL": REQUESTED}):
        with pytest.raises(AgentError) as caught:
            bootstrap.check_cli_admission(policy, CLAUDE, env, now=NOW, store=tmp_path / "q")
        assert caught.value.category is ErrorCategory.POLICY
        assert REQUESTED not in str(caught.value)


def test_a_list_for_another_provider_does_not_make_this_one_pass(tmp_path):
    policy = policy_of(tmp_path)  # claude list only

    with pytest.raises(AgentError) as caught:
        bootstrap.check_cli_admission(policy, CODEX, {"FACTORY_MODEL": REQUESTED},
                                      now=NOW, store=tmp_path / "q", version=V)
    assert caught.value.category is ErrorCategory.POLICY and REQUESTED not in str(caught.value)


def test_a_qualified_model_at_this_version_is_admitted(tmp_path):
    qualify(tmp_path / "q", CLAUDE, "claude-fake-2")
    env = {"FACTORY_MODEL": "claude-fake-2"}

    assert admission(tmp_path, env) is None
    assert env == {"FACTORY_MODEL": "claude-fake-2"}


def test_the_version_is_probed_when_not_given(tmp_path, monkeypatch):
    qualify(tmp_path / "q", CLAUDE, "claude-fake-2", version="7.7.7")
    seen = []

    def probe(client, **kwargs):
        seen.append(client)
        return "7.7.7"

    monkeypatch.setattr(bootstrap, "cli_version", probe)
    policy = policy_of(tmp_path, declared(ALLOWED))

    assert bootstrap.check_cli_admission(policy, CLAUDE, {"FACTORY_MODEL": "claude-fake-2"},
                                         now=NOW, store=tmp_path / "q") is None
    assert seen == ["claude"]


def test_another_version_is_refused(tmp_path):
    qualify(tmp_path / "q", CLAUDE, "claude-fake-2", version="1.0.0")

    refusal(tmp_path, {"FACTORY_MODEL": "claude-fake-2"})


def test_an_unqualified_model_is_refused_and_the_message_says_none_is_qualified(tmp_path):
    message = refusal(tmp_path, {"FACTORY_MODEL": "claude-fake-2"})

    assert "none" in message.lower()
    assert not any(name in message for name in ALLOWED)


def test_the_message_lists_the_qualified_models_without_the_requested_one(tmp_path):
    for name in ("claude-fake-3", "claude-fake-1"):
        qualify(tmp_path / "q", CLAUDE, name)

    message = refusal(tmp_path, {"FACTORY_MODEL": "claude-fake-2"})

    assert "claude-fake-1, claude-fake-3" in message
    assert "claude-fake-2" not in message and "none" not in message.lower()


def test_the_message_lists_at_most_five_of_seven_qualified_models(tmp_path):
    for name in ALLOWED[:7]:
        qualify(tmp_path / "q", CLAUDE, name)

    message = refusal(tmp_path, {"FACTORY_MODEL": "claude-fake-8"})

    assert ", ".join(ALLOWED[:5]) in message
    assert ALLOWED[5] not in message and ALLOWED[6] not in message


def test_the_requested_model_is_never_listed_among_five(tmp_path):
    for name in ALLOWED[:7]:
        qualify(tmp_path / "q", CLAUDE, name)
    # the requested model is allowed, but qualified at another version only
    qualify(tmp_path / "q", CLAUDE, "claude-fake-8", version="0.1")

    message = refusal(tmp_path, {"FACTORY_MODEL": "claude-fake-8"})

    assert "claude-fake-8" not in message


def test_the_profile_and_the_environment_are_never_changed_on_refusal(tmp_path):
    qualify(tmp_path / "q", CLAUDE, "claude-fake-1")
    env = {"FACTORY_MODEL": "claude-fake-2"}
    profile = RunProfile("claude", "claude", "e2-v1")

    with pytest.raises(AgentError):
        admission(tmp_path, env, profile=profile)

    assert env == {"FACTORY_MODEL": "claude-fake-2"} and profile == CLAUDE


def test_a_model_outside_the_list_is_still_refused_by_the_list_check(tmp_path):
    qualify(tmp_path / "q", CLAUDE, REQUESTED)

    refusal(tmp_path, {"FACTORY_MODEL": REQUESTED})


# ---- the codex catalog hint --------------------------------------------------------------------

HINT = "not in the client's catalog"
CODEX_ALLOWED = ["codex-fake-1", "codex-fake-2"]


def codex_refusal(tmp_path, catalog, model="codex-fake-2"):
    return refusal(tmp_path, {"FACTORY_MODEL": model}, profile=CODEX, allowed=CODEX_ALLOWED,
                   catalog=catalog)


def test_codex_adds_the_hint_when_the_model_is_missing_from_the_catalog(tmp_path):
    message = codex_refusal(tmp_path, lambda: {"codex-fake-1"})

    assert HINT in message


@pytest.mark.parametrize("catalog", [lambda: {"codex-fake-2", "other"}, lambda: None,
                                     lambda: (_ for _ in ()).throw(RuntimeError("boom")), None])
def test_codex_adds_no_hint_when_the_model_is_in_the_catalog_or_the_catalog_is_unknown(
        tmp_path, catalog):
    assert HINT not in codex_refusal(tmp_path, catalog)


def test_a_model_in_the_catalog_is_still_refused_when_unqualified(tmp_path):
    assert HINT not in codex_refusal(tmp_path, lambda: {"codex-fake-2"})


def test_a_qualified_codex_model_is_admitted_without_asking_the_catalog(tmp_path):
    qualify(tmp_path / "q", CODEX, "codex-fake-2")

    def boom():
        raise AssertionError("not needed")

    assert admission(tmp_path, {"FACTORY_MODEL": "codex-fake-2"}, profile=CODEX,
                     allowed=CODEX_ALLOWED, catalog=boom) is None


def test_claude_never_gets_the_catalog_hint(tmp_path):
    message = refusal(tmp_path, {"FACTORY_MODEL": "claude-fake-2"}, catalog=lambda: set())

    assert HINT not in message


# ---- codex_catalog -----------------------------------------------------------------------------

def test_codex_catalog_parses_the_slugs_and_runs_the_fixed_command():
    seen = []

    def run(cmd, **kwargs):
        seen.append(cmd)
        return SimpleNamespace(stdout=json.dumps({"models": [{"slug": "a"}, {"slug": "b"}]}))

    assert bootstrap.codex_catalog(run=run) == {"a", "b"}
    assert seen == [["codex", "debug", "models", "--bundled"]]


@pytest.mark.parametrize("stdout", ["not json", "[]", '{"models": 3}', '{"other": []}'])
def test_codex_catalog_is_none_for_unusable_output(stdout):
    assert bootstrap.codex_catalog(run=lambda cmd, **kw: SimpleNamespace(stdout=stdout)) is None


def test_codex_catalog_is_none_when_the_command_fails():
    def run(cmd, **kwargs):
        raise OSError("no codex")

    assert bootstrap.codex_catalog(run=run) is None


# ---- the CLI -----------------------------------------------------------------------------------

@pytest.fixture
def qualified_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_QUALIFICATION_DIR", str(tmp_path / "qual"))
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, **kw: V)
    monkeypatch.setattr(bootstrap, "codex_catalog", lambda: None)  # never run the real codex
    return tmp_path / "qual"


def runs_empty(tmp_path):
    return not (tmp_path / "runs").exists() or not any((tmp_path / "runs").iterdir())


def test_start_with_an_unqualified_model_exits_2_before_any_run_file(
        chosen, qualified_dir, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = listed_project(tmp_path, declared())
    monkeypatch.setenv("FACTORY_MODEL", "claude-fake-1")
    ports = FakePorts()

    err = refused_start(capsys, str(root), "short", "make it", ports=ports)

    assert "claude-fake-1" not in err and chosen == [] and ports.calls == []
    assert runs_empty(tmp_path)


def test_start_with_a_qualified_model_proceeds(
        chosen, qualified_dir, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = listed_project(tmp_path, declared())
    monkeypatch.setenv("FACTORY_MODEL", "claude-fake-1")
    qualify(qualified_dir, CLAUDE, "claude-fake-1")

    call(capsys, "start", str(root), "short", "make it", ports=None)

    assert chosen == [PINNED]


def test_start_without_a_list_exits_2_before_any_run_file_and_no_version_probe(
        chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = project(tmp_path, "")
    monkeypatch.setenv("FACTORY_QUALIFICATION_DIR", str(tmp_path / "qual"))

    def boom(client, **kwargs):
        raise AssertionError("no version probe")

    monkeypatch.setattr(bootstrap, "cli_version", boom)
    ports = FakePorts()

    err = refused_start(capsys, str(root), "short", "make it", ports=ports)

    assert "llm-models.toml" in err and chosen == [] and ports.calls == []
    assert runs_empty(tmp_path)


def test_resume_is_refused_when_the_client_version_changed(
        chosen, qualified_dir, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = listed_project(tmp_path, declared())
    monkeypatch.setenv("FACTORY_MODEL", "claude-fake-1")
    qualify(qualified_dir, CLAUDE, "claude-fake-1")
    thread = call(capsys, "start", str(root), "short", "make it", ports=FakePorts())["thread"]
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, **kw: "9.9.9")
    ports = FakePorts()

    assert main(["resume", thread, "accept"], ports=ports) == 2

    out, err = capsys.readouterr()
    assert out == "" and "claude-fake-1" not in err and ports.calls == []


@pytest.mark.parametrize("command", ["retry", "resume"])
def test_a_switch_to_an_unqualified_model_exits_2_and_changes_nothing(
        command, chosen, qualified_dir, tmp_path, monkeypatch, capsys):  # noqa: F811
    factory(tmp_path, declared())  # the paused Claude run needs its own qualified list
    monkeypatch.setenv("FACTORY_MODEL", "claude-fake-1")
    qualify(Path(bootstrap.qualification_store()), CLAUDE, "claude-fake-1")
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    root = saved_values(thread)["project"]
    (Path(root) / "pyproject.toml").write_text(
        '[tool.factory.llm]\nproviders = ["claude", "codex"]\n')
    factory(tmp_path, declared(CODEX_ALLOWED, "codex", "codex"))
    monkeypatch.setenv("FACTORY_MODEL", "codex-fake-1")
    before, calls = saved_values(thread), list(ports.calls)

    assert main([command, "--provider", "codex", thread, *(["accept"] * (command == "resume"))],
                ports=ports) == 2

    out, err = capsys.readouterr()
    assert out == "" and "codex-fake-1" not in err
    assert saved_values(thread) == before and ports.calls == calls


def test_the_cli_shows_the_catalog_hint_for_a_refused_codex_run(
        chosen, qualified_dir, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = listed_project(tmp_path, declared(CODEX_ALLOWED, "codex", "codex"))
    monkeypatch.setenv("FACTORY_MODEL", "codex-fake-1")
    monkeypatch.setattr(bootstrap, "codex_catalog", lambda: {"other"})

    err = refused_start(capsys, "--provider", "codex", str(root), "short", "make it")

    assert HINT in err and "codex-fake-1" not in err


# ---- the admission is checked once per command ---------------------------------------------------

@pytest.fixture
def probes(qualified_dir, monkeypatch):
    """The calls of check_cli_admission and of the client version probe; the real checks run."""
    calls = {"admission": 0, "version": 0}
    real_check = bootstrap.check_cli_admission

    def counted_check(*args, **kwargs):
        calls["admission"] += 1
        return real_check(*args, **kwargs)

    def counted_version(client, **kwargs):
        calls["version"] += 1
        return V

    monkeypatch.setattr(bootstrap, "check_cli_admission", counted_check)
    monkeypatch.setattr(bootstrap, "cli_version", counted_version)
    return calls


def test_start_checks_the_admission_and_probes_the_version_once(
        chosen, probes, qualified_dir, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = listed_project(tmp_path, declared())
    monkeypatch.setenv("FACTORY_MODEL", "claude-fake-1")
    qualify(qualified_dir, CLAUDE, "claude-fake-1")

    call(capsys, "start", str(root), "short", "make it", ports=None)

    assert probes == {"admission": 1, "version": 1}


@pytest.mark.parametrize("argv", [["resume", "{thread}", "accept"], ["retry", "{thread}"]])
def test_resume_and_retry_of_a_saved_thread_check_the_admission_once(
        argv, chosen, probes, qualified_dir, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = listed_project(tmp_path, declared())
    monkeypatch.setenv("FACTORY_MODEL", "claude-fake-1")
    qualify(qualified_dir, CLAUDE, "claude-fake-1")
    thread = call(capsys, "start", str(root), "short", "make it", ports=FakePorts())["thread"]
    probes.update(admission=0, version=0)

    main([part.format(thread=thread) for part in argv], ports=FakePorts())

    assert probes == {"admission": 1, "version": 1}


@pytest.mark.parametrize("command", ["retry", "resume"])
def test_a_switch_checks_the_admission_of_the_new_profile_once(
        command, chosen, probes, tmp_path, monkeypatch, capsys):  # noqa: F811
    factory(tmp_path, declared())  # the paused Claude run needs its own qualified list
    monkeypatch.setenv("FACTORY_MODEL", "claude-fake-1")
    qualify(Path(bootstrap.qualification_store()), CLAUDE, "claude-fake-1")
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)
    root = saved_values(thread)["project"]
    (Path(root) / "pyproject.toml").write_text(
        '[tool.factory.llm]\nproviders = ["claude", "codex"]\n')
    factory(tmp_path, declared(CODEX_ALLOWED, "codex", "codex"))
    monkeypatch.setenv("FACTORY_MODEL", "codex-fake-1")
    qualify(Path(bootstrap.qualification_store()), CODEX, "codex-fake-1")
    probes.update(admission=0, version=0)

    main([command, "--provider", "codex", thread], ports=ports)

    assert probes == {"admission": 1, "version": 1}
