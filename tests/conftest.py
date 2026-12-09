import container_fake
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
def container_runner(request, monkeypatch):
    """No test starts Docker: the container is replaced (tests/container_fake.py). Only
    test_container.py, which tests the real functions against a fake `docker`, keeps them."""
    if request.module.__name__ != "test_container":
        container_fake.install(monkeypatch)
