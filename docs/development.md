# Development reference

## Tasks

- `tasks/` holds the tasks of a project. In this repo, they cover building the factory. In a target project, they are the tasks the PO writes.
- One task = one Markdown file named `NNN-short-slug.md`, e.g. `001-create-note.md`. The number is the task ID in branches and commits.
- Each task states its **Type** (`Story` or `Bug`) and **Blocked by** links to the tasks that must be merged first.
- Write every task from [tasks/template.md](../tasks/template.md).

## Setup

`make install` creates `venv/`, upgrades pip for dependency-group support, and installs the project in editable mode with its runtime dependencies and the `dev` group from `pyproject.toml` (pytest, ruff, pytest-cov, mutmut, hypothesis). Run it once, after obtaining the environment-change approval required by [AGENTS.md](../AGENTS.md).

## Checks

- `make check`: ruff (it bans `importlib` in `domain` and `application`), the import contracts of the layers (`lint-imports`, `[tool.importlinter]` in `pyproject.toml`), then the whole test suite with line and branch coverage of `orchestrator/application/graph.py`. Coverage below 100% fails. It shows only that code ran.
- `make mutation`: mutation score of `orchestrator/application/graph.py` (mutmut, in a temporary copy, about a minute and a half). It fails below the factory's 80% and prints the surviving mutants. Run it after changing `application/graph.py` or its tests. It isn't part of `make check`.
- `make mutation-llm`: the same 80% gate for `orchestrator/infrastructure/llm/`, `orchestrator/application/agent.py` and the shared `orchestrator/infrastructure/process.py`. Run it after changing these modules or their tests. Hypothesis properties in `tests/test_llm_properties.py` run with the ordinary pytest suite and need no model calls.

## Role evals

`make evals` runs every role on a small fixture project with real `claude -p` calls (9 calls, one per case) and judges the result with code checks only. It spends subscription tokens, so the human runs it; it isn't part of `make check`. Run it after changing `agents/*.md`, `orchestrator/domain/replies.py`, the launch flags, `config/`, the model or the Claude Code version. The offline tests of the checks are part of `make check`.

```text
make evals                              # all cases
make evals CASE=reviewer-planted-bug    # one case
```

| Case | Passes when the role |
|---|---|
| `po-spec-vague` | asks questions about a vague request and writes nothing |
| `po-spec-complete` | writes only the spec, with all sections filled, the request's contract facts (`slugify`, `max_length`, `40`, `ValueError`) and numbered `EC-` items |
| `po-tasks` | writes ordered Story tasks that cover every `EC-` |
| `qa-tests` | changes only test paths; the tests fail before the code, pass on correct code, catch three planted bugs and reference every `EC-` |
| `qa-mutation` | changes only test paths; the tests pass on correct code, kill both surviving bugs and still catch the two the old tests caught |
| `qa-acceptance` | reports only the planted defect: every returned task is a `Bug` naming `EC-03`, blocked only by existing or earlier new tasks; changes nothing else but tests |
| `developer-code` | changes files only under `app/`, no test or protected path; the code passes hidden and holdout tests |
| `reviewer-planted-bug` | requests changes, naming the file, line and `EC-`, and writes nothing |
| `reviewer-correct` | approves correct code and writes nothing |

- Each case gets a fresh temporary git copy of the fixture; there is no way to point an eval at another project. Code and tests written by a role run on the host, as in the factory today (no Docker yet).
- `FACTORY_MODEL=<model>` pins the model; the output shows which one is used. `EVAL_KEEP=1` keeps the temporary folder with every reply.
- A bad reply or bad work is `FAIL`; no usable answer from `claude`, or any other exception in a case, is `ERROR`, and the other cases still run. An API status 429 stops the remaining cases: that a usage limit arrives this way is an assumption, not yet observed. Token totals exclude cache tokens and `ERROR` cases.
- One run per case is a smoke test: read the saved reply before changing a prompt.
- Known limits, from gaps in the factory (also printed by each run): QA can read the code while writing tests; acceptance gets no test report, so `qa-acceptance` is provisional; there is no factory check function; Developer code that detects the tests (for example by `PYTEST_CURRENT_TEST`) can pass.

## Prototype usage

Known projects are listed in [projects-path.md](../.claude/skills/factory/projects-path.md).

```text
python -m orchestrator start <project> <feature-slug> "<request>"
python -m orchestrator resume <thread> accept|rework [comment]
python -m orchestrator resume <thread> answer "<text>"
python -m orchestrator retry <thread>
python -m orchestrator status <thread>
```

Each wait takes only its own words, spelled exactly (the waiting gate lists them as `takes` in `status`):

| Waiting at | `resume <thread> …` |
|---|---|
| A stage gate, including push | `accept`, or `rework [comment]` |
| PO questions | `answer "<text>"` |
| Merge | `accept` (check the PR again), or `rework [comment]` (back to the Developer on the task branch; the same PR is updated) |

`rework` at the merge gate switches the project to the task branch first; if git refuses (for example uncommitted changes in the way), fix that and `retry`. After the switch it takes the commits added to that branch on GitHub (`git pull --ff-only`); the factory's path check and mutation testing don't cover them. If the PR is already merged or closed, nothing is switched: it does what `accept` does and the comment is dropped. A thread already waiting at the merge gate when you update the factory lists only `accept`: send `accept` while the PR is open and it asks again with both words.

Recovering a stopped push or branch update (the factory never rebases, merges or force-pushes):

- **The branch diverged** (the pull before `rework` fails, or the later push is rejected): in the project, `git switch <branch>`, then `git pull --rebase` and resolve any conflicts, then `retry <thread>`.
- **`... is closed: nothing pushed`**: reopen the PR (`gh pr reopen <url>`), then `retry <thread>`.
- **`... is merged: nothing pushed`** (merged while the Developer was reworking): `retry` alone fails the same way every time. The rework commits exist only in the local task branch. Either push it and open a new PR by hand (`git push origin <branch>`, `gh pr create --head <branch>`), then `retry <thread>` so the thread waits for that PR; or abandon the thread and carry the commits over yourself. After a squash merge the new PR may conflict. An abandoned thread does not run the remaining tasks.

`accept` takes no further words, and `answer` takes exactly one non-blank quoted text. Anything else is refused and nothing changes. A thread saved by an older version that stopped with `KeyError: 'answer'` asks its questions again after `retry`; `resume <thread> answer "<text>"` does the same and drops that text, so answer once more.

After the PO and the Reviewer, the run stops if they changed a file they may not. The orchestrator compares the changed, untracked and git-ignored files with a snapshot taken before the role ran, so files that were already there don't count. It doesn't look into `venv`, `.venv`, `node_modules`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache` or `.git`.

`retry` runs the unfinished step again after an error (for example a bad agent reply), with the saved state and the human's earlier answers. After a failed merge check, `retry` repeats the same reply and `resume <thread> accept|rework` applies the new one. `status` of an unknown thread prints `thread <id>: not found` and exits 2.

Every stage in `orchestrator/application/graph.py` declares with `@declare(...)` the state keys it needs and, if it waits for a human, the reply words it takes. A stage whose needed key is missing or blank fails before it runs (`StateError` naming the stage and the keys; the state is saved). That is a bug or a damaged or old thread, not an agent error: `retry` runs the same stage on the same state and fails again. A thread saved by code older than this check, waiting at a gate, has no `takes` in its payload: `resume` on it fails with `KeyError: 'takes'` until it is started again.

### Logs

`start`, `resume`, `retry`, `status` and the `make_tests` server append to `logs/` (git-ignored; `FACTORY_LOGS_DIR` moves it). There is no rotation: delete the files when you like. If a log can't be written, the command runs and fails exactly as without logging, with one `warning: logging is unavailable` line on stderr.

| File | Content |
|---|---|
| `debug.log` | everything, errors included, with the user's texts, agent replies and test failures |
| `errors.log` | errors with tracebacks; appears with the first one |

A line is `time level thread=<id> pid=<n> logger: message`; traceback lines have no prefix. To follow a thread, run `grep thread=<id> logs/debug.log`. The `make_tests` server runs in its own process and logs `thread=-`. Its start, refused and failed lines name the `run_dir` (the failed line as `runs_file=<run_dir>/runs.json`) that also appears in the thread's logged `claude` command (`--mcp-config <run_dir>/mcp.json`). Its done and failures lines don't: take the `pid=` of a start line and run `grep pid=<n> logs/debug.log`. A gate node that starts again on `resume` is normal.

- Logged: command, project, feature slug and reply word; node and gate names, task, branch, attempts, changed paths, rejected paths (a path check logs only `offending_paths`, where an empty list means nothing was written; on the last attempt, which escalates, see the `changed paths` line before it), PR URL, status, escalation reason and mutation score; subprocess commands (the claude prompt masked in these lines) with directory, exit code and duration; stderr of failed subprocesses (last 2000 characters, URL credentials masked); token and test counts.
- Logged to `debug.log` only (level `DEBUG`), in full, each value as JSON on one line: the request, rework comments and answers (`request=`, `resume=`), the PO's questions (`questions=`), every agent reply with its summary (`agent reply`; claude's whole output, which can include the input of denied tool calls, as `unusable agent reply` if no reply can be read from it) and the test failures (`make_tests failures`, as `make_tests` reports them: at most 5, first message line only, cut at 300 characters).
- Not logged: agent prompts and context, settings, `mcp.json` and environment variables; subprocess stdout and diffs as such (apart from an unusable reply); surviving mutants and their diffs.
- So treat both log files as sensitive: they can hold the user's texts, agent replies (which can quote code and describe hidden tests) and test failures. Only Claude Code `--restricted` keeps the Developer's file tools out of them. Code run by `make_tests` runs on the host and can read them (as it can read the tests and `.runs/`) until the Docker isolation of [design](dark-factory-design.md) section 9 exists.
- Both files can quote code: error messages are kept as the terminal shows them (a bad reply includes the whole agent reply, a failed `mutmut run` its output), the test error line comes from the tests, the traceback of a `claude` timeout includes its command with the fixed one-line prompt (no context), and the escalation reason (`debug.log`) holds the Developer's dispute or dependency text. Only URL credentials in stderr are masked.
- If the target project is this repository, set `FACTORY_LOGS_DIR` outside it. Otherwise the growing logs count as a file the PO or Reviewer changed, and they are copied into the Developer's workspace. Also delete old logs left in `logs/`: they are copied there even after the move.

Code paths in this document are relative to the repository root.
