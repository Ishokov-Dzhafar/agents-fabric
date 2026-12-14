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


@pytest.fixture(autouse=True)
def factory_models(tmp_path, monkeypatch):
    """No test reads the factory's real config/llm-models.toml: the file lives in the test's
    tmp_path (absent unless the test writes it). `raising=False` only until the constant exists."""
    from infrastructure.llm import config
    path = tmp_path / "factory-models.toml"
    monkeypatch.setattr(config, "FACTORY_MODELS", path, raising=False)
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
