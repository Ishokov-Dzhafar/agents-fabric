"""The run profile: which provider, client, models and restrictions a run uses."""
import json

import pytest
from fake_agent import FakeAgent

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from infrastructure.llm import config
from infrastructure.local_ports import LocalPorts


def make_profile():
    return RunProfile(
        provider="gemini", client="api", endpoint="https://generativelanguage.googleapis.com",
        restrictions="e2-v1",
        roles={"po": RoleSettings("gemini-3.8-flash", "low"),
               "developer": RoleSettings("gemini-3.8-flash")})


def test_profile_converts_to_a_plain_json_dict():
    assert json.loads(json.dumps(make_profile().to_dict())) == {
        "provider": "gemini", "client": "api",
        "endpoint": "https://generativelanguage.googleapis.com", "restrictions": "e2-v1",
        "roles": {"po": {"model": "gemini-3.8-flash", "effort": "low"},
                  "developer": {"model": "gemini-3.8-flash", "effort": None}}}


def test_profile_survives_a_round_trip_through_json():
    profile = make_profile()

    assert RunProfile.from_dict(json.loads(json.dumps(profile.to_dict()))) == profile


def test_profile_without_an_endpoint_or_roles_is_valid():
    profile = RunProfile(provider="claude", client="claude", restrictions="e2-v1")

    assert profile.to_dict() == {"provider": "claude", "client": "claude", "endpoint": None,
                                 "restrictions": "e2-v1", "roles": {}}
    assert RunProfile.from_dict(profile.to_dict()) == profile


def test_profile_is_frozen():
    with pytest.raises(AttributeError):
        make_profile().provider = "codex"


def test_profile_does_not_mutate_when_the_source_dict_changes():
    data = make_profile().to_dict()
    profile = RunProfile.from_dict(data)
    data["roles"]["po"]["model"] = "other"

    assert profile.roles["po"].model == "gemini-3.8-flash"


CLAUDE = RunProfile(provider="claude", client="claude", restrictions="e2-v1")
OVERRIDES = ("ANTHROPIC_BASE_URL", "OPENAI_BASE_URL", "GOOGLE_GEMINI_BASE_URL", "GEMINI_BASE_URL",
             "DEEPSEEK_BASE_URL", "OLLAMA_HOST")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in OVERRIDES:
        monkeypatch.delenv(name, raising=False)


def declare(project, text):
    (project / "pyproject.toml").write_text(text)
    return project


def run_role(project, agent, profile=None):
    return LocalPorts(agent, profile).run_agent("po", "spec", {"project": str(project)})


def test_project_without_a_policy_keeps_claude_allowed(tmp_path):
    agent = FakeAgent(output={"summary": "done"})

    assert run_role(tmp_path, agent).output == {"summary": "done"}
    assert len(agent.calls) == 1


def test_project_with_other_settings_but_no_llm_policy_keeps_claude_allowed(tmp_path):
    declare(tmp_path, '[tool.factory]\nformat = ["ruff", "format"]\n')
    agent = FakeAgent(output={})

    run_role(tmp_path, agent)

    assert len(agent.calls) == 1


def test_provider_missing_from_the_policy_is_denied_before_the_agent_runs(tmp_path):
    declare(tmp_path, '[tool.factory.llm]\nproviders = ["codex"]\n')
    agent = FakeAgent(output={})

    with pytest.raises(AgentError, match="provider 'claude' is not allowed") as denied:
        run_role(tmp_path, agent)

    assert denied.value.category is ErrorCategory.POLICY
    assert agent.calls == []


def test_provider_listed_in_the_policy_is_allowed(tmp_path):
    declare(tmp_path, '[tool.factory.llm]\nproviders = ["codex", "claude"]\n')
    agent = FakeAgent(output={})

    run_role(tmp_path, agent)

    assert len(agent.calls) == 1


@pytest.mark.parametrize("text", [
    "[tool.factory.llm]\n",
    '[tool.factory.llm]\nproviders = "claude"\n',
    "[tool.factory.llm]\nproviders = [1]\n",
    '[tool.factory.llm]\nproviders = ["claude"]\nendpoints = "https://api.example.com"\n',
    "[tool.factory.llm\n",
    "[tool.factory]\nllm = 1\n",
])
def test_unreadable_policy_denies_the_run(tmp_path, text):
    declare(tmp_path, text)
    agent = FakeAgent(output={})

    with pytest.raises(AgentError, match="policy") as denied:
        run_role(tmp_path, agent)

    assert denied.value.category is ErrorCategory.POLICY
    assert agent.calls == []


def test_denied_provider_starts_no_process_and_reads_no_context(tmp_path, monkeypatch):
    from infrastructure.llm import claude, session

    started = []
    monkeypatch.setattr(claude, "run", lambda *args, **kwargs: started.append(args))
    monkeypatch.setattr(session, "load_context", lambda *args: started.append(args))
    declare(tmp_path, '[tool.factory.llm]\nproviders = ["codex"]\n')

    with pytest.raises(AgentError):
        LocalPorts().run_agent("po", "spec", {"project": str(tmp_path)})

    assert started == []


GEMINI = "https://generativelanguage.googleapis.com"
GEMINI_POLICY = f'[tool.factory.llm]\nproviders = ["gemini"]\nendpoints = ["{GEMINI}"]\n'


def gemini(endpoint):
    return RunProfile("gemini", "antigravity", "e2-v1", endpoint)


@pytest.mark.parametrize("endpoint", [
    GEMINI, GEMINI + "/", "HTTPS://GenerativeLanguage.GoogleAPIs.com:443",
    GEMINI + "/v1beta/models"])
def test_listed_endpoint_is_allowed(tmp_path, endpoint):
    declare(tmp_path, GEMINI_POLICY)
    agent = FakeAgent(output={})

    run_role(tmp_path, agent, gemini(endpoint))

    assert len(agent.calls) == 1


@pytest.mark.parametrize("endpoint", [
    "http://generativelanguage.googleapis.com",
    "https://evil.example.com",
    "https://generativelanguage.googleapis.com:8443",
    "https://generativelanguage.googleapis.com.evil.example.com",
    "https://generativelanguage.googleapis.com@evil.example.com",
    "https://user@generativelanguage.googleapis.com",
    "https://generativelanguage.googleapis.com:99999",
    "https://generativelanguage.googleapis.com?x=1",
    "ftp://generativelanguage.googleapis.com",
    "generativelanguage.googleapis.com",
])
def test_unlisted_endpoint_is_denied_before_the_agent_runs(tmp_path, endpoint):
    declare(tmp_path, GEMINI_POLICY)
    agent = FakeAgent(output={})

    with pytest.raises(AgentError, match="endpoint") as denied:
        run_role(tmp_path, agent, gemini(endpoint))

    assert denied.value.category is ErrorCategory.POLICY
    assert agent.calls == []


def test_endpoint_check_judges_a_redirect_target_like_any_endpoint():
    policy = config.Policy(("gemini",), (GEMINI + "/v1",))

    config.check_endpoint(policy, GEMINI + "/v1/models")
    for location in ("https://evil.example.com/v1", GEMINI + "/v10", GEMINI + "/v1/../admin",
                     GEMINI + "/other"):
        with pytest.raises(AgentError, match="endpoint"):
            config.check_endpoint(policy, location)


def test_client_setting_that_moves_claude_to_an_unlisted_endpoint_is_denied(tmp_path, monkeypatch):
    declare(tmp_path, '[tool.factory.llm]\nproviders = ["claude"]\n')
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://proxy.example.com")
    agent = FakeAgent(output={})

    with pytest.raises(AgentError, match="endpoint"):
        run_role(tmp_path, agent)

    assert agent.calls == []


def test_client_setting_that_moves_claude_to_a_listed_endpoint_is_allowed(tmp_path, monkeypatch):
    declare(tmp_path, '[tool.factory.llm]\nproviders = ["claude"]\n'
                      'endpoints = ["https://proxy.example.com"]\n')
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://proxy.example.com")
    agent = FakeAgent(output={})

    run_role(tmp_path, agent)

    assert len(agent.calls) == 1


def test_project_without_a_policy_ignores_client_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://proxy.example.com")
    agent = FakeAgent(output={})

    run_role(tmp_path, agent)

    assert len(agent.calls) == 1


@pytest.mark.parametrize("name", ["GOOGLE_GEMINI_BASE_URL", "GEMINI_BASE_URL"])
def test_client_setting_that_differs_from_the_profile_endpoint_is_denied(tmp_path, monkeypatch,
                                                                         name):
    declare(tmp_path, '[tool.factory.llm]\nproviders = ["gemini"]\n'
                      f'endpoints = ["{GEMINI}", "https://other.example.com"]\n')
    monkeypatch.setenv(name, "https://other.example.com")
    agent = FakeAgent(output={})

    with pytest.raises(AgentError, match="differs"):
        run_role(tmp_path, agent, gemini(GEMINI))

    assert agent.calls == []


def test_client_setting_equal_to_the_profile_endpoint_is_allowed(tmp_path, monkeypatch):
    declare(tmp_path, GEMINI_POLICY)
    monkeypatch.setenv("GEMINI_BASE_URL", GEMINI + "/")
    agent = FakeAgent(output={})

    run_role(tmp_path, agent, gemini(GEMINI))

    assert len(agent.calls) == 1


def test_client_setting_of_another_provider_is_ignored(tmp_path, monkeypatch):
    declare(tmp_path, GEMINI_POLICY)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://other.example.com")
    agent = FakeAgent(output={})

    run_role(tmp_path, agent, gemini(GEMINI))

    assert len(agent.calls) == 1


def test_empty_client_setting_is_ignored(tmp_path, monkeypatch):
    declare(tmp_path, GEMINI_POLICY)
    monkeypatch.setenv("GEMINI_BASE_URL", "")
    agent = FakeAgent(output={})

    run_role(tmp_path, agent, gemini(GEMINI))

    assert len(agent.calls) == 1


def test_check_run_reads_the_given_environment_instead_of_the_process_one():
    policy = config.Policy(("gemini",), (GEMINI,), declared=True)

    config.check_run(policy, gemini(GEMINI), {})
    with pytest.raises(AgentError, match="differs"):
        config.check_run(policy, gemini(GEMINI), {"GEMINI_BASE_URL": "https://other.example.com"})


LOCAL = "http://127.0.0.1:11434"


def ollama(endpoint=LOCAL, model="qwen3-coder:30b"):
    return RunProfile("ollama", "ollama", "e2-v1", endpoint,
                      {"developer": RoleSettings(model), "po": RoleSettings("llama3.3:70b")})


def allow_ollama(project, *endpoints):
    listed = ", ".join(f'"{endpoint}"' for endpoint in endpoints)
    declare(project, f'[tool.factory.llm]\nproviders = ["ollama"]\nendpoints = [{listed}]\n')


@pytest.mark.parametrize("endpoint", [LOCAL, "http://localhost:11434", "http://[::1]:11434"])
def test_local_ollama_route_that_is_listed_is_allowed(tmp_path, endpoint):
    allow_ollama(tmp_path, endpoint)
    agent = FakeAgent(output={})

    run_role(tmp_path, agent, ollama(endpoint))

    assert len(agent.calls) == 1


@pytest.mark.parametrize("endpoint", ["http://gpu.example.com:11434", "https://ollama.com",
                                      "http://0.0.0.0:11434", "http://192.168.1.5:11434"])
def test_ollama_route_that_is_not_local_is_denied_even_when_listed(tmp_path, endpoint):
    allow_ollama(tmp_path, endpoint)
    agent = FakeAgent(output={})

    with pytest.raises(AgentError, match="local") as denied:
        run_role(tmp_path, agent, ollama(endpoint))

    assert denied.value.category is ErrorCategory.POLICY
    assert agent.calls == []


def test_ollama_without_an_explicit_route_is_denied(tmp_path):
    allow_ollama(tmp_path, LOCAL)
    agent = FakeAgent(output={})

    with pytest.raises(AgentError, match="local"):
        run_role(tmp_path, agent, ollama(None))

    assert agent.calls == []


def test_local_ollama_route_that_is_not_listed_is_denied(tmp_path):
    allow_ollama(tmp_path, "http://127.0.0.1:9999")
    agent = FakeAgent(output={})

    with pytest.raises(AgentError, match="endpoint"):
        run_role(tmp_path, agent, ollama())

    assert agent.calls == []


@pytest.mark.parametrize("model", ["gpt-oss:120b-cloud", "qwen3-coder:480b-cloud", "kimi:cloud"])
def test_ollama_model_routed_to_the_cloud_is_denied(tmp_path, model):
    allow_ollama(tmp_path, LOCAL)
    agent = FakeAgent(output={})

    with pytest.raises(AgentError, match="cloud") as denied:
        run_role(tmp_path, agent, ollama(model=model))

    assert denied.value.category is ErrorCategory.POLICY
    assert agent.calls == []


@pytest.mark.parametrize("host", ["0.0.0.0:11434", "https://ollama.com", "gpu.example.com:11434"])
def test_ollama_host_setting_that_leaves_the_local_route_is_denied(tmp_path, monkeypatch, host):
    allow_ollama(tmp_path, LOCAL)
    monkeypatch.setenv("OLLAMA_HOST", host)
    agent = FakeAgent(output={})

    with pytest.raises(AgentError, match="differs"):
        run_role(tmp_path, agent, ollama())

    assert agent.calls == []


def test_ollama_host_setting_without_a_scheme_is_read_as_http(tmp_path, monkeypatch):
    allow_ollama(tmp_path, LOCAL)
    monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:11434")
    agent = FakeAgent(output={})

    run_role(tmp_path, agent, ollama())

    assert len(agent.calls) == 1


def test_endpoint_check_applies_the_default_port_of_the_scheme():
    policy = config.Policy(("gemini",), ("http://localhost", "https://api.example.com"))

    config.check_endpoint(policy, "http://localhost:80")
    config.check_endpoint(policy, "https://api.example.com:443")
    for url in ("http://localhost:81", "http://localhost:443", "https://api.example.com:80"):
        with pytest.raises(AgentError, match="endpoint"):
            config.check_endpoint(policy, url)


def test_endpoint_check_ignores_a_trailing_dot_of_the_host():
    policy = config.Policy(("gemini",), ("https://api.example.com",))

    config.check_endpoint(policy, "https://api.example.com./v1")


@pytest.mark.parametrize("url", [
    "https://api.example.com/v1/./x", "https://api.example.com/%2e%2e/x",
    "https://api.example.com\\@evil.example.com", "https://api.example.com/a b",
    "https://api.example.com/a\tb", "https://api.example.com/a\nb", " https://api.example.com"])
def test_endpoint_check_denies_ambiguous_urls(url):
    policy = config.Policy(("gemini",), ("https://api.example.com",))

    with pytest.raises(AgentError, match="endpoint"):
        config.check_endpoint(policy, url)


def test_policy_that_lists_an_unusable_endpoint_allows_nothing():
    policy = config.Policy(("gemini",), ("api.example.com", "ftp://api.example.com"))

    with pytest.raises(AgentError, match="endpoint"):
        config.check_endpoint(policy, "api.example.com")


def test_gemini_is_one_provider_with_two_clients():
    policy = config.Policy(("gemini",))

    assert config.resolve_profile(policy, provider="gemini") == RunProfile(
        "gemini", "antigravity", "e2-v1")
    assert config.resolve_profile(policy, provider="gemini",
                                  client="antigravity") == RunProfile(
        "gemini", "antigravity", "e2-v1")
    with pytest.raises(AgentError, match="no model declared"):  # the api client needs a model
        config.resolve_profile(policy, provider="gemini", client="api")


def test_a_client_of_another_provider_is_refused():
    with pytest.raises(AgentError, match="unknown client for this provider") as denied:
        config.resolve_profile(config.Policy(("codex",)), provider="codex", client="claude")

    assert denied.value.category is ErrorCategory.POLICY


@pytest.mark.parametrize("caller, expected", [
    ("claude", RunProfile("claude", "claude", "e2-v1")),
    ("codex", RunProfile("codex", "codex", "e2-v1")),
    ("gemini", RunProfile("gemini", "antigravity", "e2-v1")),
    ("deepseek", RunProfile("deepseek", "dsh", "e2-v1")),
])
def test_the_caller_names_the_provider_when_nothing_is_explicit(caller, expected):
    assert config.resolve_profile(config.Policy(("claude",)), caller=caller) == expected


def test_an_explicit_provider_beats_the_caller_and_keeps_its_own_client():
    profile = config.resolve_profile(config.Policy(("claude",)), provider="claude",
                                     caller="gemini")

    assert profile == RunProfile("claude", "claude", "e2-v1")


def test_an_explicit_client_applies_to_the_provider_of_the_caller():
    profile = config.resolve_profile(config.Policy(("claude",)), client="antigravity",
                                     caller="gemini")

    assert profile == RunProfile("gemini", "antigravity", "e2-v1")


@pytest.mark.parametrize("caller", ["", "Claude", " claude", "claude\n", "chatgpt", "ollama"])
def test_an_unknown_caller_is_refused_even_when_a_provider_is_explicit(caller):
    with pytest.raises(AgentError, match="unknown caller identity") as denied:
        config.resolve_profile(config.Policy(("claude",)), provider="claude", caller=caller)

    assert denied.value.category is ErrorCategory.POLICY


def test_without_a_choice_the_refusal_lists_the_allowed_providers():
    with pytest.raises(AgentError) as denied:
        config.resolve_profile(config.Policy(("codex", "gemini")))

    assert str(denied.value) == ("claude is not allowed by the project's policy "
                                 "(allowed: codex, gemini); choose one with --provider")
