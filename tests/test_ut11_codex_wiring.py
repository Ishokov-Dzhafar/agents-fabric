"""UT-11 slice S2: the Codex CLI client is wired like Claude's (decision D1, 2026-12-11).

- `[tool.factory.llm.models.codex.codex] allowed = [...]` is accepted and kept in
  `Policy.cli_models` as ("codex", "codex", names); any other CLI pair is still refused.
- `check_cli_model` takes FACTORY_MODEL for codex/codex the way it does for claude/claude; the
  lists of the two do not apply to each other; the message never names the requested model.
- `bootstrap.ADAPTERS` has "codex"; `local_ports` builds `infrastructure.llm.codex.CodexAgent`
  (looked up on the module at call time, not imported by name) for provider codex and
  ClaudeAgent for claude, passing it as `LocalPorts(agent=..., profile=...)`.
"""
import pytest
from test_cli_model_policy import ALLOWED, REQUESTED, declared, policy_of, project, refusal
from test_orchestrator_cli import FakePorts
from test_orchestrator_cli import chosen as chosen  # noqa: F401  (a fixture)

from application.agent import AgentError, ErrorCategory, RunProfile
from infrastructure import bootstrap
from infrastructure.llm import codex as codex_module
from infrastructure.llm import config
from infrastructure.llm.claude import ClaudeAgent
from orchestrator.__main__ import main

CLAUDE = RunProfile("claude", "claude", "e2-v1")
CODEX = RunProfile("codex", "codex", "e2-v1")
CODEX_LIST = ["codex-fake-1", "codex-fake-2"]


def codex_declared(allowed=CODEX_LIST):
    return declared(allowed, provider="codex", client="codex")


class Sentinel:
    pass


# ---- the declaration ---------------------------------------------------------------------------

def test_the_codex_list_is_kept_in_the_policy(tmp_path):
    assert policy_of(tmp_path, codex_declared()).cli_models == (
        ("codex", "codex", tuple(CODEX_LIST)),)


def test_both_lists_live_side_by_side(tmp_path):
    policy = policy_of(tmp_path, declared() + codex_declared())

    assert set(policy.cli_models) == {("claude", "claude", tuple(ALLOWED)),
                                      ("codex", "codex", tuple(CODEX_LIST))}


@pytest.mark.parametrize("body", [
    '[tool.factory.llm.models.codex.codex]\nallowed = []\n',
    '[tool.factory.llm.models.codex.codex]\nallowed = [1]\n',
    '[tool.factory.llm.models.codex.codex]\nother = ["m"]\n',
])
def test_a_malformed_codex_list_is_refused(tmp_path, body):
    refusal(lambda: policy_of(tmp_path, body))


@pytest.mark.parametrize("provider, client", [("gemini", "antigravity"), ("gemini", "gemini"),
                                              ("deepseek", "dsh"), ("ollama", "ollama")])
def test_a_list_for_any_other_cli_pair_is_still_refused(tmp_path, provider, client):
    refusal(lambda: policy_of(tmp_path, codex_declared()
                              + declared(provider=provider, client=client)))


def test_a_codex_list_next_to_the_api_reviewer_is_accepted(tmp_path):
    policy = policy_of(tmp_path, codex_declared() + '[tool.factory.llm.models.codex.api]\n'
                                                    'reviewer = "gpt-fake"\n')

    assert policy.cli_models == (("codex", "codex", tuple(CODEX_LIST)),)


# ---- the model check ---------------------------------------------------------------------------

@pytest.mark.parametrize("model", CODEX_LIST)
def test_a_listed_model_passes_for_codex(tmp_path, model):
    policy = policy_of(tmp_path, codex_declared())

    assert config.check_cli_model(policy, CODEX, {"FACTORY_MODEL": model}) is None
    assert config.check_run(policy, CODEX, env={"FACTORY_MODEL": model}) is None


@pytest.mark.parametrize("env", [{}, {"FACTORY_MODEL": ""}, {"FACTORY_MODEL": REQUESTED},
                                 {"FACTORY_MODEL": "codex-fake-1 "},
                                 {"FACTORY_MODEL": "claude-fake-1"}])
def test_a_missing_or_unlisted_model_is_refused_for_codex(tmp_path, env):
    policy = policy_of(tmp_path, declared() + codex_declared())

    message = refusal(lambda: config.check_cli_model(policy, CODEX, env))
    refusal(lambda: config.check_run(policy, CODEX, env=env))

    assert "FACTORY_MODEL" in message and all(name in message for name in CODEX_LIST)
    assert REQUESTED not in message and "claude-fake" not in message


def test_the_codex_refusal_lists_at_most_five_models(tmp_path):
    names = [f"codex-m-{n}" for n in range(6)]
    policy = policy_of(tmp_path, codex_declared(names))

    message = refusal(lambda: config.check_run(policy, CODEX, env={"FACTORY_MODEL": REQUESTED}))

    assert all(name in message for name in names[:5]) and names[5] not in message


def test_the_claude_list_does_not_apply_to_codex(tmp_path):
    only_claude = policy_of(tmp_path)

    for env in ({}, {"FACTORY_MODEL": REQUESTED}, {"FACTORY_MODEL": "claude-fake-1"}):
        assert config.check_cli_model(only_claude, CODEX, env) is None
        assert config.check_run(only_claude, CODEX, env=env) is None


def test_the_codex_list_does_not_apply_to_claude(tmp_path):
    only_codex = policy_of(tmp_path, codex_declared())

    for env in ({}, {"FACTORY_MODEL": REQUESTED}, {"FACTORY_MODEL": "codex-fake-1"}):
        assert config.check_cli_model(only_codex, CLAUDE, env) is None
        assert config.check_run(only_codex, CLAUDE, env=env) is None


def test_each_pair_is_checked_against_its_own_list(tmp_path):
    both = policy_of(tmp_path, declared() + codex_declared())

    assert config.check_run(both, CLAUDE, env={"FACTORY_MODEL": "claude-fake-1"}) is None
    assert config.check_run(both, CODEX, env={"FACTORY_MODEL": "codex-fake-1"}) is None
    refusal(lambda: config.check_run(both, CLAUDE, env={"FACTORY_MODEL": "codex-fake-1"}))
    refusal(lambda: config.check_run(both, CODEX, env={"FACTORY_MODEL": "claude-fake-1"}))


def test_without_a_codex_list_codex_behaves_like_claude_without_one(tmp_path):
    for env in ({}, {"FACTORY_MODEL": REQUESTED}):
        assert config.check_cli_model(config.Policy(), CODEX, env) is None
        assert config.check_cli_model(policy_of(tmp_path, ""), CODEX, env) is None
        assert config.check_run(policy_of(tmp_path, ""), CODEX, env=env) is None


def test_a_codex_start_with_an_unlisted_model_is_refused_before_any_port(
        chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = project(tmp_path, codex_declared())
    monkeypatch.setenv("FACTORY_MODEL", REQUESTED)
    ports = FakePorts()

    code = main(["start", "--provider", "codex", str(root), "short", "make it"], ports=ports)

    assert code == 2
    assert REQUESTED not in capsys.readouterr().err
    assert ports.calls == []


# ---- the adapter assembly ----------------------------------------------------------------------

def test_codex_is_an_adapter_provider():
    assert "codex" in bootstrap.ADAPTERS and "claude" in bootstrap.ADAPTERS
    bootstrap.check_adapter("codex")
    bootstrap.check_profile(CODEX)


@pytest.mark.parametrize("provider", ["gemini", "deepseek", "ollama"])
def test_other_cli_providers_keep_their_error(provider):
    with pytest.raises(AgentError) as missing:
        bootstrap.check_adapter(provider)

    assert str(missing.value) == f"no adapter for provider {provider!r} yet"
    assert missing.value.category is ErrorCategory.UNAVAILABLE


def test_local_ports_builds_the_codex_agent_for_a_codex_profile(monkeypatch):
    monkeypatch.setattr(codex_module, "CodexAgent", Sentinel, raising=False)

    ports = bootstrap.local_ports(CODEX)

    assert type(ports.agent) is Sentinel
    assert ports.profile == CODEX


def test_local_ports_builds_the_claude_agent_for_a_claude_profile(monkeypatch):
    monkeypatch.setattr(codex_module, "CodexAgent", Sentinel, raising=False)

    ports = bootstrap.local_ports(CLAUDE)

    assert isinstance(ports.agent, ClaudeAgent)
    assert ports.profile == CLAUDE


def test_local_ports_without_a_profile_stays_on_claude(monkeypatch):
    monkeypatch.setattr(codex_module, "CodexAgent", Sentinel, raising=False)

    assert isinstance(bootstrap.local_ports().agent, ClaudeAgent)


def test_local_ports_still_refuses_a_cli_provider_without_an_adapter(monkeypatch):
    monkeypatch.setattr(codex_module, "CodexAgent", Sentinel, raising=False)

    with pytest.raises(AgentError) as missing:
        bootstrap.local_ports(RunProfile("gemini", "antigravity", "e2-v1"))

    assert str(missing.value) == "no adapter for provider 'gemini' yet"


def test_a_codex_api_profile_does_not_build_the_codex_cli_agent(monkeypatch):
    seen = []
    monkeypatch.setattr(codex_module, "CodexAgent", lambda: seen.append(1), raising=False)

    with pytest.raises(AgentError):  # an api profile without a record or reviewer: as before
        bootstrap.local_ports(RunProfile("codex", "api", "e2-v1"))

    assert seen == []
