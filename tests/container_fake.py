"""Test stand-in for the Docker boundary (container.run_container and container.image_ready).

It runs the container command with the host's python, so tests that need real pytest results
still get them. Production code never does this: it only calls the container.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from infrastructure import container


def run_container(image, app, tests, out, cmd, timeout):
    """Code and tests merged in one folder (WORKDIR /app plus /tests); /tests and /out mapped."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "work"
        shutil.copytree(app, work, symlinks=True)
        shutil.copytree(tests, work, symlinks=True, dirs_exist_ok=True)
        argv = [sys.executable if part == "python" else
                part.replace("/tests", str(work)).replace("/out", str(out)) for part in cmd]
        env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
        try:
            proc = subprocess.run(argv, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            return container.Result(None, True)
        return container.Result(proc.returncode, False)


def image_ready(project, image, dockerfile=None):
    """The image is always there."""


def install(monkeypatch=None):
    """Replace the two functions; with a monkeypatch the change is undone after the test."""
    for name, fake in (("run_container", run_container), ("image_ready", image_ready)):
        if monkeypatch:
            monkeypatch.setattr(container, name, fake)
        else:
            setattr(container, name, fake)
