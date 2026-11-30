"""Side effects of the orchestrator. The graph talks to the world only through Ports."""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from orchestrator import workspace
from orchestrator.workspace import REPO_ROOT, is_test_path

MAKE_TESTS = REPO_ROOT / "scripts" / "make_tests.py"
# Reuse make_tests' copy ignores, venv lookup and timeout instead of duplicating them.
_spec = importlib.util.spec_from_file_location("make_tests", MAKE_TESTS)
make_tests = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_tests)


@dataclass
class AgentResult:
    output: dict
    tokens: int


class Ports(Protocol):
    def run_agent(self, role: str, stage: str, context: dict) -> AgentResult: ...
    def check_new_tests_fail(self, project: str, task: dict) -> tuple[bool, dict]: ...
    def verify_code(self, project: str, task: dict) -> tuple[bool, dict]: ...
    def mutation_score(self, project: str, task: dict) -> float: ...
    def surviving_mutants(self, project: str, task: dict) -> list[dict]: ...
    def start_branch(self, project: str, name: str) -> None: ...
    def changed_paths(self, project: str) -> list[str]: ...
    def commit(self, project: str, message: str, paths: list[str]) -> None: ...
    def open_pr(self, project: str, branch: str, task: dict) -> str: ...
    def pr_status(self, project: str, branch: str) -> str: ...


def run(cmd, cwd=None, check=True, timeout=None):
    return subprocess.run(cmd, cwd=cwd, check=check, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout)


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


def mutmut_stats(path):
    try:
        found = json.loads(Path(path).read_text())
        return {key: int(found[key]) for key in
                ("killed", "survived", "timeout", "suspicious", "no_tests")}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"could not read mutmut stats ({path}): {exc}. "
                           "Did `mutmut run` fail?") from exc


class LocalPorts:
    """Real ports on the host: git, gh, scripts/make_tests.py and `claude -p`."""

    def claude_command(self, prompt, context_file, settings_file):
        # Launch sketch from design §9, minus the Agent tool (rules §10: subagents off in v1).
        # TODO step 0: mcp.json with the make_tests tool does not exist yet.
        return ["claude", "-p", prompt,
                "--restricted",
                "--tools", "Read,Edit,Write,Glob,Grep",
                "--strict-mcp-config", "--mcp-config", str(REPO_ROOT / "mcp.json"),
                "--allowedTools", "mcp__box__make_tests",
                "--permission-mode", "dontAsk",
                "--settings", str(settings_file),
                "--append-system-prompt-file", str(context_file),
                "--output-format", "json"]

    def run_agent(self, role, stage, context):
        """UNVERIFIED until build step 0 (the security self-test, design §12). Don't use yet.

        Context: agents/global.md -> project AGENTS.md -> role prompt -> stage context.
        Settings: a per-run copy of config/settings.json (config/developer-settings.json for
        the Developer); their permission rule syntax is also unverified until step 0.
        The Developer runs in a copy without .git and tests; only allowed changes come back,
        the rest is returned in output["violations"]. The agent replies with one JSON object.
        """
        project = Path(context["project"])
        name = "developer-settings.json" if role == "developer" else "settings.json"
        with tempfile.TemporaryDirectory() as run_dir:
            run_dir = Path(run_dir)
            cwd, before = project, None
            if role == "developer":
                cwd = run_dir / "workspace"
                before = workspace.copy_out(project, cwd)
                context = {**context, "project": str(cwd)}
            (run_dir / "context.md").write_text(
                workspace.load_context(role, stage, context, project))
            shutil.copy(REPO_ROOT / "config" / name, run_dir / name)
            prompt = f"Do the {stage} stage. Reply with one JSON object only."
            proc = run(self.claude_command(prompt, run_dir / "context.md", run_dir / name),
                       cwd=cwd)
            reply = json.loads(proc.stdout)
            output = json.loads(reply["result"])
            if before is not None:
                output["violations"] = workspace.copy_back(cwd, project, before)
        usage = reply.get("usage", {})
        return AgentResult(output=output,
                           tokens=usage.get("input_tokens", 0) + usage.get("output_tokens", 0))

    def _make_tests(self, project):
        """Short developer report from make_tests: counts and at most 5 failures."""
        run([sys.executable, str(MAKE_TESTS), "--reset", "1", project])
        proc = run([sys.executable, str(MAKE_TESTS), project], check=False)
        return json.loads(proc.stdout)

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
        self._last = (key, result)
        return result

    def _run_mutmut(self, project, task):
        sources = [p for p in task["sources"] if p.endswith(".py") and not is_test_path(p)]
        if not sources:
            return 1.0, []  # nothing to mutate
        python = make_tests.python_for(project)
        configured = mutmut_source_paths(project)
        globs = [mutmut_glob(p) for p in sources if p.startswith(configured)]
        if not globs:
            return 1.0, []  # changed code is outside mutmut's source_paths
        if run([python, "-c", "import mutmut"], check=False).returncode != 0:
            raise RuntimeError(f"mutmut is not installed in the venv of {project}: "
                               "pip install mutmut there")
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "project"
            shutil.copytree(project, copy, ignore=lambda d, names: (
                make_tests.IGNORE(d, names) | ({"mutants"} & set(names))))
            mutmut = [python, "-m", "mutmut"]
            try:
                run([*mutmut, "run", *globs], cwd=copy, check=False, timeout=make_tests.TIMEOUT)
                run([*mutmut, "export-cicd-stats"], cwd=copy, check=False,
                    timeout=make_tests.TIMEOUT)
                found = mutmut_stats(copy / "mutants" / "mutmut-cicd-stats.json")
                lost = found["survived"] + found["no_tests"]
                survivors = (self._survivors(mutmut, copy) if lost else [])
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(f"mutmut timed out after {exc.timeout}s") from exc
        # no_tests = no test reaches the mutant: untested code, counted as survived.
        # `total` is ignored: in a scoped run it counts mutants that were not run.
        ran = (found["killed"] + found["survived"] + found["timeout"] + found["suspicious"]
               + found["no_tests"])
        return (found["killed"] / ran if ran else 1.0), survivors

    def _survivors(self, mutmut, copy):
        out = run([*mutmut, "results", "--all", "true"], cwd=copy, check=False).stdout
        names = [line.split(":")[0].strip() for line in out.splitlines()
                 if line.strip().endswith((": survived", ": no tests"))]
        return [{"name": name,
                 "diff": run([*mutmut, "show", name], cwd=copy, check=False).stdout}
                for name in names]

    def start_branch(self, project, name):
        """New branch from the up-to-date default branch (origin/HEAD, as in SKILL.md step 1)."""
        head = run(["git", "-C", project, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
                   check=False)
        if head.returncode != 0:
            raise RuntimeError(f"no default branch: origin/HEAD is not set in {project}; "
                               "run `git remote set-head origin --auto`")
        run(["git", "-C", project, "switch", head.stdout.strip().removeprefix("origin/")])
        run(["git", "-C", project, "pull", "--ff-only"])
        run(["git", "-C", project, "switch", "-c", name])

    def changed_paths(self, project):
        proc = run(["git", "-C", project, "status", "--porcelain", "-z", "--untracked-files=all"])
        return parse_porcelain(proc.stdout)

    def commit(self, project, message, paths):
        run(["git", "-C", project, "add", "-A", "--", *paths])
        run(["git", "-C", project, "commit", "-m", message])

    def open_pr(self, project, branch, task):
        run(["git", "-C", project, "push", "-u", "origin", branch])
        existing = run(["gh", "pr", "view", branch, "--json", "url", "-q", ".url"],
                       cwd=project, check=False)
        if existing.returncode == 0:
            return existing.stdout.strip()
        title = f"{task['id']}: {Path(task['path']).stem}"
        proc = run(["gh", "pr", "create", "--head", branch, "--title", title,
                    "--body", f"Task: {task['path']}"], cwd=project)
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
