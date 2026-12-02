import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("inherited_bin", [False, True])
def test_install_upgrades_pip_then_installs_project_and_dev_group(tmp_path, inherited_bin):
    tools = tmp_path / "tools"
    tools.mkdir()
    calls = tmp_path / "calls"
    python = tools / "python3"
    python.write_text('#!/bin/sh\n'
                      'printf "python3 %s\\n" "$*" >> "$SETUP_CALLS"\n'
                      'mkdir -p "$3/bin"\n'
                      'cp "$FAKE_PIP" "$3/bin/pip"\n')
    python.chmod(0o755)
    pip = tools / "pip"
    pip.write_text('#!/bin/sh\n'
                   'printf "pip %s\\n" "$*" >> "$SETUP_CALLS"\n')
    pip.chmod(0o755)
    environment = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}",
                   "SETUP_CALLS": str(calls), "FAKE_PIP": str(pip)}
    if inherited_bin:
        environment["MAKEFLAGS"] = f" -- BIN={tmp_path / 'outside'}"
    venv = tmp_path / "venv"
    subprocess.run(["make", "install", f"VENV={venv}", f"BIN={venv / 'bin'}"],
                   cwd=REPO, env=environment, check=True, capture_output=True, text=True)
    assert calls.read_text().splitlines() == [
        f"python3 -m venv {venv}",
        "pip install -U pip",
        "pip install -e . --group dev",
    ]
