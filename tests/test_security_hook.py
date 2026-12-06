"""The security hook rejects vulnerable Python through its normal entry point."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("package", ["orchestrator", "domain", "application", "infrastructure"])
def test_bandit_precommit_rejects_unsafe_code(tmp_path, package):
    (tmp_path / ".pre-commit-config.yaml").write_text(
        (REPO / ".pre-commit-config.yaml").read_text())
    (tmp_path / "venv").symlink_to(REPO / "venv", target_is_directory=True)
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
    environment["PRE_COMMIT_HOME"] = str(tmp_path / "pre-commit-cache")
    command = [sys.executable, "-m", "pre_commit", "run", "bandit", "--all-files"]
    safe = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True,
                          env=environment)
    assert safe.returncode == 0, safe.stdout + safe.stderr
    module.write_text("value = eval(input())\n")
    unsafe = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True,
                          env=environment)
    assert unsafe.returncode == 1, unsafe.stdout + unsafe.stderr
    assert "B307" in unsafe.stdout + unsafe.stderr


def test_precommit_rejects_log_confidentiality_regression(tmp_path):
    for name in ("orchestrator", "domain", "application", "infrastructure", "scripts", "agents",
                 "config", "tests", ".claude/hooks"):
        shutil.copytree(REPO / name, tmp_path / name,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in (".pre-commit-config.yaml", "pyproject.toml"):
        shutil.copyfile(REPO / name, tmp_path / name)
    (tmp_path / "venv").symlink_to(REPO / "venv", target_is_directory=True)
    for args in (["init", "-q"], ["add", "."]):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)
    environment = {key: value for key, value in os.environ.items()
                   if not key.startswith("GIT_")}
    environment["PRE_COMMIT_HOME"] = str(tmp_path / "pre-commit-cache")
    command = [sys.executable, "-m", "pre_commit", "run", "log-security", "--all-files"]
    safe = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True,
                          env=environment)
    assert safe.returncode == 0, safe.stdout + safe.stderr
    formatter = tmp_path / "infrastructure" / "logs.py"
    protected = formatter.read_text()
    vulnerable = protected.replace("safe.msg = metadata(record)",
                                   'safe.msg = metadata(record) + " " + record.getMessage()')
    assert vulnerable != protected
    formatter.write_text(vulnerable)
    unsafe = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True,
                            env=environment)
    assert unsafe.returncode == 1, unsafe.stdout + unsafe.stderr
    assert "confidential not in text" in unsafe.stdout + unsafe.stderr
