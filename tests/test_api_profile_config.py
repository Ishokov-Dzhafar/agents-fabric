"""API run profiles from the project's policy, and what `status` calls qualified.

Design these tests pin (human decisions, see the QA report):

- The API providers are the existing ids with the client `api`: `claude/api` (Anthropic Messages)
  and `codex/api` (OpenAI Chat). `config.CLIENTS` gains `api` for both; the usual client of each
  provider stays the CLI one.
- The model of an API profile comes only from the project's trusted `[tool.factory.llm]` in its
  pyproject.toml, in a `models` sub-table keyed by provider, then client, then role:

      [tool.factory.llm.models.claude.api]
      reviewer = "claude-reviewer-1"

  Only the role `reviewer` can have a model (an API profile runs only reviewer/review), and only
  under an API client. The declared pairs are the project's own allowlist: `resolve_profile`
  builds the profile from them, `check_run` (through `check_capability`) refuses an API profile
  whose reviewer model is missing or is not the declared one, with the existing POLICY error.
- `status` says `qualified` when the profile selected for the run (a saved API profile) is
  admitted, or, when none is selected, when every offered alternative is admitted.
"""
from datetime import datetime, timezone

import pytest
from test_orchestrator_cli import (
    LIMIT,
    FakePorts,
    call,
    chosen,  # noqa: F401  (a fixture)
    paused,
    refused_start,
    to_end,
)

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from infrastructure import bootstrap
from infrastructure.llm import config, qualification
from orchestrator.__main__ import main

CLAUDE_MODEL = "claude-reviewer-private-1"
CODEX_MODEL = "gpt-reviewer-private-1"
MODELS = f"""
[tool.factory.llm.models.claude.api]
reviewer = "{CLAUDE_MODEL}"

[tool.factory.llm.models.codex.api]
reviewer = "{CODEX_MODEL}"
"""


def project(tmp_path, body, providers=("claude", "codex")):
    root = tmp_path / "project"
    root.mkdir(exist_ok=True)
    listed = ", ".join(f'"{name}"' for name in providers)
    (root / "pyproject.toml").write_text(f"[tool.factory.llm]\nproviders = [{listed}]\n{body}")
    return root


def api(provider="claude", model=CLAUDE_MODEL, roles=None):
    return RunProfile(provider, "api", "e2-v1",
                      roles={"reviewer": RoleSettings(model)} if roles is None else roles)


def policy_of(tmp_path, body=MODELS):
    return config.load_policy(project(tmp_path, body))


# ---- the clients -----------------------------------------------------------------------------

def test_claude_and_codex_gain_the_api_client_and_keep_the_cli_one_as_usual():
    assert config.CLIENTS["claude"] == ("claude", "api")
    assert config.CLIENTS["codex"] == ("codex", "api")
    assert config.resolve_profile(config.Policy(("claude", "codex")), provider="codex") == (
        RunProfile("codex", "codex", "e2-v1"))


# ---- the model comes from the project's policy -------------------------------------------------

@pytest.mark.parametrize("provider, model", [("claude", CLAUDE_MODEL), ("codex", CODEX_MODEL)])
def test_an_api_profile_carries_the_reviewer_model_declared_by_the_project(
        tmp_path, provider, model):
    policy = policy_of(tmp_path)

    profile = config.resolve_profile(policy, provider=provider, client="api")

    assert profile == RunProfile(provider, "api", "e2-v1", None,
                                 {"reviewer": RoleSettings(model)})
    assert config.check_run(policy, profile, env={}) is None


def test_the_caller_identity_with_an_explicit_api_client_gets_the_declared_model(tmp_path):
    profile = config.resolve_profile(policy_of(tmp_path), client="api", caller="codex")

    assert profile == api("codex", CODEX_MODEL)


def test_a_cli_profile_carries_no_model_even_when_the_project_declares_models(tmp_path):
    profile = config.resolve_profile(policy_of(tmp_path), provider="claude")

    assert profile == RunProfile("claude", "claude", "e2-v1") and profile.roles == {}


@pytest.mark.parametrize("body", [
    "",                                                              # no models at all
    '[tool.factory.llm.models.codex.api]\nreviewer = "m"\n',         # another provider only
    '[tool.factory.llm.models.claude.api]\n',                        # the client, no role
])
def test_an_api_client_without_a_declared_model_is_refused_as_a_policy_error(tmp_path, body):
    policy = policy_of(tmp_path, body)

    with pytest.raises(AgentError) as denied:
        config.resolve_profile(policy, provider="claude", client="api")

    assert denied.value.category is ErrorCategory.POLICY


def test_a_project_without_a_declared_policy_declares_no_model(tmp_path):
    with pytest.raises(AgentError) as denied:
        config.resolve_profile(config.load_policy(tmp_path), provider="claude", client="api")

    assert denied.value.category is ErrorCategory.POLICY


def test_check_run_refuses_a_model_the_project_did_not_declare(tmp_path):
    policy = policy_of(tmp_path)
    for bad in (api("claude", "claude-other"),                  # another model
                api("claude", CODEX_MODEL),                     # the model of another provider
                api("codex", CLAUDE_MODEL),
                api(roles={}),                                  # no reviewer model
                api(roles={"po": RoleSettings(CLAUDE_MODEL)}),  # a model for another role only
                api(roles={"reviewer": RoleSettings(CLAUDE_MODEL),
                           "developer": RoleSettings(CLAUDE_MODEL)})):  # roles it cannot run
        with pytest.raises(AgentError) as denied:
            config.check_run(policy, bad, env={})

        assert denied.value.category is ErrorCategory.POLICY


def test_a_profile_restored_with_another_model_is_refused_not_trusted(tmp_path):
    """A saved checkpoint (or anything else) cannot smuggle a model in: the policy decides."""
    policy = policy_of(tmp_path)
    restored = RunProfile.from_dict(api().to_dict() | {"roles": {
        "reviewer": {"model": "model-from-elsewhere", "effort": None}}})

    with pytest.raises(AgentError) as denied:
        config.check_run(policy, restored, env={})

    assert denied.value.category is ErrorCategory.POLICY


def test_the_refusal_names_neither_the_model_nor_the_endpoint(tmp_path):
    policy = policy_of(tmp_path)
    bad = RunProfile("claude", "api", "e2-v1", "https://secret-host.example/v1",
                     {"reviewer": RoleSettings("model-with-private-name")})

    for refuse in (lambda: config.check_run(policy, bad, env={}),
                   lambda: config.resolve_profile(config.Policy(("claude",), (), True),
                                                  provider="claude", client="api")):
        with pytest.raises(AgentError) as denied:
            refuse()

        assert "private" not in str(denied.value) and "secret-host" not in str(denied.value)
        assert CLAUDE_MODEL not in str(denied.value)


def test_check_run_for_a_cli_profile_ignores_the_models(tmp_path):
    policy = policy_of(tmp_path, "")

    assert config.check_run(policy, RunProfile("claude", "claude", "e2-v1"), env={}) is None


@pytest.mark.parametrize("name", ["FACTORY_MODEL", "ANTHROPIC_MODEL", "OPENAI_MODEL", "MODEL",
                                  "FACTORY_REVIEWER_MODEL"])
def test_no_environment_setting_chooses_or_changes_the_model(tmp_path, monkeypatch, name):
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)  # a developer machine may set it
    monkeypatch.setenv(name, "model-from-the-environment")
    policy = policy_of(tmp_path)

    profile = config.resolve_profile(policy, provider="claude", client="api")

    assert profile.roles == {"reviewer": RoleSettings(CLAUDE_MODEL)}
    assert config.check_run(policy, profile) is None


# ---- the shape of the declaration --------------------------------------------------------------

@pytest.mark.parametrize("body", [
    "models = 1\n",                                                      # not a table
    '[tool.factory.llm.models]\nclaude = "m"\n',                         # provider not a table
    '[tool.factory.llm.models.claude]\napi = "m"\n',                     # client not a table
    "[tool.factory.llm.models.claude.api]\nreviewer = 1\n",              # model not a string
    '[tool.factory.llm.models.claude.api]\nreviewer = ""\n',             # empty model
    '[tool.factory.llm.models.claude.api]\nreviewer = ["a"]\n',          # a list of models
    '[tool.factory.llm.models.claude.api]\ndeveloper = "m"\n',           # a role it cannot run
    '[tool.factory.llm.models.claude.claude]\nreviewer = "m"\n',         # not an API client
    '[tool.factory.llm.models.gemini.api]\nreviewer = "m"\n',            # no structured driver
    '[tool.factory.llm.models.nobody.api]\nreviewer = "m"\n',            # unknown provider
])
def test_a_malformed_model_declaration_is_a_policy_error_when_the_policy_loads(tmp_path, body):
    with pytest.raises(AgentError) as denied:
        policy_of(tmp_path, body)

    assert denied.value.category is ErrorCategory.POLICY


def test_models_alone_do_not_allow_a_provider(tmp_path):
    policy = config.load_policy(project(tmp_path, MODELS, providers=("claude",)))

    with pytest.raises(AgentError) as denied:
        config.check_run(policy, api("codex", CODEX_MODEL), env={})

    assert denied.value.category is ErrorCategory.POLICY


# ---- `start` --------------------------------------------------------------------------------

def test_start_with_the_api_client_hands_the_declared_profile_to_the_assembly(
        chosen, tmp_path, capsys, monkeypatch):  # noqa: F811
    root = project(tmp_path, MODELS)
    monkeypatch.setenv("OPENAI_API_KEY", "fake-key-for-the-test")
    # an API profile is assembled with its agent first: record only the profile
    monkeypatch.setattr(bootstrap, "LocalPorts",
                        lambda *args, **kwargs: chosen.append(args[-1]) or FakePorts())
    for kind in ("self_test", "evals"):
        qualification.record_result(bootstrap.qualification_store(), api("codex", CODEX_MODEL),
                                    kind, True, datetime.now(timezone.utc))

    call(capsys, "start", "--provider", "codex", "--client", "api", str(root), "short", "make it",
         ports=None)

    assert chosen == [api("codex", CODEX_MODEL)]


def test_start_with_the_api_client_and_no_declared_model_stops_before_any_assembly(
        chosen, tmp_path, capsys):  # noqa: F811
    root = project(tmp_path, "")

    err = refused_start(capsys, "--provider", "claude", "--client", "api", str(root), "short",
                        "make it")

    assert chosen == [] and err.strip()


def test_the_model_cannot_be_given_on_the_command_line(chosen, tmp_path, capsys):  # noqa: F811
    root = project(tmp_path, MODELS)

    assert call_refused(capsys, "start", "--provider", "claude", "--client", "api", "--model",
                        "anything", str(root), "short", "make it")
    assert chosen == []


def call_refused(capsys, *words):
    code = main(list(words), ports=FakePorts())
    out, _ = capsys.readouterr()
    return code == 2 and out == ""


# ---- `status`: qualified ----------------------------------------------------------------------

def spy(monkeypatch, admitted):
    """Replaces bootstrap.is_qualified: `admitted(profile)` answers, the profiles are recorded."""
    seen = []

    def is_qualified(profile, env=None, now=None):
        seen.append(profile)
        return admitted(profile)

    monkeypatch.setattr(bootstrap, "is_qualified", is_qualified, raising=False)
    return seen


def test_without_a_selected_profile_every_offered_alternative_must_be_admitted(
        chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys,
                           adapters=("claude", "codex", "gemini"))

    seen = spy(monkeypatch, lambda profile: profile.provider == "codex")
    out = call(capsys, "status", thread, ports=ports)

    assert out["alternatives"] == ["codex", "gemini"] and out["qualified"] is False
    assert {profile.provider for profile in seen} <= {"codex", "gemini"}

    spy(monkeypatch, lambda profile: True)
    assert call(capsys, "status", thread, ports=ports)["qualified"] is True

    spy(monkeypatch, lambda profile: profile.provider == "gemini")
    assert call(capsys, "status", thread, ports=ports)["qualified"] is False


def test_with_a_selected_api_profile_only_that_profile_decides(
        chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setattr(bootstrap, "ADAPTERS", ("claude", "codex"))
    root = project(tmp_path, MODELS)
    ports = FakePorts(agents={("reviewer", "review"): [LIMIT] * 3})
    thread = call(capsys, "start", "--provider", "claude", "--client", "api", str(root), "short",
                  "make it", ports=ports)["thread"]
    out = to_end(capsys, ports, thread)
    assert out["status"] == "waiting_provider" and out["alternatives"] == ["codex"]
    selected = api("claude", CLAUDE_MODEL)

    seen = spy(monkeypatch, lambda profile: profile != selected)  # alternatives would say yes
    assert call(capsys, "status", thread, ports=ports)["qualified"] is False
    assert seen == [selected]

    seen = spy(monkeypatch, lambda profile: profile == selected)  # alternatives would say no
    assert call(capsys, "status", thread, ports=ports)["qualified"] is True
    assert seen == [selected]


def test_a_cli_profile_is_no_selection_and_the_alternatives_decide(
        chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)

    seen = spy(monkeypatch, lambda profile: profile.provider == "codex")

    assert call(capsys, "status", thread, ports=ports)["qualified"] is True
    assert seen == [RunProfile("codex", "codex", "e2-v1")]
