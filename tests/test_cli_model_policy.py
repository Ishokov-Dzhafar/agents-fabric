"""UT-14 Stage A: the factory checks the model of a CLI profile before a run.

Design these tests pin (human-approved 2026-12-11):

- A project may declare the models a CLI client may run, by provider and client:

      [tool.factory.llm.models.claude.claude]
      allowed = ["model-a", "model-b"]

  Only the pairs claude/claude and codex/codex may declare a list (any other non-api pair is
  refused at load).
  `load_policy` keeps them in `Policy.cli_models`, a tuple of (provider, client, allowed) with
  `allowed` a tuple of strings in the declared order. A malformed declaration is a POLICY error.
- `check_cli_model(policy, profile, env)` (called by `check_run`) applies only when the project
  declares a list for the profile's (provider, client), client not "api". Then the model is
  `env["FACTORY_MODEL"]`: unset or empty is refused, a model not in the list is refused. The
  refusal is a POLICY error that lists at most the first 5 allowed models, tells to set
  FACTORY_MODEL to one of them and never names the requested model. No fallback.
"""
from datetime import UTC, datetime

import pytest
from test_orchestrator_cli import (
    FakePorts,
    call,
    chosen,  # noqa: F401  (a fixture)
    refused_start,
    saved_values,
)

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from infrastructure import bootstrap
from infrastructure.llm import config, qualification
from orchestrator.__main__ import main

CLAUDE = RunProfile("claude", "claude", "e2-v1")
ALLOWED = ["claude-fake-1", "claude-fake-2", "claude-fake-3", "claude-fake-4", "claude-fake-5",
           "claude-fake-6"]
REQUESTED = "requested-private-model"


def project(tmp_path, body, providers=("claude", "codex")):
    root = tmp_path / "project"
    root.mkdir(exist_ok=True)
    listed = ", ".join(f'"{name}"' for name in providers)
    (root / "pyproject.toml").write_text(f"[tool.factory.llm]\nproviders = [{listed}]\n{body}")
    return root


def declared(allowed=ALLOWED, provider="claude", client="claude"):
    listed = ", ".join(f'"{name}"' for name in allowed)
    return f"[tool.factory.llm.models.{provider}.{client}]\nallowed = [{listed}]\n"


def policy_of(tmp_path, body=None):
    return config.load_policy(project(tmp_path, declared() if body is None else body))


def qualified(tmp_path, monkeypatch, model):
    """Record a fresh self-test and evals for `model` at a fixed client version."""
    monkeypatch.setenv("FACTORY_QUALIFICATION_DIR", str(tmp_path / "qual"))
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, **kw: "1.0")
    for kind in ("self_test", "evals"):
        qualification.record_result(tmp_path / "qual", CLAUDE, kind, True, datetime.now(UTC),
                                    model=model, version="1.0")


def refusal(call_it):
    with pytest.raises(AgentError) as denied:
        call_it()
    assert denied.value.category is ErrorCategory.POLICY
    return str(denied.value)


# ---- the declaration ---------------------------------------------------------------------------

def test_the_declared_list_is_kept_in_the_policy_in_its_order(tmp_path):
    assert policy_of(tmp_path).cli_models == (("claude", "claude", tuple(ALLOWED)),)


def test_a_project_without_the_declaration_has_no_cli_models(tmp_path):
    assert policy_of(tmp_path, "").cli_models == ()
    assert config.Policy().cli_models == ()


def test_cli_and_api_declarations_live_side_by_side(tmp_path):
    policy = policy_of(tmp_path, declared() + '[tool.factory.llm.models.claude.api]\n'
                                              'reviewer = "claude-reviewer-fake"\n')

    assert policy.cli_models == (("claude", "claude", tuple(ALLOWED)),)
    assert policy.models == (("claude", "claude-reviewer-fake"),)


@pytest.mark.parametrize("body", [
    '[tool.factory.llm.models.claude.claude]\nallowed = "claude-fake-1"\n',   # not a list
    "[tool.factory.llm.models.claude.claude]\nallowed = []\n",                # empty list
    "[tool.factory.llm.models.claude.claude]\nallowed = [1]\n",               # not a string
    '[tool.factory.llm.models.claude.claude]\nallowed = [""]\n',              # empty entry
    '[tool.factory.llm.models.claude.claude]\nallowed = ["a", ""]\n',         # one empty entry
    "[tool.factory.llm.models.claude.claude]\n",                              # no list at all
    '[tool.factory.llm.models.claude.claude]\nallowed = ["a"]\nother = 1\n',  # an unknown key
    '[tool.factory.llm.models.claude.dsh]\nallowed = ["a"]\n',                # not its client
    '[tool.factory.llm.models.nobody.cli]\nallowed = ["a"]\n',                # unknown provider
])
def test_a_malformed_cli_declaration_is_a_policy_error_when_the_policy_loads(tmp_path, body):
    refusal(lambda: policy_of(tmp_path, body))


# ---- check_cli_model ---------------------------------------------------------------------------

@pytest.mark.parametrize("model", ["claude-fake-1", "claude-fake-6"])
def test_a_declared_model_is_allowed(tmp_path, model):
    policy = policy_of(tmp_path)

    assert config.check_cli_model(policy, CLAUDE, {"FACTORY_MODEL": model}) is None
    assert config.check_run(policy, CLAUDE, env={"FACTORY_MODEL": model}) is None


@pytest.mark.parametrize("env", [{}, {"FACTORY_MODEL": ""}, {"FACTORY_MODEL": REQUESTED},
                                 {"FACTORY_MODEL": "claude-fake-1 "},
                                 {"ANTHROPIC_MODEL": "claude-fake-1"}])
def test_a_missing_or_undeclared_model_is_refused(tmp_path, env):
    policy = policy_of(tmp_path)

    refusal(lambda: config.check_cli_model(policy, CLAUDE, env))
    refusal(lambda: config.check_run(policy, CLAUDE, env=env))


def test_the_refusal_lists_the_first_five_models_and_hides_the_requested_one(tmp_path):
    policy = policy_of(tmp_path)

    for env in ({"FACTORY_MODEL": REQUESTED}, {}):
        message = refusal(lambda: config.check_run(policy, CLAUDE, env=env))

        assert "FACTORY_MODEL" in message
        assert all(name in message for name in ALLOWED[:5])
        assert ALLOWED[5] not in message and REQUESTED not in message


def test_a_short_list_is_listed_whole(tmp_path):
    message = refusal(lambda: config.check_run(policy_of(tmp_path, declared(["only-fake"])),
                                               CLAUDE, env={}))

    assert "only-fake" in message and "FACTORY_MODEL" in message


def test_the_check_reads_the_process_environment_by_default(tmp_path, monkeypatch):
    policy = policy_of(tmp_path)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)

    monkeypatch.setenv("FACTORY_MODEL", "claude-fake-2")
    assert config.check_run(policy, CLAUDE) is None

    monkeypatch.setenv("FACTORY_MODEL", REQUESTED)
    refusal(lambda: config.check_run(policy, CLAUDE))


def test_without_a_declared_list_nothing_changes(tmp_path):
    for policy in (policy_of(tmp_path, ""), config.Policy()):
        for env in ({}, {"FACTORY_MODEL": REQUESTED}):
            assert config.check_cli_model(policy, CLAUDE, env) is None
            assert config.check_run(policy, CLAUDE, env=env) is None
            assert config.check_run(policy, config.LEGACY_PROFILE, env=env) is None


@pytest.mark.parametrize("provider, client", [("gemini", "antigravity"),
                                              ("deepseek", "dsh"), ("ollama", "ollama")])
def test_a_cli_list_for_any_pair_but_claude_and_codex_is_refused_when_the_policy_loads(
        tmp_path, provider, client):
    refusal(lambda: policy_of(tmp_path, declared(provider=provider, client=client)))


def test_the_claude_list_does_not_apply_to_another_provider(tmp_path):
    policy = policy_of(tmp_path)
    codex = RunProfile("codex", "codex", "e2-v1")

    for env in ({}, {"FACTORY_MODEL": REQUESTED}):
        assert config.check_cli_model(policy, codex, env) is None
        assert config.check_run(policy, codex, env=env) is None


def test_an_api_profile_ignores_the_cli_list_and_factory_model(tmp_path):
    policy = policy_of(tmp_path, declared() + '[tool.factory.llm.models.claude.api]\n'
                                              'reviewer = "claude-reviewer-fake"\n')
    profile = RunProfile("claude", "api", "e2-v1",
                         roles={"reviewer": RoleSettings("claude-reviewer-fake")})

    for env in ({}, {"FACTORY_MODEL": REQUESTED}):
        assert config.check_run(policy, profile, env=env) is None


# ---- the CLI -----------------------------------------------------------------------------------

def test_start_with_a_disallowed_model_stops_before_any_file_or_agent(
        chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = project(tmp_path, declared())
    monkeypatch.setenv("FACTORY_MODEL", REQUESTED)
    ports = FakePorts()

    err = refused_start(capsys, str(root), "short", "make it", ports=ports)

    assert "FACTORY_MODEL" in err and REQUESTED not in err
    assert chosen == [] and ports.calls == []
    assert not (tmp_path / "runs").exists() or not any((tmp_path / "runs").iterdir())


def test_start_without_factory_model_is_refused_when_the_list_is_declared(
        chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = project(tmp_path, declared())
    monkeypatch.delenv("FACTORY_MODEL", raising=False)

    err = refused_start(capsys, str(root), "short", "make it")

    assert "FACTORY_MODEL" in err and chosen == []


def test_start_with_an_allowed_model_runs(chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = project(tmp_path, declared())
    monkeypatch.setenv("FACTORY_MODEL", "claude-fake-1")
    qualified(tmp_path, monkeypatch, "claude-fake-1")

    call(capsys, "start", str(root), "short", "make it", ports=None)

    assert chosen == [CLAUDE]


def test_resume_is_refused_when_factory_model_is_now_disallowed(
        chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = project(tmp_path, declared())
    monkeypatch.setenv("FACTORY_MODEL", "claude-fake-1")
    qualified(tmp_path, monkeypatch, "claude-fake-1")
    thread = call(capsys, "start", str(root), "short", "make it", ports=FakePorts())["thread"]
    before = saved_values(thread)
    monkeypatch.setenv("FACTORY_MODEL", REQUESTED)
    ports = FakePorts()

    assert main(["resume", thread, "accept"], ports=ports) == 2

    out, err = capsys.readouterr()
    assert out == "" and "FACTORY_MODEL" in err and REQUESTED not in err
    assert ports.calls == [] and saved_values(thread) == before
