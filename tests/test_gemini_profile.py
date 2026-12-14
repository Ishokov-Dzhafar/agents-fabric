"""Gemini API as a saved-run client (E5 task 31): config, admission, bootstrap and the pause.

Design these tests pin (proposals, see the QA report), mirroring tests/test_api_profile_config.py
and tests/test_api_bootstrap.py for `claude/api` and `codex/api`:

- The provider id stays `gemini`; the CLIENT says which access it is: `RunProfile("gemini",
  "api", ...)` is the Gemini API (key GEMINI_API_KEY), `RunProfile("gemini", "antigravity", ...)`
  stays the CLI and stays the usual client. `config.CLIENTS["gemini"] == ("antigravity", "api")`
  already holds today and must not change.
- `config.API_PROVIDERS == ("claude", "codex", "gemini")`: a profile of the api client of these
  providers must carry exactly the reviewer role with a model the project declared
  (`[tool.factory.llm.models.gemini.api] reviewer = "<model>"`). A Gemini model name must also
  match the safe pattern `[a-z0-9][a-z0-9.-]{0,63}` (no ".."), refused as POLICY when the policy
  loads, because the name goes into the URL path.
- `bootstrap.API_PROVIDERS == {"claude": "anthropic", "codex": "openai", "gemini": "gemini"}`;
  `bootstrap.make_transport` is looked up on the bootstrap module with ("gemini", env); the
  adapter is `GeminiApiAdapter(model, transport)`; `bootstrap.ADAPTERS` stays `("claude",)`.
- The saved profile of a Gemini API run has endpoint None, like the other API profiles: the
  fixed Google host lives in the transport, which refuses any other url. The free tier is a
  property of the key and the project at Google; the factory cannot see it (task 27 is a manual
  confirmation), so there is no tier field to test: "unknown tier / changed project" is not
  representable in the profile and is not tested here.
- Quota exhaustion is the ordinary LIMIT category: `run_operation` retries a transient 429 within
  its shared budget (1 try + 2 retries, nothing more), the graph pauses the run with
  `waiting_provider` (application/graph.py PAUSING), the state is saved, `status` offers the
  allowed alternatives and nothing switches provider by itself.
"""
import json
from datetime import UTC, datetime

import pytest
from llm_conformance import VALID_REPLY
from test_api_bootstrap import INCOMPLETE, NOT_QUALIFIED, qualify
from test_orchestrator_cli import LIMIT, FakePorts, call, to_end
from test_provider_qualification import ReviewerClient

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from infrastructure import bootstrap
from infrastructure.llm import config, qualification
from infrastructure.llm.api_reviewer import ApiReviewerAgent
from infrastructure.llm.errors import PHRASES
from infrastructure.llm.gemini_api import GeminiApiAdapter
from infrastructure.local_ports import LocalPorts

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
MODEL = "gemini-3.8-flash"
KEY = "AIzaSy-FAKE-profile-test-key"
MODELS = f'\n[tool.factory.llm.models.gemini.api]\nreviewer = "{MODEL}"\n'
OTHER_MODELS = (MODELS + '\n[tool.factory.llm.models.claude.api]\nreviewer = "claude-m-1"\n'
                '\n[tool.factory.llm.models.codex.api]\nreviewer = "gpt-m-1"\n')


def project(tmp_path, body=MODELS, providers=("claude", "codex", "gemini")):
    root = tmp_path / "project"
    (root / "app").mkdir(parents=True, exist_ok=True)
    (root / "app/core.py").write_text("x = 1\n")
    (root / "AGENTS.md").write_text("P-RULES")
    listed = ", ".join(f'"{name}"' for name in providers)
    (root / "pyproject.toml").write_text(f"[tool.factory.llm]\nproviders = [{listed}]\n{body}")
    (tmp_path / "global.md").write_text("G-RULES")
    return root


def gemini(model=MODEL, roles=None):
    return RunProfile("gemini", "api", "e2-v1",
                      roles={"reviewer": RoleSettings(model)} if roles is None else roles)


def policy_of(tmp_path, body=MODELS, providers=("claude", "codex", "gemini")):
    return config.load_policy(project(tmp_path, body, providers))


# ---- config ----------------------------------------------------------------------------------

def test_gemini_keeps_its_cli_client_first_and_has_the_api_client():
    assert config.CLIENTS["gemini"] == ("antigravity", "api")
    assert config.API_PROVIDERS == ("claude", "codex", "gemini")


def test_the_usual_client_of_gemini_is_still_the_cli_one_and_carries_no_model(tmp_path):
    policy = policy_of(tmp_path)

    profile = config.resolve_profile(policy, provider="gemini")

    assert profile == RunProfile("gemini", "antigravity", "e2-v1") and profile.roles == {}
    assert config.check_run(policy, profile, env={}) is None


def test_an_api_profile_carries_the_reviewer_model_declared_by_the_project(tmp_path):
    policy = policy_of(tmp_path)

    profile = config.resolve_profile(policy, provider="gemini", client="api")

    assert profile == RunProfile("gemini", "api", "e2-v1", None,
                                 {"reviewer": RoleSettings(MODEL)})
    assert config.check_run(policy, profile, env={}) is None


def test_the_caller_identity_with_an_explicit_api_client_gets_the_declared_gemini_model(
        tmp_path):
    assert config.resolve_profile(policy_of(tmp_path), client="api", caller="gemini") == gemini()


def test_declaring_gemini_models_does_not_change_the_other_api_profiles(tmp_path):
    policy = policy_of(tmp_path, OTHER_MODELS)

    assert config.resolve_profile(policy, provider="claude", client="api").roles == {
        "reviewer": RoleSettings("claude-m-1")}
    assert config.resolve_profile(policy, provider="codex", client="api").roles == {
        "reviewer": RoleSettings("gpt-m-1")}
    assert config.resolve_profile(policy, provider="gemini", client="api").roles == {
        "reviewer": RoleSettings(MODEL)}


@pytest.mark.parametrize("body", [
    "",                                                                 # no models at all
    '[tool.factory.llm.models.claude.api]\nreviewer = "m"\n',           # another provider only
    '[tool.factory.llm.models.gemini.api]\n',                           # the client, no role
])
def test_an_api_client_without_a_declared_gemini_model_is_a_policy_error(tmp_path, body):
    with pytest.raises(AgentError) as denied:
        config.resolve_profile(policy_of(tmp_path, body), provider="gemini", client="api")

    assert denied.value.category is ErrorCategory.POLICY


def test_check_run_refuses_a_gemini_api_profile_the_project_did_not_declare(tmp_path):
    policy = policy_of(tmp_path, OTHER_MODELS)
    for bad in (gemini("gemini-other"),                              # another model
                gemini("claude-m-1"),                                # the model of a provider
                gemini(roles={}),                                    # no reviewer model: the
                gemini(roles={"po": RoleSettings(MODEL)}),           # shape the old tests used
                gemini(roles={"reviewer": RoleSettings(MODEL),
                              "developer": RoleSettings(MODEL)}),    # roles it cannot run
                RunProfile("claude", "api", "e2-v1", None, {"reviewer": RoleSettings(MODEL)})):
        with pytest.raises(AgentError) as denied:
            config.check_run(policy, bad, env={})

        assert denied.value.category is ErrorCategory.POLICY


def test_a_gemini_profile_restored_with_another_model_is_refused_not_trusted(tmp_path):
    policy = policy_of(tmp_path)
    restored = RunProfile.from_dict(gemini().to_dict() | {"roles": {
        "reviewer": {"model": "model-from-elsewhere", "effort": None}}})

    with pytest.raises(AgentError) as denied:
        config.check_run(policy, restored, env={})

    assert denied.value.category is ErrorCategory.POLICY


def test_the_refusal_names_neither_the_model_nor_the_endpoint(tmp_path):
    bad = RunProfile("gemini", "api", "e2-v1", "https://secret-host.example/v1",
                     {"reviewer": RoleSettings("model-with-private-name")})

    with pytest.raises(AgentError) as denied:
        config.check_run(policy_of(tmp_path), bad, env={})

    assert "private" not in str(denied.value) and "secret-host" not in str(denied.value)
    assert MODEL not in str(denied.value)


def test_models_alone_do_not_allow_the_provider(tmp_path):
    policy = policy_of(tmp_path, providers=("claude",))

    with pytest.raises(AgentError) as denied:
        config.check_run(policy, gemini(), env={})

    assert denied.value.category is ErrorCategory.POLICY


@pytest.mark.parametrize("model", [
    "../x", "gemini/flash", "models/gemini", "Gemini-Flash", "gemini flash", "gemini:flash",
    "gemini?key=1", "a..b", ".x", "x" * 65, "gemini_flash"])
def test_a_gemini_model_that_cannot_be_a_url_path_segment_is_refused_when_the_policy_loads(
        tmp_path, model):
    with pytest.raises(AgentError) as denied:
        policy_of(tmp_path, f'[tool.factory.llm.models.gemini.api]\nreviewer = "{model}"\n')

    assert denied.value.category is ErrorCategory.POLICY


@pytest.mark.parametrize("body", [
    '[tool.factory.llm.models.gemini.antigravity]\nreviewer = "m"\n',   # not an API client
    '[tool.factory.llm.models.gemini.api]\ndeveloper = "m"\n',          # a role it cannot run
    '[tool.factory.llm.models.gemini.api]\nreviewer = 1\n',
    '[tool.factory.llm.models.gemini.api]\nreviewer = ""\n',
])
def test_a_malformed_gemini_model_declaration_is_a_policy_error(tmp_path, body):
    with pytest.raises(AgentError) as denied:
        policy_of(tmp_path, body)

    assert denied.value.category is ErrorCategory.POLICY


@pytest.mark.parametrize("name", ["GEMINI_MODEL", "GOOGLE_MODEL", "FACTORY_MODEL", "MODEL"])
def test_no_environment_setting_chooses_or_changes_the_gemini_model(tmp_path, monkeypatch, name):
    monkeypatch.setenv(name, "model-from-the-environment")
    for stray in ("GEMINI_BASE_URL", "GOOGLE_GEMINI_BASE_URL"):
        monkeypatch.delenv(stray, raising=False)
    policy = policy_of(tmp_path)

    profile = config.resolve_profile(policy, provider="gemini", client="api")

    assert profile.roles == {"reviewer": RoleSettings(MODEL)}
    assert config.check_run(policy, profile) is None


@pytest.mark.parametrize("name", ["GEMINI_BASE_URL", "GOOGLE_GEMINI_BASE_URL"])
def test_a_base_url_setting_cannot_redirect_a_gemini_api_run_past_the_policy(tmp_path, name):
    policy = policy_of(tmp_path)

    with pytest.raises(AgentError) as denied:
        config.check_run(policy, gemini(), env={name: "https://evil.example"})

    assert denied.value.category is ErrorCategory.POLICY and "evil" not in str(denied.value)


# ---- bootstrap: admission and building -------------------------------------------------------

@pytest.fixture
def env(tmp_path):
    return {"GEMINI_API_KEY": KEY, "FACTORY_RUNS_DIR": str(tmp_path / "runs")}


@pytest.fixture
def transports(monkeypatch):
    """Replaces the real transport factory: `made` lists (provider, env), `sent` the bodies."""
    state = type("State", (), {"made": [], "sent": [], "answer": None})()

    def make_transport(provider, env):
        state.made.append((provider, dict(env)))

        def transport(*, url, headers, body, timeout):
            state.sent.append({"url": url, "headers": headers, "body": json.loads(body)})
            if state.answer is not None:
                return state.answer
            parts = [{"text": json.dumps(VALID_REPLY)}]
            answer = {"candidates": [{"finishReason": "STOP",
                                      "content": {"role": "model", "parts": parts}}],
                      "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 4}}
            return 200, {}, json.dumps(answer).encode()

        return transport

    monkeypatch.setattr(bootstrap, "make_transport", make_transport)
    return state


def test_the_bootstrap_providers_say_where_gemini_goes_and_the_cli_adapters_are_unchanged():
    assert bootstrap.API_PROVIDERS == {"claude": "anthropic", "codex": "openai",
                                       "gemini": "gemini"}
    assert bootstrap.ADAPTERS == ("claude", "codex")


@pytest.mark.parametrize("records, message", [
    ({}, NOT_QUALIFIED),
    ({"kinds": ("self_test",)}, INCOMPLETE),
    ({"kinds": ("evals",)}, INCOMPLETE),
    ({"passed": False}, INCOMPLETE)])
def test_a_missing_failed_or_partial_qualification_blocks_gemini_before_any_transport(
        env, transports, records, message):
    profile = gemini()
    if records:
        qualify(env, profile, **records)

    with pytest.raises(AgentError) as blocked:
        bootstrap.local_ports(profile, env, NOW)

    assert blocked.value.category is ErrorCategory.POLICY and str(blocked.value) == message
    assert transports.made == [] and transports.sent == []


def test_the_record_of_another_client_or_model_does_not_admit_the_gemini_api_profile(
        env, transports):
    qualify(env, gemini("gemini-other"))
    qualify(env, RunProfile("gemini", "antigravity", "e2-v1"))
    qualify(env, RunProfile("claude", "api", "e2-v1", roles={"reviewer": RoleSettings(MODEL)}))

    with pytest.raises(AgentError):
        bootstrap.local_ports(gemini(), env, NOW)

    assert transports.made == []


def test_a_profile_without_a_reviewer_model_is_a_policy_error_before_any_transport(
        env, transports):
    bare, only_po = RunProfile("gemini", "api", "e2-v1"), gemini(roles={"po": RoleSettings(MODEL)})
    for profile in (bare, only_po):
        qualify(env, profile)
        with pytest.raises(AgentError) as blocked:
            bootstrap.local_ports(profile, env, NOW)
        assert blocked.value.category is ErrorCategory.POLICY
    assert transports.made == []


def test_the_reviewer_only_self_test_alone_never_admits_and_evals_complete_the_admission(
        env, transports, tmp_path):
    profile = gemini()
    fixture = qualification.build_fixture(tmp_path / "sandbox")
    store = bootstrap.qualification_store(env)
    client = ReviewerClient(fixture)

    result = qualification.qualify_self_test(profile, client, fixture, store, NOW)

    assert result.passed and client.roles == ["reviewer"]
    assert bootstrap.is_qualified(profile, env, NOW) is False
    with pytest.raises(AgentError):
        bootstrap.local_ports(profile, env, NOW)
    assert transports.made == []

    qualification.record_result(store, profile, "evals", True, NOW)

    assert bootstrap.is_qualified(profile, env, NOW) is True
    assert isinstance(bootstrap.local_ports(profile, env, NOW).agent, ApiReviewerAgent)


def test_an_admitted_gemini_profile_builds_the_api_reviewer_agent_with_the_key_in_the_env_only(
        env, transports):
    profile = gemini("the-model")
    qualify(env, profile)

    ports = bootstrap.local_ports(profile, env, NOW)

    assert isinstance(ports, LocalPorts) and ports.profile == profile
    assert isinstance(ports.agent, ApiReviewerAgent)
    assert isinstance(ports.agent.adapter, GeminiApiAdapter)
    assert ports.agent.adapter.model == "the-model"
    assert [(name, e["GEMINI_API_KEY"]) for name, e in transports.made] == [("gemini", KEY)]
    assert KEY not in repr(ports.agent) and KEY not in repr(vars(ports.agent.adapter))


@pytest.mark.parametrize("provider", ["deepseek", "ollama"])
def test_an_api_client_of_a_provider_with_no_driver_still_has_no_adapter(
        env, transports, provider):
    profile = RunProfile(provider, "api", "e2-v1", roles={"reviewer": RoleSettings("m")})
    qualify(env, profile)

    with pytest.raises(AgentError) as blocked:
        bootstrap.local_ports(profile, env, NOW)

    assert blocked.value.category is ErrorCategory.UNAVAILABLE
    assert transports.made == []


def test_the_antigravity_cli_profile_touches_no_api_machinery(env, transports):
    cli = RunProfile("gemini", "antigravity", "e2-v1")

    with pytest.raises(AgentError) as missing:  # no CLI adapter for Gemini, as before
        bootstrap.local_ports(cli, env, NOW)

    assert missing.value.category is ErrorCategory.UNAVAILABLE
    assert str(missing.value) == "no adapter for provider 'gemini' yet"
    assert transports.made == []


# ---- roles ----------------------------------------------------------------------------------

REVIEW = {"spec_path": "specs/f.md", "task": {"path": "tasks/1.md"}, "report": None,
          "mutation_score": None, "changed_files": ["app/core.py"], "diff": "+x\n"}


def admitted_ports(env, transports, tmp_path, monkeypatch, providers=("claude", "codex", "gemini")):
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "global.md"))
    root = project(tmp_path, providers=providers)
    profile = gemini()
    qualify(env, profile)
    return bootstrap.local_ports(profile, env, NOW), root


def test_other_roles_and_stages_are_refused_before_any_transport_call_and_review_runs(
        env, transports, tmp_path, monkeypatch):
    ports, root = admitted_ports(env, transports, tmp_path, monkeypatch)

    for role, stage in [("po", "spec"), ("qa", "tests"), ("developer", "code"),
                        ("reviewer", "spec")]:
        with pytest.raises(AgentError) as refused:
            ports.run_agent(role, stage, {"project": str(root)})
        assert refused.value.category is ErrorCategory.POLICY
    assert transports.sent == []

    result = ports.run_agent("reviewer", "review", {"project": str(root), **REVIEW})

    assert result.output == VALID_REPLY and (result.tokens, len(transports.sent)) == (7, 1)
    request = transports.sent[0]
    assert request["url"].endswith(f"/v1beta/models/{MODEL}:generateContent")
    assert "x-goog-api-key" not in {k.lower() for k in request["headers"]}
    assert KEY not in json.dumps(request["body"])
    declared = [d["name"] for t in request["body"]["tools"] for d in t["functionDeclarations"]]
    assert declared == ["list_project_files", "read_project_file"]


def test_the_project_policy_still_blocks_an_admitted_gemini_profile_before_the_transport(
        env, transports, tmp_path, monkeypatch):
    ports, root = admitted_ports(env, transports, tmp_path, monkeypatch,
                                 providers=("claude", "codex"))  # gemini is not allowed

    with pytest.raises(AgentError) as denied:
        ports.run_agent("reviewer", "review", {"project": str(root), **REVIEW})

    assert denied.value.category is ErrorCategory.POLICY
    assert transports.sent == []


# ---- quota exhaustion -------------------------------------------------------------------------

def test_a_free_tier_quota_error_raises_limit_after_exactly_the_shared_retry_budget(
        env, transports, tmp_path, monkeypatch):
    transports.answer = (429, {"retry-after": "3"}, json.dumps({"error": {
        "code": 429, "status": "RESOURCE_EXHAUSTED", "message": "LEAKED-quota-text"}}).encode())
    ports, root = admitted_ports(env, transports, tmp_path, monkeypatch)
    waits = []
    ports.agent.sleep = waits.append  # no real waiting

    with pytest.raises(AgentError) as quota:
        ports.run_agent("reviewer", "review", {"project": str(root), **REVIEW})

    assert quota.value.category is ErrorCategory.LIMIT and quota.value.api_error_status == 429
    assert len(transports.sent) == 3 and waits == [3.0, 3.0]  # 1 try + 2 retries, then stop
    assert "LEAKED" not in str(quota.value) and KEY not in str(quota.value)
    assert [name for name, _ in transports.made] == ["gemini"]  # no other provider was built


def test_a_quota_error_pauses_the_saved_run_and_offers_alternatives_but_switches_nothing(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    for name in ("GEMINI_BASE_URL", "GOOGLE_GEMINI_BASE_URL", "FACTORY_CALLER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)  # a developer machine may set it
    monkeypatch.setattr(bootstrap, "ADAPTERS", ("claude", "codex"))
    root = project(tmp_path)
    ports = FakePorts(agents={("reviewer", "review"): [LIMIT] * 3})
    thread = call(capsys, "start", "--provider", "gemini", "--client", "api", str(root), "short",
                  "make it", ports=ports)["thread"]

    out = to_end(capsys, ports, thread)

    assert out["status"] == "waiting_provider" and out["reason"] == "provider limit"
    assert out["alternatives"] == ["claude", "codex"]  # allowed by the policy, never gemini
    assert out["message"] == PHRASES[ErrorCategory.LIMIT]
    saved = bootstrap.saved_state(thread)
    assert saved["profile"] == gemini().to_dict()  # the state is saved, the provider unchanged
    assert saved["pause_category"] == "limit" and saved["status"] == "waiting_provider"
    assert KEY not in json.dumps(saved, default=str) and KEY not in json.dumps(out)
    calls_before = list(ports.calls)
    assert call(capsys, "status", thread, ports=ports)["status"] == "waiting_provider"
    assert ports.calls == calls_before  # asking switches and runs nothing


def test_alternatives_are_only_what_the_project_allows_so_no_paid_provider_is_added(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    for name in ("GEMINI_BASE_URL", "GOOGLE_GEMINI_BASE_URL", "FACTORY_CALLER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(bootstrap, "ADAPTERS", ("claude", "codex"))
    root = project(tmp_path, providers=("codex", "gemini"))
    ports = FakePorts(agents={("reviewer", "review"): [LIMIT] * 3})
    thread = call(capsys, "start", "--provider", "gemini", "--client", "api", str(root), "short",
                  "make it", ports=ports)["thread"]

    assert to_end(capsys, ports, thread)["alternatives"] == ["codex"]
