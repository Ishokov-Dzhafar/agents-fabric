"""The security hook rejects vulnerable Python through its normal entry point."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def pre_commit_home():
    return Path(os.environ.get("PRE_COMMIT_HOME", REPO / ".context_cache" / "pre-commit")).resolve()


@pytest.mark.parametrize("package", ["orchestrator", "domain", "application", "infrastructure"])
def test_bandit_precommit_rejects_unsafe_code(tmp_path, package, pre_commit_home):
    (tmp_path / ".pre-commit-config.yaml").write_text(
        (REPO / ".pre-commit-config.yaml").read_text())
    source = tmp_path / package
    for name in ("orchestrator", "domain", "application", "infrastructure", "scripts"):
        (tmp_path / name).mkdir()
    (tmp_path / ".claude" / "hooks").mkdir(parents=True)
    module = source / "example.py"
    module.write_text("value = 1\n")
    for args in (["init", "-q"], ["add", "."]):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)
    environment = {key: value for key, value in os.environ.items()
                   if not key.startswith("GIT_")}
    environment["PRE_COMMIT_HOME"] = str(pre_commit_home)
    environment.pop("VIRTUAL_ENV", None)
    command = [sys.executable, "-m", "pre_commit", "run", "bandit", "--all-files"]
    safe = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True,
                          env=environment)
    assert safe.returncode == 0, safe.stdout + safe.stderr
    module.write_text("value = eval(input())\n")
    unsafe = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True,
                          env=environment)
    assert unsafe.returncode == 1, unsafe.stdout + unsafe.stderr
    assert "B307" in unsafe.stdout + unsafe.stderr


@pytest.mark.parametrize("original, replacement, failure", [
    ("safe.msg = metadata(record)",
     'safe.msg = metadata(record) + " " + record.getMessage()', "confidential not in text"),
    ('"application/graph.py"', '"orchestrator/graph.py"',
     "test_cli_error_keeps_layered_source_locations_without_confidential_details"),
])
def test_precommit_rejects_logging_regression(
        tmp_path, pre_commit_home, original, replacement, failure):
    for name in ("orchestrator", "domain", "application", "infrastructure", "scripts", "agents",
                 "config", "tests", ".claude/hooks"):
        shutil.copytree(REPO / name, tmp_path / name,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in (".pre-commit-config.yaml", "pyproject.toml"):
        shutil.copyfile(REPO / name, tmp_path / name)
    for args in (["init", "-q"], ["add", "."]):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)
    environment = {key: value for key, value in os.environ.items()
                   if not key.startswith("GIT_")}
    environment["PRE_COMMIT_HOME"] = str(pre_commit_home)
    environment.pop("VIRTUAL_ENV", None)
    command = [sys.executable, "-m", "pre_commit", "run", "log-security", "--all-files"]
    safe = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True,
                          env=environment)
    assert safe.returncode == 0, safe.stdout + safe.stderr
    formatter = tmp_path / "infrastructure" / "logs.py"
    protected = formatter.read_text()
    vulnerable = protected.replace(original, replacement)
    assert vulnerable != protected
    formatter.write_text(vulnerable)
    unsafe = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True,
                            env=environment)
    assert unsafe.returncode == 1, unsafe.stdout + unsafe.stderr
    assert failure in unsafe.stdout + unsafe.stderr
