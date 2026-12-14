"""Wiring of an API run profile (task 008): admission before any transport, one profile per run.

Design decisions these tests pin (proposals, see the QA report):

- Provider ids are the existing E5 ones; the CLIENT says "api": `RunProfile("claude", "api", ...)`
  is the Anthropic Messages API (key ANTHROPIC_API_KEY) and `RunProfile("codex", "api", ...)` is
  the OpenAI Chat API (key OPENAI_API_KEY). tests/test_structured_capability.py already uses
  ("claude", "api") and ("codex", "api"). `RunProfile("claude", "claude", ...)` stays the CLI.
- `bootstrap.API_PROVIDERS == {"claude": "anthropic", "codex": "openai"}`; `bootstrap.ADAPTERS`
  stays `("claude",)` (the CLI providers), so the E5 alternatives list is unchanged.
- `bootstrap.qualification_store(env=None) -> Path`: `env["FACTORY_QUALIFICATION_DIR"]` if set,
  else `<runs dir>/qualification` where the runs dir is `env["FACTORY_RUNS_DIR"]` or
  `<repo>/.runs` (the place of orchestrator.sqlite). Never inside a role workspace.
- `bootstrap.is_qualified(profile, env=None, now=None) -> bool` (admit as a boolean, never raises).
- `bootstrap.check_profile(profile, env=None, now=None)`: the CLI profile as `check_adapter`;
  an API profile needs a provider of API_PROVIDERS, a model for the reviewer role, and
  `qualification.admit` (POLICY AgentError from admit, unchanged text).
- `bootstrap.local_ports(profile=None, env=None, now=None)`: for an API profile it calls
  `check_profile`, then `make_transport(API_PROVIDERS[provider], env)` (the name looked up on the
  bootstrap module) and returns `LocalPorts(profile=profile)` whose `.agent` is an
  `ApiReviewerAgent(adapter)` with the OpenAIChatAdapter / AnthropicMessagesAdapter of the
  reviewer model. Any other profile builds exactly what it builds today.
"""
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from llm_conformance import VALID_REPLY
from test_orchestrator_cli import call, chosen, paused  # noqa: F401  (chosen is a fixture)
from test_provider_qualification import ReviewerClient

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from infrastructure import bootstrap
from infrastructure.llm import qualification
from infrastructure.llm.anthropic_messages import AnthropicMessagesAdapter
from infrastructure.llm.api_reviewer import ApiReviewerAgent
from infrastructure.llm.claude import ClaudeAgent
from infrastructure.llm.openai_chat import OpenAIChatAdapter
from infrastructure.local_ports import LocalPorts
from infrastructure.paths import REPO_ROOT

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
ENV_KEYS = {"OPENAI_API_KEY": "sk-fake-openai", "ANTHROPIC_API_KEY": "sk-fake-anthropic"}
NOT_QUALIFIED = "the provider profile is not qualified"
INCOMPLETE = "the provider qualification is incomplete, failed or stale"


def api(provider="claude", model="model-1"):
    return RunProfile(provider, "api", "e2-v1", roles={"reviewer": RoleSettings(model)})


@pytest.fixture
def env(tmp_path):
    return {**ENV_KEYS, "FACTORY_RUNS_DIR": str(tmp_path / "runs")}


@pytest.fixture
def transports(monkeypatch):
    """Replaces the real transport factory; `made` lists (provider, env) and `sent` the requests."""
    state = type("State", (), {"made": [], "sent": []})()

    def make_transport(provider, env):
        state.made.append((provider, dict(env)))

        def transport(*, url, headers, body, timeout):
            state.sent.append(json.loads(body))
            answer = {"type": "message", "stop_reason": "end_turn",
                      "content": [{"type": "text", "text": json.dumps(VALID_REPLY)}],
                      "usage": {"input_tokens": 3, "output_tokens": 4}}
            if provider == "openai":
                answer = {"choices": [{"finish_reason": "stop", "message": {
                    "role": "assistant", "content": json.dumps(VALID_REPLY)}}],
                    "usage": {"prompt_tokens": 3, "completion_tokens": 4}}
            return 200, {}, json.dumps(answer).encode()

        return transport

    monkeypatch.setattr(bootstrap, "make_transport", make_transport)
    return state


def qualify(env, profile, kinds=("self_test", "evals"), passed=True, at=NOW):
    store = bootstrap.qualification_store(env)
    for kind in kinds:
        qualification.record_result(store, profile, kind, passed, at)


def project_dir(tmp_path, providers=("claude", "codex")):
    project = tmp_path / "project"
    (project / "app").mkdir(parents=True)
    (project / "app/core.py").write_text("x = 1\n")
    (project / "AGENTS.md").write_text("P-RULES")
    listed = ", ".join(f'"{name}"' for name in providers)
    (project / "pyproject.toml").write_text(
        f"[tool.factory.llm]\nproviders = [{listed}]\n"
        '[tool.factory.llm.models.claude.api]\nreviewer = "model-1"\n')
    (tmp_path / "global.md").write_text("G-RULES")
    return project


# ---- the store -------------------------------------------------------------------------------

def test_the_store_defaults_to_the_runs_dir_next_to_the_checkpoints(tmp_path):
    assert bootstrap.qualification_store({"FACTORY_RUNS_DIR": str(tmp_path / "r")}) == (
        tmp_path / "r" / "qualification")
    assert bootstrap.qualification_store({}) == REPO_ROOT / ".runs" / "qualification"


def test_the_store_has_an_explicit_override_and_reads_the_process_env_by_default(
        tmp_path, monkeypatch):
    assert bootstrap.qualification_store({"FACTORY_RUNS_DIR": str(tmp_path / "r"),
                                          "FACTORY_QUALIFICATION_DIR": str(tmp_path / "q")}
                                         ) == tmp_path / "q"
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "from-process"))
    monkeypatch.delenv("FACTORY_QUALIFICATION_DIR", raising=False)

    assert bootstrap.qualification_store() == tmp_path / "from-process" / "qualification"


def test_the_store_is_not_inside_the_project_or_a_role_workspace(tmp_path, env):
    store = bootstrap.qualification_store(env).resolve()

    assert tmp_path / "project" not in (store, *store.parents)
    assert (REPO_ROOT / "tests") not in (store, *store.parents)


# ---- admission --------------------------------------------------------------------------------

def test_is_qualified_follows_admit_and_never_raises(env):
    profile = api()
    assert bootstrap.is_qualified(profile, env, NOW) is False  # no record

    qualify(env, profile, kinds=("self_test",))
    assert bootstrap.is_qualified(profile, env, NOW) is False  # partial

    qualify(env, profile, kinds=("evals",))
    assert bootstrap.is_qualified(profile, env, NOW) is True
    assert bootstrap.is_qualified(profile, env, NOW + timedelta(days=31)) is False  # stale
    assert bootstrap.is_qualified(api(model="model-2"), env, NOW) is False  # another model


def test_a_corrupt_record_is_not_qualified(env):
    profile = api()
    qualify(env, profile)
    qualification.record_path(bootstrap.qualification_store(env), profile).write_text("{broken")

    assert bootstrap.is_qualified(profile, env, NOW) is False


@pytest.mark.parametrize("records, message", [
    ({}, NOT_QUALIFIED),
    ({"kinds": ("self_test",)}, INCOMPLETE),
    ({"kinds": ("evals",)}, INCOMPLETE),
    ({"passed": False}, INCOMPLETE),
    ({"at": NOW - timedelta(days=31)}, INCOMPLETE)])
@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_a_missing_failed_partial_or_stale_qualification_blocks_before_any_transport(
        env, transports, provider, records, message):
    profile = api(provider)
    if records:
        qualify(env, profile, **records)

    with pytest.raises(AgentError) as blocked:
        bootstrap.local_ports(profile, env, NOW)

    assert blocked.value.category is ErrorCategory.POLICY and str(blocked.value) == message
    assert transports.made == [] and transports.sent == []


def test_another_profile_record_does_not_admit_this_one(env, transports):
    qualify(env, api("claude", "model-2"))
    qualify(env, api("codex", "model-1"))
    qualify(env, RunProfile("claude", "claude", "e2-v1",
                            roles={"reviewer": RoleSettings("model-1")}))

    with pytest.raises(AgentError):
        bootstrap.local_ports(api("claude", "model-1"), env, NOW)

    assert transports.made == []


def test_a_profile_without_a_reviewer_model_is_a_policy_error_before_any_transport(
        env, transports):
    bare = RunProfile("claude", "api", "e2-v1")
    qualify(env, bare)
    only_po = RunProfile("claude", "api", "e2-v1", roles={"po": RoleSettings("model-1")})
    qualify(env, only_po)

    for profile in (bare, only_po):
        with pytest.raises(AgentError) as blocked:
            bootstrap.local_ports(profile, env, NOW)
        assert blocked.value.category is ErrorCategory.POLICY
    assert transports.made == []


@pytest.mark.parametrize("provider", ["deepseek", "ollama"])
def test_an_api_client_of_another_provider_has_no_adapter(env, transports, provider):
    profile = RunProfile(provider, "api", "e2-v1", roles={"reviewer": RoleSettings("m")})
    qualify(env, profile)

    with pytest.raises(AgentError) as blocked:
        bootstrap.local_ports(profile, env, NOW)

    assert blocked.value.category is ErrorCategory.UNAVAILABLE
    assert transports.made == []


def test_unknown_restrictions_stay_blocked(env, transports):
    profile = RunProfile("claude", "api", "e2-v0", roles={"reviewer": RoleSettings("m")})
    qualify(env, profile)

    with pytest.raises(AgentError) as blocked:
        bootstrap.local_ports(profile, env, NOW)

    assert str(blocked.value) == "the provider profile uses unknown restrictions"


# ---- building ---------------------------------------------------------------------------------

@pytest.mark.parametrize("provider, transport_name, adapter_type, key", [
    ("claude", "anthropic", AnthropicMessagesAdapter, "sk-fake-anthropic"),
    ("codex", "openai", OpenAIChatAdapter, "sk-fake-openai")])
def test_an_admitted_api_profile_builds_the_api_reviewer_agent(
        env, transports, provider, transport_name, adapter_type, key):
    profile = api(provider, "the-model")
    qualify(env, profile)

    ports = bootstrap.local_ports(profile, env, NOW)

    assert isinstance(ports, LocalPorts) and ports.profile == profile
    assert isinstance(ports.agent, ApiReviewerAgent)
    assert isinstance(ports.agent.adapter, adapter_type)
    assert ports.agent.adapter.model == "the-model"
    assert [name for name, _ in transports.made] == [transport_name]
    assert transports.made[0][1][f"{'ANTHROPIC' if provider == 'claude' else 'OPENAI'}_API_KEY"
                                 ] == key


def test_the_default_clock_is_the_real_one_for_admission(env, transports):
    profile = api()
    qualify(env, profile, at=datetime.now(UTC))

    assert isinstance(bootstrap.local_ports(profile, env).agent, ApiReviewerAgent)


def test_all_roles_of_the_run_use_the_one_api_profile_and_other_roles_are_refused_first(
        env, transports, tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)  # a developer machine may set it
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "global.md"))
    project = project_dir(tmp_path)
    profile = api()
    qualify(env, profile)
    ports = bootstrap.local_ports(profile, env, NOW)

    for role, stage in [("po", "spec"), ("qa", "tests"), ("developer", "code"),
                        ("reviewer", "spec")]:
        with pytest.raises(AgentError) as refused:
            ports.run_agent(role, stage, {"project": str(project)})
        assert refused.value.category is ErrorCategory.POLICY
    assert transports.sent == []

    result = ports.run_agent("reviewer", "review", {
        "project": str(project), "spec_path": "specs/f.md", "task": {"path": "tasks/1.md"},
        "report": None, "mutation_score": None, "changed_files": ["app/core.py"],
        "diff": "+x\n"})

    assert result.output == VALID_REPLY and (result.tokens, len(transports.sent)) == (7, 1)


def test_the_project_policy_still_blocks_an_admitted_api_profile_before_the_transport(
        env, transports, tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "global.md"))
    project = project_dir(tmp_path, providers=("codex",))  # claude is not allowed
    profile = api("claude")
    qualify(env, profile)
    ports = bootstrap.local_ports(profile, env, NOW)

    with pytest.raises(AgentError) as denied:
        ports.run_agent("reviewer", "review", {"project": str(project), "changed_files": []})

    assert denied.value.category is ErrorCategory.POLICY
    assert transports.sent == []


# ---- the CLI path is unchanged ----------------------------------------------------------------

def test_the_cli_providers_are_unchanged():
    assert bootstrap.ADAPTERS == ("claude", "codex")
    assert bootstrap.API_PROVIDERS == {"claude": "anthropic", "codex": "openai",
                                       "gemini": "gemini"}
    bootstrap.check_adapter("claude")
    bootstrap.check_adapter("codex")
    with pytest.raises(AgentError) as missing:
        bootstrap.check_adapter("gemini")
    assert str(missing.value) == "no adapter for provider 'gemini' yet"
    assert missing.value.category is ErrorCategory.UNAVAILABLE


def test_a_claude_cli_profile_builds_what_it_built_and_touches_no_api_machinery(
        env, transports):
    cli = RunProfile("claude", "claude", "e2-v1")  # no record in the store, no key needed

    for ports in (bootstrap.local_ports(cli, {}, NOW), bootstrap.local_ports(None, {}, NOW),
                  bootstrap.local_ports(None), bootstrap.local_ports(cli)):
        assert isinstance(ports.agent, ClaudeAgent)
    assert transports.made == []
    assert bootstrap.local_ports(cli).profile == cli
    bootstrap.check_profile(cli, {}, NOW)


def test_a_cli_profile_without_an_adapter_is_refused_as_before():
    with pytest.raises(AgentError) as missing:
        bootstrap.local_ports(RunProfile("gemini", "antigravity", "e2-v1"))

    assert str(missing.value) == "no adapter for provider 'gemini' yet"


# ---- the self-test entrypoint flow, the store and the status ----------------------------------

def test_the_self_test_alone_never_admits_and_evals_complete_the_admission(env, transports,
                                                                          tmp_path):
    profile = api()
    fixture = qualification.build_fixture(tmp_path / "sandbox")
    store = bootstrap.qualification_store(env)

    result = qualification.qualify_self_test(profile, ReviewerClient(fixture), fixture, store, NOW)

    assert result.passed
    assert bootstrap.is_qualified(profile, env, NOW) is False
    with pytest.raises(AgentError):
        bootstrap.local_ports(profile, env, NOW)
    assert transports.made == []

    qualification.record_result(store, profile, "evals", True, NOW)

    assert bootstrap.is_qualified(profile, env, NOW) is True
    assert isinstance(bootstrap.local_ports(profile, env, NOW).agent, ApiReviewerAgent)
    assert not str(store.resolve()).startswith(str((tmp_path / "sandbox").resolve()))


def test_status_says_qualified_only_when_every_offered_alternative_is_admitted(
        chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    seen = []

    def spy(answer):
        def is_qualified(profile, env=None, now=None):
            seen.append(profile)
            return answer

        return is_qualified

    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)

    monkeypatch.setattr(bootstrap, "is_qualified", spy(True))
    assert call(capsys, "status", thread, ports=ports)["qualified"] is True
    assert seen == [RunProfile("codex", "codex", "e2-v1")]

    monkeypatch.setattr(bootstrap, "is_qualified", spy(False))
    assert call(capsys, "status", thread, ports=ports)["qualified"] is False


def test_status_without_alternatives_is_not_qualified(chosen, tmp_path, monkeypatch,  # noqa: F811
                                                      capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys, adapters=("claude",))
    monkeypatch.setattr(bootstrap, "is_qualified", lambda *args, **kwargs: True)

    out = call(capsys, "status", thread, ports=ports)

    assert out["alternatives"] == [] and out["qualified"] is False


def test_status_with_an_empty_store_is_still_not_qualified(chosen, tmp_path, monkeypatch,  # noqa: F811
                                                           capsys):
    ports, thread = paused(chosen, tmp_path, monkeypatch, capsys)

    assert call(capsys, "status", thread, ports=ports)["qualified"] is False
    assert not Path(bootstrap.qualification_store()).exists() or not any(
        bootstrap.qualification_store().iterdir())
