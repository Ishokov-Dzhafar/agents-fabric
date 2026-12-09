"""Test stand-in for the Docker boundary (container.run_container and container.image_ready).

It runs the container command with the host's python, so tests that need real pytest results
still get them. Production code never does this: it only calls the container.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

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


class MutationRun:
    """Stands in for run_container where the command is the mutation script: it notes what it
    got (the files are listed while the folders still exist) and writes a canned /out/mutation.json
    instead of running mutmut. `raw` is written as it is; `write(out)` may add anything else."""

    def __init__(self, report=None, raw=None, timed_out=False, write=None):
        self.report, self.raw, self.timed_out, self.write = report, raw, timed_out, write
        self.calls = []

    def __call__(self, image, app, tests, out, cmd, timeout):
        def files(folder):
            return sorted(str(p.relative_to(folder)) for p in Path(folder).rglob("*")
                          if p.is_file())
        self.calls.append(SimpleNamespace(
            image=image, cmd=list(cmd), timeout=timeout, app=files(app), tests=files(tests),
            scripts={name: (Path(tests) / name).read_text() for name in files(tests)
                     if name.endswith("mutation_in_container.py")}))
        if self.timed_out:
            return container.Result(None, True)
        if self.write:
            self.write(Path(out))
        if self.raw is not None:
            (Path(out) / "mutation.json").write_bytes(self.raw)
        elif self.report is not None:
            (Path(out) / "mutation.json").write_text(json.dumps(self.report))
        return container.Result(0, False)


class HooksRun:
    """Stands in for run_container where the command is the hooks script: it notes what it got
    and writes a canned /out/hooks.json. `raw` is written as it is."""

    def __init__(self, report=None, raw=None, timed_out=False):
        self.report, self.raw, self.timed_out = report, raw, timed_out
        self.calls = []

    def __call__(self, image, app, tests, out, cmd, timeout):
        def files(folder):
            return sorted(str(p.relative_to(folder)) for p in Path(folder).rglob("*")
                          if p.is_file())
        self.calls.append(SimpleNamespace(image=image, cmd=list(cmd), timeout=timeout,
                                          app=files(app), tests=files(tests)))
        if self.timed_out:
            return container.Result(None, True)
        if self.raw is not None:
            (Path(out) / "hooks.json").write_bytes(self.raw)
        elif self.report is not None:
            (Path(out) / "hooks.json").write_text(json.dumps(self.report))
        return container.Result(0, False)


class ProbeRun:
    """Stands in for run_container where the command is scripts/container_probe.py: it notes what
    it got and writes a canned /out/probe.json (and the planted symlink unless `plant` is False).
    `raw` is written as it is."""

    def __init__(self, report=None, raw=None, timed_out=False, plant=True):
        self.report, self.raw, self.timed_out, self.plant = report, raw, timed_out, plant
        self.calls = []

    def __call__(self, image, app, tests, out, cmd, timeout):
        self.calls.append(SimpleNamespace(
            image=image, cmd=list(cmd), timeout=timeout,
            tests=sorted(p.name for p in Path(tests).iterdir())))
        if self.timed_out:
            return container.Result(None, True)
        if self.plant:
            (Path(out) / "planted.json").symlink_to("/etc/passwd")
        if self.raw is not None:
            (Path(out) / "probe.json").write_bytes(self.raw)
        elif self.report is not None:
            (Path(out) / "probe.json").write_text(json.dumps(self.report))
        return container.Result(0, False)


def image_ready(project, image, dockerfile=None):
    """The image is always there."""


def install(monkeypatch=None):
    """Replace the two functions; with a monkeypatch the change is undone after the test."""
    for name, fake in (("run_container", run_container), ("image_ready", image_ready)):
        if monkeypatch:
            monkeypatch.setattr(container, name, fake)
        else:
            setattr(container, name, fake)
