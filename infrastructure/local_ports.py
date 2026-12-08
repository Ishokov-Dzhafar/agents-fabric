"""Side effects of the orchestrator: the real implementation of application.ports.Ports."""
import hashlib
import importlib.util
import json
import logging
import os
import re
import shutil
import subprocess  # nosec B404 # Host adapters execute fixed argv without a shell.
import tempfile
import tomllib
from pathlib import Path

from application.agent import AgentError as AgentError
from application.agent import AgentPort
from application.agent import AgentResult as AgentResult
from application.graph import MUTATION_MIN
from application.ports import Ports as Ports
from domain.guards import check_ref, git_argv
from domain.path_rules import is_test_path
from infrastructure import container, logs, workspace
from infrastructure.llm.claude import ClaudeAgent
from infrastructure.llm.claude import parse_reply as parse_reply
from infrastructure.paths import REPO_ROOT
from infrastructure.process import run

MAKE_TESTS = REPO_ROOT / "scripts" / "make_tests.py"
# Reuse make_tests' copy ignores, venv lookup and timeout instead of duplicating them.
_spec = importlib.util.spec_from_file_location("make_tests", MAKE_TESTS)
make_tests = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_tests)

log = logging.getLogger("orchestrator.ports")


def default_branch(project):
    """origin/HEAD, for example "origin/main" (as in SKILL.md step 1)."""
    head = run(git_argv(project, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"),
               check=False)
    if head.returncode != 0:
        raise RuntimeError(f"no default branch: origin/HEAD is not set in {project}; "
                           "run `git remote set-head origin --auto`")
    return head.stdout.strip()


def parse_porcelain(out):
    """Paths from `git status --porcelain -z`; a rename gives both the new and the old path."""
    entries, paths = out.split("\0"), []
    while entries:
        entry = entries.pop(0)
        if entry:
            paths.append(entry[3:])
            if entry[0] in "RC":
                paths.append(entries.pop(0))
    return paths


def digest(path):
    """What a path holds: a content hash or a link target; None if it isn't a file."""
    if path.is_symlink():
        return f"link:{os.readlink(path)}"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def omit_binary(diff):
    """`git diff --text` shows every file as text; drop the body of those holding NUL bytes."""
    return "".join(part.split("\n", 1)[0] + "\n(binary content not shown)\n" if "\0" in part
                   else part for part in re.split(r"(?m)^(?=diff --git )", diff))


def mutmut_source_paths(project):
    """source_paths of [tool.mutmut]; a clear error if the project isn't set up for mutmut."""
    try:
        config = tomllib.loads((Path(project) / "pyproject.toml").read_text())["tool"]["mutmut"]
    except (OSError, KeyError, tomllib.TOMLDecodeError) as exc:
        raise RuntimeError(f"no [tool.mutmut] in {project}/pyproject.toml: add\n"
                           '[tool.mutmut]\nsource_paths = ["app/"]\n'
                           'pytest_add_cli_args_test_selection = ["tests/"]') from exc
    return tuple(config.get("source_paths", ()))


def mutmut_glob(path):
    """app/api/tasks.py -> app.api.tasks.*; a package's __init__.py -> the package."""
    parts = Path(path).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts) + ".*"


# `mutmut run` fails with this when the changed sources hold nothing to mutate.
NO_MUTANTS = "Filtered for specific mutants, but nothing matches"


# Mutants whose run crashed or was cut off. Older mutmut versions don't report them.
CRASHED = ("segfault", "check_was_interrupted_by_user")
# `mutmut results` statuses that are shown to QA as survivors, with their kind in the log.
SURVIVOR_KINDS = {"survived": "survived", "no tests": "no_tests", "segfault": "crashed",
                  "check was interrupted by user": "crashed"}
LISTED_IN_LOG = 20  # mutants named in one `mutants` event


NOTHING_RAN = dict.fromkeys(("ran", "killed", "survived", "no_tests", "crashed"), 0)


def mutmut_stats(path):
    try:
        found = json.loads(Path(path).read_text())
        return {**{key: int(found[key]) for key in
                   ("killed", "survived", "timeout", "suspicious", "no_tests")},
                **{key: int(found.get(key, 0)) for key in CRASHED}}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"could not read mutmut stats ({path}): {exc}. "
                           "Did `mutmut run` fail?") from exc


class LocalPorts:
    """Real ports on the host: git, gh, scripts/make_tests.py and an agent (`claude -p`)."""

    def __init__(self, agent: AgentPort | None = None):
        self.agent = agent or ClaudeAgent()

    def run_agent(self, role, stage, context):
        return self.agent.run_agent(role, stage, context)

    def check_sandbox(self, project):
        """Docker answers and the project's test image is current; otherwise a SandboxError that
        says what to do. Nothing is built."""
        container.docker_ready()
        container.image_ready(project, container.image_name(project))

    def invalid_files(self, project, paths):
        """The paths that aren't a file inside the project, with symlinks resolved."""
        root = Path(project).resolve()

        def inside(path):
            full = (root / path).resolve()
            return not Path(path).is_absolute() and full.is_relative_to(root) and full.is_file()
        return [path for path in paths if not inside(path)]

    def _make_tests(self, project):
        """Short developer report from make_tests: counts and at most 5 failures. The tests run in
        the container; a SandboxError (no Docker, no image) is no report and passes through."""
        report = make_tests.summarize(*make_tests.run_checked(project, project, project))
        logs.event(log, "make_tests_done", passed=report.get("passed"), failed=report.get("failed"),
                   error="error" in report)
        return report

    def check_new_tests_fail(self, project, task):
        report = self._make_tests(project)
        return report["failed"] > 0 and "error" not in report, report

    def verify_code(self, project, task):
        # TODO: linter, types and build checks of the target project.
        report = self._make_tests(project)
        return report["failed"] == 0 and "error" not in report, report

    def mutation_score(self, project, task):
        return self._mutation(project, task)[0]

    def surviving_mutants(self, project, task):
        """Survivors of the last mutation_score run of this project (mutmut ran once)."""
        return self._mutation(project, task, cached=True)[1]

    def _mutation(self, project, task, cached=False):
        """(score, survivors) from mutmut, run in a throwaway copy scoped to changed sources."""
        key = (project, task["id"], tuple(task["sources"]))
        if cached and getattr(self, "_last", (None,))[0] == key:
            return self._last[1]
        result = self._run_mutmut(project, task)
        score, survivors, counts, kinds = result
        logs.event(log, "mutation", **counts, score=round(score, 2), threshold=MUTATION_MIN,
                   attempt=task.get("attempt"), survivors=len(survivors))
        if kinds:
            listed = {kind: [name for k, name in kinds[:LISTED_IN_LOG] if k == kind]
                      for kind in ("survived", "no_tests", "crashed")}
            logs.event(log, "mutants", **{f"{kind}_ids": names for kind, names in listed.items()},
                       more=len(kinds) - LISTED_IN_LOG if len(kinds) > LISTED_IN_LOG else None)
        self._last = (key, result)
        return result

    def _run_mutmut(self, project, task):
        sources = [p for p in task["sources"] if p.endswith(".py") and not is_test_path(p)]
        if not sources:
            return 1.0, [], NOTHING_RAN, []  # nothing to mutate
        python = make_tests.python_for(project)
        configured = mutmut_source_paths(project)
        globs = [mutmut_glob(p) for p in sources
                 if any(Path(p).is_relative_to(root) for root in configured)]
        if not globs:
            return 1.0, [], NOTHING_RAN, []  # changed code is outside mutmut's source_paths
        if run([python, "-c", "import mutmut"], check=False).returncode != 0:
            raise RuntimeError(f"mutmut is not installed in the venv of {project}: "
                               "pip install mutmut there")
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "project"
            shutil.copytree(project, copy, ignore=lambda d, names: (
                make_tests.IGNORE(d, names) | ({"mutants"} & set(names))))
            mutmut = [python, "-m", "mutmut"]
            try:
                proc = run([*mutmut, "run", *globs], cwd=copy, check=False,
                           timeout=make_tests.TIMEOUT)
                output = proc.stdout + proc.stderr
                # Surviving mutants exit 0. After a failed run the stats are all zero.
                if proc.returncode != 0 and NO_MUTANTS not in output:
                    raise RuntimeError(f"mutmut run failed: {output[-2000:]}")
                run([*mutmut, "export-cicd-stats"], cwd=copy, check=False,
                    timeout=make_tests.TIMEOUT)
                found = mutmut_stats(copy / "mutants" / "mutmut-cicd-stats.json")
                lost = sum(found[key] for key in ("survived", "no_tests", *CRASHED))
                survivors, kinds = self._survivors(mutmut, copy) if lost else ([], [])
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(f"mutmut timed out after {exc.timeout}s") from exc
        # no_tests = no test reaches the mutant: untested code, counted as survived.
        # `total` is ignored: in a scoped run it counts mutants that were not run.
        ran = sum(found.values())  # a crashed mutant isn't killed either
        counts = {"ran": ran, "killed": found["killed"],
                  "survived": found["survived"] + found["timeout"] + found["suspicious"],
                  "no_tests": found["no_tests"], "crashed": sum(found[k] for k in CRASHED)}
        return (found["killed"] / ran if ran else 1.0), survivors, counts, kinds

    def _survivors(self, mutmut, copy):
        out = run([*mutmut, "results", "--all", "true"], cwd=copy, check=False).stdout
        ends = tuple(f": {status}" for status in SURVIVOR_KINDS)
        lines = [line.strip() for line in out.splitlines() if line.strip().endswith(ends)]
        names = [line.split(":")[0].strip() for line in lines]
        kinds = [(SURVIVOR_KINDS[line.split(":")[1].strip()], name)
                 for line, name in zip(lines, names)]
        return [{"name": name,
                 "diff": run([*mutmut, "show", name], cwd=copy, check=False).stdout}
                for name in names], kinds

    def off_default_branch(self, project):
        """The checked-out branch if it is not the default branch, else None."""
        current = run(git_argv(project, "symbolic-ref", "--short", "HEAD")).stdout.strip()
        if current == default_branch(project).removeprefix("origin/"):
            return None
        return check_ref(current)

    def start_branch(self, project, name, base=None):
        """New branch from the up-to-date default branch, or from `base`: the current branch
        while it is the base, else the base updated from its remote (the earlier task is merged)."""
        check_ref(name)
        if base is None:
            base = default_branch(project).removeprefix("origin/")
        else:
            check_ref(base)
            current = run(git_argv(project, "symbolic-ref", "--short", "HEAD")).stdout.strip()
            if current == base:
                run(git_argv(project, "switch", "-c", name))
                return
        run(git_argv(project, "switch", base))
        run(git_argv(project, "pull", "--ff-only"))
        run(git_argv(project, "switch", "-c", name))

    def switch_branch(self, project, name):
        check_ref(name)
        run(git_argv(project, "switch", name))
        run(git_argv(project, "pull", "--ff-only"))  # commits added on GitHub

    def changed_paths(self, project):
        proc = run(git_argv(project, "status", "--porcelain", "-z", "--untracked-files=all"))
        paths = parse_porcelain(proc.stdout)
        logs.event(log, "changed_paths", level=logging.DEBUG, paths=len(paths))
        return paths

    def snapshot(self, project):
        """{path: digest} of every changed, untracked and ignored file outside UNCHECKED_DIRS."""
        proc = run(git_argv(project, "status", "--porcelain", "-z", "--untracked-files=all",
                            "--ignored"))
        return {path: digest(Path(project) / path) for path in parse_porcelain(proc.stdout)
                if not workspace.UNCHECKED_DIRS & set(path.split("/")[:-1])}

    def branch_diff(self, project, branch, base=None):
        """What the task branch adds to the base (default) branch, for the Reviewer."""
        check_ref(branch)
        if base is not None:
            check_ref(base)
        # --text: a .gitattributes must not hide source from the review.
        diff = git_argv(project, "diff", "--text", "--no-color", "--no-ext-diff",
                        "--no-textconv", "--no-renames",
                        f"{base or default_branch(project)}...{branch}")
        names = run([*diff, "--name-only", "-z"]).stdout.split("\0")
        return {"changed_files": [name for name in names if name],
                "diff": omit_binary(run(diff).stdout)}

    def commit(self, project, message, paths):
        run(git_argv(project, "add", "-A", "--", *paths))
        run(git_argv(project, "commit", "-m", message))

    def open_pr(self, project, branch, task, base=None):
        check_ref(branch)
        if base is not None:
            check_ref(base)
        existing = run(["gh", "pr", "view", branch, "--json", "url,state"],
                       cwd=project, check=False)
        pr = json.loads(existing.stdout) if existing.returncode == 0 else None
        if pr and pr["state"] != "OPEN":  # a push there would reach no review
            raise RuntimeError(f"{pr['url']} is {pr['state'].lower()}: nothing pushed")
        run(git_argv(project, "push", "-u", "origin", branch))
        if pr:
            return pr["url"]
        title = f"{task['id']}: {Path(task['path']).stem}"
        proc = run(["gh", "pr", "create", "--head", branch, "--title", title,
                    "--body", f"Task: {task['path']}", *(["--base", base] if base else [])],
                   cwd=project)
        return proc.stdout.strip().splitlines()[-1]

    def pr_status(self, project, branch):
        proc = run(["gh", "pr", "view", branch, "--json", "state,statusCheckRollup"], cwd=project)
        pr = json.loads(proc.stdout)
        if pr["state"] in ("MERGED", "CLOSED"):
            return pr["state"].lower()
        failed = {"FAILURE", "ERROR", "TIMED_OUT", "CANCELLED"}
        checks = pr.get("statusCheckRollup") or []
        if any((c.get("conclusion") or c.get("state")) in failed for c in checks):
            return "ci_red"
        return "open"
