"""EC-01: an unallowed profile or an unsupported provider/model stops before any model request."""
import pytest
from fake_llm import FakeLLMAdapter

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from infrastructure.llm import config

SUPPORTED = frozenset({("claude", "claude-supported-1"), ("codex", "gpt-supported-1")})


def profile(provider="claude", model="claude-supported-1", role="reviewer"):
    return RunProfile(provider, "api", "e2-v1", roles={role: RoleSettings(model)})


def test_a_supported_provider_and_model_pass():
    assert config.check_capability(profile(), "reviewer", SUPPORTED) is None
    assert config.check_capability(
        profile("codex", "gpt-supported-1"), "reviewer", SUPPORTED) is None


@pytest.mark.parametrize("bad", [
    profile(model="claude-other"),                       # supported provider, unknown model
    profile("codex", "claude-supported-1"),              # model of another provider
    profile("gemini", "gpt-supported-1"),                # provider without a structured driver
    RunProfile("claude", "api", "e2-v1"),                # no model for the role
    profile(role="po"),                                  # model set only for another role
])
def test_an_unsupported_combination_is_a_safe_configuration_error(bad):
    with pytest.raises(AgentError) as denied:
        config.check_capability(bad, "reviewer", SUPPORTED)

    assert denied.value.category is ErrorCategory.POLICY


def test_nothing_is_supported_unless_declared():
    with pytest.raises(AgentError):
        config.check_capability(profile(), "reviewer", frozenset())


def test_the_error_does_not_echo_the_model_or_the_endpoint():
    bad = RunProfile("claude", "api", "e2-v1", endpoint="https://secret-host.example/v1",
                     roles={"reviewer": RoleSettings("model-with-private-name")})

    with pytest.raises(AgentError) as denied:
        config.check_capability(bad, "reviewer", SUPPORTED)

    assert "private-name" not in str(denied.value) and "secret-host" not in str(denied.value)


def test_a_denied_profile_makes_no_model_request(tmp_path):
    from infrastructure.local_ports import LocalPorts

    (tmp_path / "pyproject.toml").write_text('[tool.factory.llm]\nproviders = ["claude"]\n')
    model = FakeLLMAdapter([])

    class Agent:
        def run_agent(self, role, stage, context):
            model.complete([], {}, [], 1.0)

    denied = RunProfile("codex", "api", "e2-v1", roles={"reviewer": RoleSettings("gpt-x")})
    with pytest.raises(AgentError) as error:
        LocalPorts(Agent(), denied).run_agent("reviewer", "review", {"project": str(tmp_path)})

    assert error.value.category is ErrorCategory.POLICY
    assert model.requests == []
