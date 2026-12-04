---
name: factory
description: Run the AI software factory (PO → QA → Developer → Reviewer → PR) on a project.
argument-hint: "[project path] [request]"
disable-model-invocation: true
---

# /factory: you are the orchestrator

You run the factory workflow for one feature on one project. The rules are in `docs/factory-rules.md` and the flow is in `docs/factory-workflow.md`, both in the factory repo (your working directory). Read them once at the start. This skill is the step order; those files win on limits and gates.

**Gate** = show the human the result (paths plus a 3–5 line summary), then ask "accept" or "rework" with AskUserQuestion. On "rework", send the human's comment to the same role and gate again; it costs no attempt.

**Isolation, always.** The Developer gets only the `make_tests` JSON report, plus remarks with every test path, test name and quote removed. It never gets test source, `--full` output, CI logs or mutation output. QA and the Developer never get each other's messages.

**Test paths** = `tests/`, `test/`, `test_*.py`, `*_test.py`, `tests.py`, `test.py`, `conftest.py`, `pytest.ini`, `.pytest.ini`, `pytest.toml`, `.pytest.toml`, `tox.ini`.

**Path check, then commit.** Before a stage's gate, list the changed paths with `git -C <project> status --porcelain` and check them for the stage (QA: only test paths; Developer: no test path and none of `.claude/`, `.git/`, `.github/`, `.mcp.json`, `AGENTS.md`, `pyproject.toml`, `setup.cfg`, `.gitattributes`). A forbidden path or no change at all fails the attempt; otherwise show the paths at the gate. After "accept", `git -C <project> add -A -- <those paths>` and commit. Never `git add -A` on the whole tree.

Each role is a subagent: `factory-po`, `factory-qa`, `factory-developer`, `factory-reviewer`. Continue the same role run with SendMessage. A "new attempt" means a new subagent. Tell each new subagent to read `agents/global.md` (give its absolute path) before its role file, and that it outranks the role file. Give every role the project path, the spec path, the task file path, the task ID and the project's `AGENTS.md`/`CLAUDE.md` path if one exists.

## 1. Choose the project

1. If `$ARGUMENTS` starts with a path, use it. Otherwise read `.claude/skills/factory/projects-path.md` and ask with AskUserQuestion, offering its last 3 projects (the human can type a new path under "Other"). If the list is empty, ask for an absolute path.
2. Check the path is a git repo with a clean working tree. If not, tell the human and stop.
3. If the path isn't listed in `projects-path.md`, append it as that file's rules say.
4. Find the default branch: `git -C <project> symbolic-ref --short refs/remotes/origin/HEAD` (strip `origin/`). If there's no remote, ask the human. Switch to it and `git pull`.
5. Tell the human once: the project is outside this folder, so file writes will ask for permission unless they run `/add-dir <path>`.

**Done when** the project path is confirmed, listed, and on an up-to-date default branch.

## 2. Spec and tasks (PO)

1. Take the request from `$ARGUMENTS`, or ask the human for it.
2. Spawn `factory-po` with the project path, the request and the output paths `<project>/docs/factory/<feature-slug>/spec.md` and `<project>/tasks/`.
3. When the PO returns questions, ask the human, then SendMessage the answers. Repeat until it writes `spec.md`. **Gate.**
4. Ask the PO to write the task files in `<project>/tasks/` (`NNN-short-slug.md`, from `tasks/template.md`). **Gate.**

## 3. Each task, in order

For each new task file `NNN-short-slug.md`, in number order (`NNN` is the task ID). Start a task only when every task under its **Blocked by** is merged:

**a. Branch.** From the up-to-date default branch: `git -C <project> switch -c factory/<feature-slug>-<NNN>`. On the first task, commit the spec and tasks there: `<feature-slug>: spec and tasks`. Then run `python3 scripts/make_tests.py --full <project>` and keep the skipped tests, as the report lists them (test IDs or files), as this task's **skip baseline** (for example, opt-in PostgreSQL tests).

**b. Tests (QA).** Spawn `factory-qa` (stage "tests before code"). Then run:
`python3 scripts/make_tests.py --full <project>`
The new tests must fail on **behavior**, as assertion failures, not collection or import errors. If any new test passes, it needs an `already_implemented` mark with a reason, which the human approves. Otherwise SendMessage the full report to QA. QA has 3 attempts, then escalate. **Gate.** After acceptance, commit the tests: `NNN: tests`.

**c. Code (Developer).** Up to 3 attempts. The code stays between attempts; each attempt continues from it.
1. `python3 scripts/make_tests.py --reset 5 <project>`
2. Spawn a new `factory-developer` with:
   - the files it may read: `git -C <project> ls-files` minus test paths
   - its exact command: `python3 <absolute factory repo path>/scripts/make_tests.py <project>`
   - from attempt 2 on, the previous attempt's summary, its last `make_tests` report and the reason the attempt failed (isolation rule above)
3. If its final reply disputes a test or asks for a dependency, escalate to the human. It costs no attempt.
4. Otherwise check the work yourself:
   - `git -C <project> status --porcelain --ignored` shows no test path changed or added. If one did, the attempt fails; ask the human before reverting or deleting anything.
   - `make_tests.py --full <project>` shows every committed test passed, with none failed or deselected. Skipped tests are allowed only if they are in the skip baseline from step a; any new skip fails the check.
   - Run the project's linter, type checker and build if it has them configured (`pyproject.toml`, `Makefile`, CI config).
   Any failure ends the attempt.
5. If all 3 attempts fail, escalate. **Gate** when green, then commit: `NNN: code`.

**d. Mutation testing.** Needs `[tool.mutmut]` in the project's `pyproject.toml` (`source_paths = ["app/"]`, `pytest_add_cli_args_test_selection = ["tests/"]`) and `mutmut` in its `.venv`. If either is missing, ask the human: skip mutation testing or stop.
1. Copy the project to a temp dir (without `.git`, `venv`, `mutants`); mutmut writes `mutants/` there, never in the real project.
2. Scope to the task's changed source files with name globs: `<project .venv python> -m mutmut run app.api.routes.tasks.*` (dots, no `.py`). Then `-m mutmut export-cicd-stats` and read `mutants/mutmut-cicd-stats.json`.
3. Score = `killed / (killed + survived + timeout + suspicious + no_tests + segfault + check_was_interrupted_by_user)`. Not `killed / total`: `total` counts mutants that weren't run. A mutant no test reaches (`no_tests`) counts as survived. A crashed (`segfault`) or interrupted mutant isn't killed and counts as survived too. Nothing to mutate scores 1.0.
4. Score ≥ 80% passes. Lower: get the survivors (`survived`, `no tests`, `segfault`, `check was interrupted by user`) with `-m mutmut results --all true` and `-m mutmut show <name>`, and SendMessage them to QA only (stage "mutation testing", 3 attempts). Never to the Developer. Tests added here pass the step b gate and are committed. If a new test fails on the current code, go back to step c for a new attempt; the Developer gets only the `make_tests` report.

**e. Review.** Spawn `factory-reviewer` with `git -C <project> diff <default branch>...HEAD` and the reports. `changes_requested` sends the task back to step c (a new attempt, with the remarks). **Gate.**

**f. PR.**
1. **Gate (push):** show the branch and the commits, then ask "may I push?". "Rework" sends the comment to the Developer (step c, no attempt cost). Only after a yes: `git push -u origin <branch>` and `gh pr create` (body: task, spec link, test/mutation/review summary).
2. Ask the human to merge. Check with `gh pr view --json state,mergeStateStatus`:
   - CI red → step c (a new attempt; the CI log stays with you).
   - Rework on the PR → switch to the task branch, step c with the comments (no attempt cost); pull the branch first with `git pull --ff-only` (diverged → ask the human); then push to the same PR after the usual gates, only if it is still open. A PR already merged or closed is handled as on accept, and the comments are dropped.
   - Closed without merge → escalate.
   - Merged → switch to the default branch, `git pull`, next task.

## 4. Feature acceptance

When every task is merged, create `factory/<feature-slug>-acceptance` from the default branch. Spawn `factory-qa` (stage "feature acceptance"). It writes end-to-end tests, you run them with `--full` and send it the report. QA writes each defect as a new `Bug` task file in `<project>/tasks/`. **Gate.** Commit, then do step 3f for this branch. New tasks go back to step 3.

## Escalate

Stop the current task and tell the human:
- what failed
- the branch
- each attempt's summary and report
- your hypothesis of the cause
- one suggested factory change (a prompt, a test, a check or the environment)

Then wait for the human's decision.

## Not in this prototype

Auto-approval counters, Docker isolation (tests run in a temp copy on the host) and token logging. Say so if the human asks.
