"""Runs mutmut inside the test container and writes /out/mutation.json (e2-plan, task 14).

Started by LocalPorts through container.run_container as `python -I /tests/mutation_in_container.py
<mutmut glob>...`. The image has only the standard library, the project's dependencies, pytest and
mutmut, so this file imports nothing else. /app and /tests are read-only: both are copied into
/work (a size-limited tmpfs), because mutmut writes `mutants/` next to the sources.
"""
import json
import os
import shutil
import subprocess  # nosec B404 # runs only mutmut with a fixed argv, without a shell
import sys
from pathlib import Path

# `mutmut run` fails with this when the changed sources hold nothing to mutate.
NO_MUTANTS = "Filtered for specific mutants, but nothing matches"
# `mutmut results` statuses that are shown to QA as survivors, with their kind in the log.
SURVIVOR_KINDS = {"survived": "survived", "no tests": "no_tests", "segfault": "crashed",
                  "check was interrupted by user": "crashed"}
MAX_SURVIVORS = 300  # the report must stay far below the host's read limit
MAX_DIFF = 4000
APP, TESTS, OUT, WORK = Path("/app"), Path("/tests"), Path("/out"), Path("/work")


def around_change(diff, limit):
    """`diff` cut to `limit` characters around its first change, its header kept: `mutmut show`
    prints the whole function, and the change may be far below its head."""
    if len(diff) <= limit:
        return diff
    lines = diff.splitlines(True)
    start = next((i + 1 for i, line in enumerate(lines) if line.startswith("@@")), 0)
    first = next((i for i in range(start, len(lines)) if lines[i].startswith(("-", "+"))), start)
    head, before = "".join(lines[:start]), "".join(lines[start:first])
    keep = max(limit - len(head), 0) // 2
    if keep < len(before):  # whole lines only
        before = before[len(before) - keep:].partition("\n")[2]
    return (head + before + "".join(lines[first:]))[:limit]


def main(out, globs, app=APP, tests=TESTS, work=WORK, run=subprocess.run, ignore=None):
    copy = work / "project"
    shutil.copytree(app, copy, symlinks=True, ignore=ignore)
    shutil.copytree(tests, copy, symlinks=True, dirs_exist_ok=True, ignore=ignore)

    def mutmut(*args):
        # HOME is writable: the user inside the container has no home of its own.
        return run([sys.executable, "-m", "mutmut", *args], cwd=copy, capture_output=True,
                   text=True, check=False, stdin=subprocess.DEVNULL,
                   env={**os.environ, "HOME": str(work)})

    proc = mutmut("run", *globs)
    mutmut("export-cicd-stats")
    try:
        stats = json.loads((copy / "mutants" / "mutmut-cicd-stats.json").read_text())
    except (OSError, ValueError):  # no stats after a failed run: the host says so
        stats = None
    survivors = []
    for line in mutmut("results", "--all", "true").stdout.splitlines():
        name, _, status = line.strip().partition(": ")
        if status in SURVIVOR_KINDS:
            survivors.append((name, status))
    survivors = survivors[:MAX_SURVIVORS]
    report = {"run_code": proc.returncode, "no_mutants": NO_MUTANTS in proc.stdout + proc.stderr,
              "stats": stats,
              "results": "".join(f"{name}: {status}\n" for name, status in survivors),
              "diffs": {name: around_change(mutmut("show", name).stdout, MAX_DIFF)
                        for name, _ in survivors}}
    (out / "mutation.json").write_text(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(OUT, sys.argv[1:]))
