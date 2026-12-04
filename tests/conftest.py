import pytest
from hypothesis import settings

settings.register_profile("project", max_examples=150, derandomize=False)
settings.load_profile("project")


@pytest.fixture(autouse=True)
def logs_dir(tmp_path_factory, monkeypatch):
    """No test writes into the repo's logs/; server subprocesses inherit the override."""
    path = tmp_path_factory.mktemp("logs")
    monkeypatch.setenv("FACTORY_LOGS_DIR", str(path))
    return path
