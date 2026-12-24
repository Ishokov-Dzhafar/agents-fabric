"""Run a project's tests in the test container and report a short JSON summary."""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 300
MUTATION_TIMEOUT = 1800  # the hard cap of one mutation container (e2-plan, В5)
HOOKS_TIMEOUT = 300  # the project's formatter on a few files; the mutation cap is far too long
HOOKS_SCRIPT = REPO_ROOT / "scripts" / "hooks_in_container.py"
MUTATION_SCRIPT = REPO_ROOT / "scripts" / "mutation_in_container.py"
# No project setting is read: `-c /dev/null` ignores any ini file, even a pytest.ini among the
# tests; --confcutdir keeps conftest.py lookup at /tests. `python -m` puts the working directory,
# /app, on sys.path.
PYTEST = ["python", "-m", "pytest", "-q", "-c", "/dev/null", "--rootdir=/tests",
          "--confcutdir=/tests", "-p", "no:cacheprovider", "--junitxml=/out/report.xml", "/tests"]
SKIP = {".git", "venv", ".venv", "__pycache__", ".pytest_cache", "node_modules", ".runs"}
IGNORE = shutil.ignore_patterns(*SKIP)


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


def is_env(name):
    from infrastructure.llm.review_tools import is_secret
    return name.casefold().startswith(".env") and is_secret(name)


def copy_files(root, dest, wanted):
    """Copy the plain files of `root` that `wanted(path)` accepts; symlinks are not followed or
    copied, nor are .git, environments, caches, run folders and .env files (templates are)."""
    for top, dirs, names in os.walk(root):
        dirs[:] = [name for name in dirs if name not in SKIP and not is_env(name)]
        for name in names:
            path = Path(top) / name
            rel = str(path.relative_to(root))
            if not path.is_symlink() and not is_env(name) and wanted(rel):
                (Path(dest) / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, Path(dest) / rel)


def run_in_container(image, code_root, tests_root, on_detail=None):
    """(cases, pytest exit code, problem): the code of `code_root` and the tests of `tests_root`,
    run apart. `problem` says why there is no result: a timeout, or a report that is missing or
    unsafe (the code under test writes /out, so that is a failed run). With no report,
    `on_detail(first stderr line)` is called: the caller decides who may see it."""
    from domain.path_rules import is_test_path
    from infrastructure import container
    with tempfile.TemporaryDirectory() as tmp:
        app, tests, out = (Path(tmp) / name for name in ("app", "tests", "out"))
        for folder in (app, tests, out):
            folder.mkdir()
        copy_files(code_root, app, lambda rel: not is_test_path(rel))
        copy_files(tests_root, tests, is_test_path)
        result = container.run_container(image, app, tests, out, PYTEST, TIMEOUT)
        if result.timed_out:
            return [], None, f"timed out after {TIMEOUT} s"
        try:
            return container.read_junit(out, "report.xml"), result.returncode, None
        except container.ReportError as exc:
            if on_detail and result.detail:
                on_detail(result.detail)
            return [], result.returncode, f"no usable test report: {exc}"


def well_formed(report):
    """Whether `report` has the shape scripts/mutation_in_container.py writes. The stats inside
    are checked where they are used."""
    return (isinstance(report, dict) and type(report.get("run_code")) is int
            and isinstance(report.get("no_mutants"), bool) and "stats" in report
            and isinstance(report.get("results"), str) and isinstance(report.get("diffs"), dict)
            and all(isinstance(name, str) and isinstance(diff, str)
                    for name, diff in report["diffs"].items()))


def run_mutation_in_container(image, project, globs):
    """(report, problem): scripts/mutation_in_container.py run in the container over the code and
    the tests of `project`, for the mutmut `globs`. `problem` says why there is no report: a
    timeout, or a report that is missing or unsafe (the code under test writes /out)."""
    from domain.path_rules import is_test_path
    from infrastructure import container

    def own(rel):  # the project's own files: a stale mutants/ folder is not copied
        return not rel.startswith("mutants/")
    with tempfile.TemporaryDirectory() as tmp:
        app, tests, out = (Path(tmp) / name for name in ("app", "tests", "out"))
        for folder in (app, tests, out):
            folder.mkdir()
        copy_files(project, app, lambda rel: own(rel) and not is_test_path(rel))
        copy_files(project, tests, lambda rel: own(rel) and is_test_path(rel))
        shutil.copy2(MUTATION_SCRIPT, tests / MUTATION_SCRIPT.name)
        cmd = ["python", "-I", f"/tests/{MUTATION_SCRIPT.name}", *globs]
        result = container.run_container(image, app, tests, out, cmd, MUTATION_TIMEOUT)
        if result.timed_out:
            return None, f"timed out after {MUTATION_TIMEOUT} s"
        try:
            report = container.read_json(out, "mutation.json")
        except container.ReportError as exc:
            return None, f"no usable mutation report: {exc}"
        if not well_formed(report):
            return None, "no usable mutation report: not a mutation report"
        return report, None


def well_formed_hooks(report):
    """Whether `report` has the shape scripts/hooks_in_container.py writes."""
    def strings(value):
        return isinstance(value, list) and all(isinstance(item, str) for item in value)
    return (isinstance(report, dict) and type(report.get("run_code")) is int
            and isinstance(report.get("changed"), dict)
            and all(isinstance(path, str) and isinstance(text, str)
                    for path, text in report["changed"].items())
            and strings(report.get("removed")) and strings(report.get("others"))
            and isinstance(report.get("over_limit"), bool) and isinstance(report.get("log"), str))


def run_hooks_in_container(image, project, command, files):
    """(report, problem): scripts/hooks_in_container.py run in the container over the code and the
    tests of `project`, with the project's formatter `command` and the changed `files`."""
    from domain.path_rules import is_test_path
    from infrastructure import container
    with tempfile.TemporaryDirectory() as tmp:
        app, tests, out = (Path(tmp) / name for name in ("app", "tests", "out"))
        for folder in (app, tests, out):
            folder.mkdir()
        copy_files(project, app, lambda rel: not is_test_path(rel))
        copy_files(project, tests, is_test_path)
        shutil.copy2(HOOKS_SCRIPT, tests / HOOKS_SCRIPT.name)
        spec = json.dumps({"command": command, "files": files})
        cmd = ["python", "-I", f"/tests/{HOOKS_SCRIPT.name}", spec]
        result = container.run_container(image, app, tests, out, cmd, HOOKS_TIMEOUT)
        if result.timed_out:
            return None, f"timed out after {HOOKS_TIMEOUT} s"
        try:
            report = container.read_json(out, "hooks.json")
        except container.ReportError as exc:
            return None, f"no usable hooks report: {exc}"
        if not well_formed_hooks(report):
            return None, "no usable hooks report: not a hooks report"
        return report, None


def run_checked(project, code_root, tests_root, on_detail=None):
    """run_in_container with the image of `project`. A SandboxError (no Docker, no image) is not
    caught: it is no test result."""
    from infrastructure import container
    image = container.image_name(project)
    container.image_ready(project, image)
    return run_in_container(image, code_root, tests_root, on_detail)


def summarize(cases, returncode, problem):
    from infrastructure.container import first_line
    if problem:
        return {"passed": 0, "failed": 0, "failures": [], "error": problem}
    passed = failed = 0
    failures = []
    errors = []
    for case in cases:
        if case["outcome"] == "error":
            errors.append(f"{case['name']}: {case['message']}")
        elif case["outcome"] == "failed":
            failed += 1
            failures.append({"case": case["name"], "message": case["message"]})
        elif case["outcome"] == "passed":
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
    result = summarize(*run_checked(project, project, project))
    runs_left -= 1  # only after the run: a SandboxError above costs nothing
    save_runs(project, runs_left)
    result["runs_left"] = runs_left
    print(json.dumps(result))
    return 0 if result["failed"] == 0 and "error" not in result else 1


def full_run(project):
    """Every case of the run, one line each, from the report. The exit code is pytest's."""
    details = []
    cases, returncode, problem = run_checked(project, project, project, details.append)
    if problem:
        print("\n".join([problem, *details]), file=sys.stderr)
        return 1
    for case in cases:
        detail = f": {case['message']}" if case["message"] else ""
        print(f"{case['outcome'].upper()} {case['name']}{detail}")
    counts = [f"{n} {word}" for word in ("passed", "failed", "skipped", "error")
              if (n := sum(case["outcome"] == word for case in cases))]
    print(", ".join(counts))
    return returncode


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", type=int)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("project")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(REPO_ROOT))  # run as a script: the factory's packages are not on it
    from application.ports import SandboxError

    if args.reset is not None:
        save_runs(args.project, args.reset)
        active = {"project": str(Path(args.project).resolve())}
        (runs_dir() / "active.json").write_text(json.dumps(active))
        print(json.dumps({"runs_left": args.reset}))
        return 0
    try:
        return full_run(args.project) if args.full else developer_run(args.project)
    except SandboxError as exc:  # not a test result: no run was spent
        print(f"make_tests: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
