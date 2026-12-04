"""Side effects of the orchestrator. The graph talks to the world only through Ports."""
import hashlib
import importlib.util
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from orchestrator import logs, workspace
from orchestrator.workspace import REPO_ROOT, is_test_path

AGENT_TIMEOUT = 1800
WRITE_TOOLS = "Read,Edit,Write,Glob,Grep"
READ_TOOLS = "Read,Glob,Grep"
# Roles with their own permission settings; the others use settings.json.
SETTINGS = {"developer": "developer-settings.json", "reviewer": "reviewer-settings.json"}
MAKE_TESTS = REPO_ROOT / "scripts" / "make_tests.py"
# Reuse make_tests' copy ignores, venv lookup and timeout instead of duplicating them.
_spec = importlib.util.spec_from_file_location("make_tests", MAKE_TESTS)
make_tests = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_tests)

log = logging.getLogger("orchestrator.ports")


@dataclass
class AgentResult:
    output: dict
    tokens: int


class Ports(Protocol):
    def run_agent(self, role: str, stage: str, context: dict) -> AgentResult: ...
    def invalid_files(self, project: str, paths: list[str]) -> list[str]: ...
    def check_new_tests_fail(self, project: str, task: dict) -> tuple[bool, dict]: ...
    def verify_code(self, project: str, task: dict) -> tuple[bool, dict]: ...
    def mutation_score(self, project: str, task: dict) -> float: ...
    def surviving_mutants(self, project: str, task: dict) -> list[dict]: ...
    def start_branch(self, project: str, name: str) -> None: ...
    def switch_branch(self, project: str, name: str) -> None: ...
    def changed_paths(self, project: str) -> list[str]: ...
    def snapshot(self, project: str) -> dict[str, str | None]: ...
    def branch_diff(self, project: str, branch: str) -> dict: ...
    def commit(self, project: str, message: str, paths: list[str]) -> None: ...
    def open_pr(self, project: str, branch: str, task: dict) -> str: ...
    def pr_status(self, project: str, branch: str) -> str: ...


def run(cmd, cwd=None, check=True, timeout=None):
    """subprocess.run, logged. The claude prompt and stdout (replies, diffs) stay out of it."""
    shown = [*cmd[:2], "<prompt>", *cmd[3:]] if cmd[0] == "claude" else cmd
    shown = shlex.join(map(str, shown))
    log.debug("run: %s (cwd=%s)", shown, cwd)
    started = time.monotonic()
    proc = subprocess.run(cmd, cwd=cwd, check=False, capture_output=True, text=True,
                          errors="replace",  # a diff may hold bytes that aren't UTF-8
                          stdin=subprocess.DEVNULL, timeout=timeout)
    log.debug("exit %s after %.1fs: %s", proc.returncode, time.monotonic() - started, shown)
    if proc.returncode:
        # CalledProcessError's traceback leaves stderr out. Mask URL credentials, then cut.
        stderr = re.sub(r"://[^/\s]+@", "://***@", proc.stderr)[-2000:]
        log.log(logging.ERROR if check else logging.DEBUG, "stderr of %s: %s", shown, stderr)
    if check:
        proc.check_returncode()
    return proc


def default_branch(project):
    """origin/HEAD, for example "origin/main" (as in SKILL.md step 1)."""
    head = run(["git", "-C", project, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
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


class AgentError(RuntimeError):
    """`claude -p` failed or its reply isn't one JSON object (for example a usage limit)."""

    def __init__(self, message, subtype=None, api_error_status=None):
        super().__init__(message)
        self.subtype, self.api_error_status = subtype, api_error_status


def mcp_config(role, workspace_dir, project, runs_file):
    if role != "developer":
        return {"mcpServers": {}}
    env = {"FACTORY_WORKSPACE": str(workspace_dir), "FACTORY_PROJECT": str(project),
           "FACTORY_RUNS_FILE": str(runs_file), "FACTORY_MAX_RUNS": "5",
           "PYTHONPATH": str(REPO_ROOT), "FACTORY_LOGS_DIR": str(logs.folder())}
    return {"mcpServers": {"box": {"command": sys.executable,
                                   "args": ["-m", "orchestrator.make_tests_server"], "env": env}}}


def parse_reply(stdout):
    """(output dict, tokens) from `claude -p --output-format json`; AgentError on any failure."""
    try:
        reply = json.loads(stdout)
        text = reply["result"]
    except (ValueError, KeyError, TypeError) as exc:
        raise AgentError(f"claude reply is not JSON with a result: {stdout[:300]!r}") from exc
    subtype, status = reply.get("subtype"), reply.get("api_error_status")
    if reply.get("is_error") or subtype != "success":
        raise AgentError(f"claude failed (subtype={subtype}, api_error_status={status}): {text}",
                         subtype, status)
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    try:
        output = json.loads(fenced.group(1) if fenced else text)
        if not isinstance(output, dict):
            raise ValueError("not an object")
    except ValueError as exc:
        raise AgentError(f"the agent's result is not one JSON object: {text!r}") from exc
    usage = reply.get("usage", {})
    return output, usage.get("input_tokens", 0) + usage.get("output_tokens", 0)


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
# `mutmut results` statuses that are shown to QA as survivors.
SURVIVOR_STATUSES = ("survived", "no tests", "segfault", "check was interrupted by user")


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
    """Real ports on the host: git, gh, scripts/make_tests.py and `claude -p`."""

    def claude_command(self, prompt, context_file, settings_file, mcp_file, allowed_tool=None,
                       output_format="json", tools=WRITE_TOOLS):
        # Launch checked manually on 2026-12-01 (design §14); scripts/step0_selftest.py repeats it.
        cmd = ["claude", "-p", prompt,
               "--restricted",
               "--tools", tools,
               "--strict-mcp-config", "--mcp-config", str(mcp_file),
               "--permission-mode", "dontAsk",
               "--settings", str(settings_file),
               "--append-system-prompt-file", str(context_file),
               "--output-format", output_format,
               "--no-session-persistence"]
        if output_format == "stream-json":
            cmd.append("--verbose")
        if allowed_tool:
            cmd += ["--allowedTools", allowed_tool]
        if os.environ.get("FACTORY_MODEL"):
            cmd += ["--model", os.environ["FACTORY_MODEL"]]
        return cmd

    def launch(self, role, prompt, context_text, run_dir, cwd, project, output_format="json"):
        """One `claude -p` in a clean session; returns its stdout. The per-run files go in run_dir.

        Settings and mcp.json are per-run copies the agent can't change. Only the Developer gets
        the make_tests server, which tests `project` against the code in `cwd`.
        """
        run_dir = Path(run_dir)
        developer = role == "developer"
        name = SETTINGS.get(role, "settings.json")
        (run_dir / "context.md").write_text(context_text, encoding="utf-8", errors="replace")
        shutil.copy(REPO_ROOT / "config" / name, run_dir / name)
        (run_dir / "mcp.json").write_text(json.dumps(
            mcp_config(role, cwd, project, run_dir / "runs.json")))
        cmd = self.claude_command(prompt, run_dir / "context.md", run_dir / name,
                                  run_dir / "mcp.json",
                                  "mcp__box__make_tests" if developer else None, output_format,
                                  READ_TOOLS if role == "reviewer" else WRITE_TOOLS)
        return run(cmd, cwd=cwd, check=False, timeout=AGENT_TIMEOUT).stdout

    def run_agent(self, role, stage, context):
        """Run one role in a clean `claude -p` session and return its JSON reply.

        Context: agents/global.md -> project AGENTS.md -> role prompt -> stage context.
        The Developer runs in a copy without .git and tests; only allowed changes come back,
        the rest is returned in output["violations"]. Launch flags and permission rules were
        checked manually on 2026-12-01 (design §14); the end-to-end run is not done yet.
        """
        project = Path(context["project"])
        log.info("agent start role=%s stage=%s project=%s", role, stage, project)
        with tempfile.TemporaryDirectory() as run_dir:
            run_dir = Path(run_dir)
            cwd, before = project, None
            if role == "developer":
                cwd = run_dir / "workspace"
                before = workspace.copy_out(project, cwd)
                context = {**context, "project": str(cwd)}
            prompt = (f"Do the {stage} stage. Reply with one JSON object only, as "
                      "reply_format in the stage context says.")
            stdout = self.launch(role, prompt,
                                 workspace.load_context(role, stage, context, project),
                                 run_dir, cwd, project)
            try:
                output, tokens = parse_reply(stdout)
            except Exception:  # AgentError, or a TypeError or AttributeError on a null field
                log.debug("unusable agent reply role=%s stage=%s %s", role, stage,
                          logs.one_line(stdout))
                raise
            log.debug("agent reply role=%s stage=%s %s", role, stage, logs.one_line(output))
            if before is not None:
                output["violations"] = workspace.copy_back(cwd, project, before)
        log.info("agent done role=%s stage=%s tokens=%s violations=%s", role, stage, tokens,
                 output.get("violations", []))
        return AgentResult(output=output, tokens=tokens)

    def invalid_files(self, project, paths):
        """The paths that aren't a file inside the project, with symlinks resolved."""
        root = Path(project).resolve()

        def inside(path):
            full = (root / path).resolve()
            return not Path(path).is_absolute() and full.is_relative_to(root) and full.is_file()
        return [path for path in paths if not inside(path)]

    def _make_tests(self, project):
        """Short developer report from make_tests: counts and at most 5 failures."""
        run([sys.executable, str(MAKE_TESTS), "--reset", "1", project])
        proc = run([sys.executable, str(MAKE_TESTS), project], check=False)
        report = json.loads(proc.stdout)
        log.info("make_tests project=%s passed=%s failed=%s error=%s", project,
                 report.get("passed"), report.get("failed"), report.get("error"))
        if report.get("failures"):
            log.debug("make_tests failures project=%s %s", project,
                      logs.one_line(report["failures"]))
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
        log.info("mutation task=%s score=%s survivors=%s", task["id"], result[0], len(result[1]))
        self._last = (key, result)
        return result

    def _run_mutmut(self, project, task):
        sources = [p for p in task["sources"] if p.endswith(".py") and not is_test_path(p)]
        if not sources:
            return 1.0, []  # nothing to mutate
        python = make_tests.python_for(project)
        configured = mutmut_source_paths(project)
        globs = [mutmut_glob(p) for p in sources
                 if any(Path(p).is_relative_to(root) for root in configured)]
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
                survivors = (self._survivors(mutmut, copy) if lost else [])
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(f"mutmut timed out after {exc.timeout}s") from exc
        # no_tests = no test reaches the mutant: untested code, counted as survived.
        # `total` is ignored: in a scoped run it counts mutants that were not run.
        ran = sum(found.values())  # a crashed mutant isn't killed either
        return (found["killed"] / ran if ran else 1.0), survivors

    def _survivors(self, mutmut, copy):
        out = run([*mutmut, "results", "--all", "true"], cwd=copy, check=False).stdout
        ends = tuple(f": {status}" for status in SURVIVOR_STATUSES)
        names = [line.split(":")[0].strip() for line in out.splitlines()
                 if line.strip().endswith(ends)]
        return [{"name": name,
                 "diff": run([*mutmut, "show", name], cwd=copy, check=False).stdout}
                for name in names]

    def start_branch(self, project, name):
        """New branch from the up-to-date default branch."""
        run(["git", "-C", project, "switch", default_branch(project).removeprefix("origin/")])
        run(["git", "-C", project, "pull", "--ff-only"])
        run(["git", "-C", project, "switch", "-c", name])

    def switch_branch(self, project, name):
        run(["git", "-C", project, "switch", name])
        run(["git", "-C", project, "pull", "--ff-only"])  # commits added on GitHub

    def changed_paths(self, project):
        proc = run(["git", "-C", project, "status", "--porcelain", "-z", "--untracked-files=all"])
        paths = parse_porcelain(proc.stdout)
        log.debug("changed paths: %s", paths)
        return paths

    def snapshot(self, project):
        """{path: digest} of every changed, untracked and ignored file outside UNCHECKED_DIRS."""
        proc = run(["git", "-C", project, "status", "--porcelain", "-z", "--untracked-files=all",
                    "--ignored"])
        return {path: digest(Path(project) / path) for path in parse_porcelain(proc.stdout)
                if not workspace.UNCHECKED_DIRS & set(path.split("/")[:-1])}

    def branch_diff(self, project, branch):
        """What the task branch adds to the default branch, for the Reviewer."""
        # --text: a .gitattributes must not hide source from the review.
        diff = ["git", "-C", project, "diff", "--text", "--no-color", "--no-ext-diff",
                "--no-textconv", "--no-renames", f"{default_branch(project)}...{branch}"]
        names = run([*diff, "--name-only", "-z"]).stdout.split("\0")
        return {"changed_files": [name for name in names if name],
                "diff": omit_binary(run(diff).stdout)}

    def commit(self, project, message, paths):
        run(["git", "-C", project, "add", "-A", "--", *paths])
        run(["git", "-C", project, "commit", "-m", message])

    def open_pr(self, project, branch, task):
        existing = run(["gh", "pr", "view", branch, "--json", "url,state"],
                       cwd=project, check=False)
        pr = json.loads(existing.stdout) if existing.returncode == 0 else None
        if pr and pr["state"] != "OPEN":  # a push there would reach no review
            raise RuntimeError(f"{pr['url']} is {pr['state'].lower()}: nothing pushed")
        run(["git", "-C", project, "push", "-u", "origin", branch])
        if pr:
            return pr["url"]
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
