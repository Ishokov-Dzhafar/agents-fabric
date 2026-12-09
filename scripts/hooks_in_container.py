"""Runs the project's declared formatter inside the test container and writes /out/hooks.json
(e2-plan, task 14a).

Started by LocalPorts through container.run_container as `python -I /tests/hooks_in_container.py
<json>`, where <json> is {"command": [argv...], "files": [path...]}. The image has only the
standard library and the project's dependencies, so this file imports nothing else. /app and /tests
are read-only: both are copied into /work (a size-limited tmpfs) and the formatter changes the copy.
"""
import json
import os
import shutil
import subprocess  # nosec B404 # runs only the project's declared argv, without a shell
import sys
from pathlib import Path

MAX_LOG = 300
MAX_BYTES = 1024 * 1024  # one changed file
MAX_FILES = 200  # files in one report; over it the host gets a flag, never a cut list
APP, TESTS, OUT, WORK = Path("/app"), Path("/tests"), Path("/out"), Path("/work")


def original(app, tests, path):
    """The bytes of `path` as the agent left it, or None for a file that was not there."""
    for root in (app, tests):
        if (root / path).is_file():
            return (root / path).read_bytes()
    return None


def first_line(text):
    """The first line of `text`, printable characters only, at most MAX_LOG of them."""
    line = text.strip().split("\n")[0]
    return "".join(char for char in line if char.isprintable())[:MAX_LOG]


def regular_files(root):
    """Relative paths of the regular files under `root`; symlinks are not followed."""
    return {str(Path(top, name).relative_to(root)) for top, _, names in os.walk(root)
            for name in names if Path(top, name).is_file() and not Path(top, name).is_symlink()}


def main(out, command, files, app=APP, tests=TESTS, work=WORK, run=subprocess.run, ignore=None):
    copy = work / "project"
    shutil.copytree(app, copy, symlinks=True, ignore=ignore)
    shutil.copytree(tests, copy, symlinks=True, dirs_exist_ok=True, ignore=ignore)
    proc = run([*command, *files], cwd=copy, capture_output=True, text=True, check=False,
               stdin=subprocess.DEVNULL, env={**os.environ, "HOME": str(work)})
    def now(path):
        return (copy / path).read_bytes() if (copy / path).is_file() else None

    changed = {path: now(path).decode() for path in files
               if now(path) is not None and now(path) != original(app, tests, path)}
    too_big = any(len(content) > MAX_BYTES for content in changed.values())
    removed = [path for path in files if now(path) is None]
    seen = regular_files(copy) | regular_files(app) | regular_files(tests)
    others = sorted(path for path in seen - set(files) if now(path) != original(app, tests, path))
    over_limit = too_big or len(changed) + len(removed) + len(others) > MAX_FILES
    if over_limit:
        changed, removed, others = {}, [], []
    report = {"run_code": proc.returncode, "changed": changed, "removed": removed, "others": others,
              "over_limit": over_limit, "log": first_line(proc.stdout + proc.stderr)}
    (out / "hooks.json").write_text(json.dumps(report))
    return 0


if __name__ == "__main__":
    spec = json.loads(sys.argv[1])
    sys.exit(main(OUT, spec["command"], spec["files"]))
