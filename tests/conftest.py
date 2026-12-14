import container_fake
import offline_guard
import pytest
from hypothesis import settings

settings.register_profile("project", max_examples=200, derandomize=True)
settings.load_profile("project")


@pytest.fixture(autouse=True)
def logs_dir(tmp_path_factory, monkeypatch):
    """No test writes into the repo's logs/; server subprocesses inherit the override."""
    path = tmp_path_factory.mktemp("logs")
    monkeypatch.setenv("FACTORY_LOGS_DIR", str(path))
    return path


# Modules that test the fail-closed rule itself: a CLI pair without a factory list is refused.
FAIL_CLOSED_MODULES = {"test_cli_fail_closed", "test_cli_model_policy", "test_cli_admission",
                       "test_factory_models", "test_ut11_codex_wiring"}


@pytest.fixture(autouse=True)
def factory_models(request, tmp_path, monkeypatch):
    """No test reads the factory's real config/llm-models.toml: the file lives in the test's
    tmp_path (absent unless the test writes it). A permissive default list is impractical (a list
    also needs FACTORY_MODEL and a qualification record), so outside FAIL_CLOSED_MODULES a pair
    without a list passes `check_cli_model`; a pair with a list is checked for real."""
    from infrastructure import bootstrap
    from infrastructure.llm import config
    path = tmp_path / "factory-models.toml"
    monkeypatch.setattr(config, "FACTORY_MODELS", path, raising=False)
    if request.module.__name__ not in FAIL_CLOSED_MODULES:
        real = config.check_cli_model

        def listed_only(policy, profile, env):
            if any(entry[:2] == (profile.provider, profile.client) for entry in policy.cli_models):
                real(policy, profile, env)

        monkeypatch.setattr(config, "check_cli_model", listed_only)
        monkeypatch.setattr(bootstrap, "check_cli_model", listed_only)
    return path


@pytest.fixture(autouse=True)
def container_runner(request, monkeypatch):
    """No test starts Docker: the container is replaced (tests/container_fake.py). Only
    test_container.py, which tests the real functions against a fake `docker`, keeps them."""
    if request.module.__name__ != "test_container":
        container_fake.install(monkeypatch)


@pytest.fixture(autouse=True, name="offline_guard")
def offline_guard_fixture(monkeypatch):
    """No test reaches a live model CLI, a credential store or the network (tests/offline_guard.py).
    A violation swallowed by the test still fails it at teardown."""
    for name in offline_guard.KEY_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    offline_guard.install(monkeypatch)
    yield
    leftover = offline_guard.take_violations()
    assert not leftover, f"offline guard violations: {leftover}"


@pytest.fixture(autouse=True)
def qualification_store_dir(tmp_path, monkeypatch):
    """No test writes a qualification record into the repo's .runs/ (tests that look at the
    store set their own FACTORY_QUALIFICATION_DIR)."""
    monkeypatch.setenv("FACTORY_QUALIFICATION_DIR", str(tmp_path / "qualification-default"))
