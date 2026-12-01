import pytest


@pytest.fixture(autouse=True)
def logs_dir(tmp_path_factory, monkeypatch):
    """No test writes into the repo's logs/; server subprocesses inherit the override."""
    path = tmp_path_factory.mktemp("logs")
    monkeypatch.setenv("FACTORY_LOGS_DIR", str(path))
    return path
