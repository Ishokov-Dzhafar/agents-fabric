"""Run a project's tests in a throwaway copy and report a short JSON summary."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess  # nosec B404 # host adapter runs explicit argv without a shell
import sys
import tempfile
from pathlib import Path

import defusedxml.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 300
IGNORE = shutil.ignore_patterns(
    ".git", "venv", ".venv", "__pycache__", ".pytest_cache", "node_modules")


def runs_dir():
    path = Path(os.environ.get("FACTORY_RUNS_DIR", REPO_ROOT / ".runs"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def state_file(project):
    key = hashlib.sha256(str(Path(project).resolve()).encode()).hexdigest()[:16]
    return runs_dir() / f"{key}.json"


def load_runs(project):
    try:
        return json.loads(state_file(project).read_text())["runs_left"]
    except FileNotFoundError:
        return 0


def save_runs(project, runs_left):
    state_file(project).write_text(json.dumps({"runs_left": runs_left}))


def python_for(project):
    for venv in (".venv", "venv"):
        python = Path(project).resolve() / venv / "bin" / "python"
        if python.exists():
            return str(python)
    return sys.executable


def run_pytest(project, out_dir, *extra_args, python=None, **kwargs):
    copy = Path(out_dir) / "project"
    shutil.copytree(project, copy, ignore=IGNORE)
    cmd = [python or python_for(project), "-m", "pytest", "-q", "-p", "no:cacheprovider",
           f"--junitxml={Path(out_dir) / 'report.xml'}", *extra_args]
    # No PYTHONPATH: the MCP server gets it to find the factory, the project's tests must not.
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    return subprocess.run(  # nosec B603 # pytest argv is built above, shell is disabled
        cmd, cwd=copy, stdin=subprocess.DEVNULL, env=env, **kwargs)


def first_line(text):
    return (text or "").strip().split("\n")[0][:300]


def summarize(report_path, returncode):
    cases = list(ET.parse(report_path).iter("testcase")) if report_path.exists() else []
    passed = failed = 0
    failures = []
    errors = []
    for case in cases:
        failure = case.find("failure")
        error = case.find("error")
        if error is not None:
            errors.append(f"{case.get('name')}: {error.get('message')}")
        elif failure is not None:
            failed += 1
            failures.append({"case": case.get("name"),
                             "message": first_line(failure.get("message"))})
        elif case.find("skipped") is None:
            passed += 1
    result = {"passed": passed, "failed": failed, "failures": failures[:5]}
    if errors:
        result["error"] = first_line(errors[0])
    elif not cases and returncode == 5:
        result["error"] = "no tests collected"
    elif not cases or (returncode != 0 and failed == 0):
        result["error"] = f"pytest exited with code {returncode}"
    return result


def developer_run(project):
    runs_left = load_runs(project)
    if runs_left <= 0:
        print(json.dumps({"error": "no runs left", "runs_left": 0}))
        return 1
    runs_left -= 1
    save_runs(project, runs_left)
    with tempfile.TemporaryDirectory() as out_dir:
        try:
            proc = run_pytest(project, out_dir, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=TIMEOUT)
            result = summarize(Path(out_dir) / "report.xml", proc.returncode)
        except subprocess.TimeoutExpired:
            result = {"passed": 0, "failed": 0, "failures": [], "error": "timeout"}
    result["runs_left"] = runs_left
    print(json.dumps(result))
    return 0 if result["failed"] == 0 and "error" not in result else 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", type=int)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("project")
    args = parser.parse_args()

    if args.reset is not None:
        save_runs(args.project, args.reset)
        active = {"project": str(Path(args.project).resolve())}
        (runs_dir() / "active.json").write_text(json.dumps(active))
        print(json.dumps({"runs_left": args.reset}))
        return 0
    if args.full:
        with tempfile.TemporaryDirectory() as out_dir:
            return run_pytest(args.project, out_dir, "-rA").returncode
    return developer_run(args.project)


if __name__ == "__main__":
    sys.exit(main())
