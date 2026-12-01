# Development reference

## Tasks

- `tasks/` holds the tasks of a project. In this repo, they cover building the factory. In a target project, they are the tasks the PO writes.
- One task = one Markdown file named `NNN-short-slug.md`, e.g. `001-create-note.md`. The number is the task ID in branches and commits.
- Each task states its **Type** (`Story` or `Bug`) and **Blocked by** links to the tasks that must be merged first.
- Write every task from [tasks/template.md](../tasks/template.md).

## Setup

`make install` creates `venv/` and installs the `dev` group from `pyproject.toml` (pytest, ruff, pytest-cov, mutmut) and LangGraph. Run it once, after obtaining the environment-change approval required by [AGENTS.md](../AGENTS.md).

## Checks

- `make check`: ruff, then the whole test suite with line and branch coverage of `orchestrator/graph.py`. Coverage below 100% fails. It shows only that code ran.
- `make mutation`: mutation score of `orchestrator/graph.py` (mutmut, in a temporary copy, about a minute and a half). It fails below the factory's 80% and prints the surviving mutants. Run it after changing `graph.py` or its tests. It isn't part of `make check`.

## Role evals

`make evals` runs every role on a small fixture project with real `claude -p` calls (9 calls, one per case) and judges the result with code checks only. It spends subscription tokens, so the human runs it; it isn't part of `make check`. Run it after changing `agents/*.md`, `orchestrator/replies.py`, the launch flags, `config/`, the model or the Claude Code version. The offline tests of the checks are part of `make check`.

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

Each wait takes only its own words, spelled exactly:

| Waiting at | `resume <thread> …` |
|---|---|
| A stage gate, including push | `accept`, or `rework [comment]` |
| PO questions | `answer "<text>"` |
| Merge | `accept` (check the PR again) |

`accept` takes no further words, and `answer` takes exactly one non-blank quoted text. Anything else is refused and nothing changes. A thread saved by an older version that stopped with `KeyError: 'answer'` asks its questions again after `retry`; `resume <thread> answer "<text>"` does the same and drops that text, so answer once more.

After the PO and the Reviewer, the run stops if they changed a file they may not. The orchestrator compares the changed, untracked and git-ignored files with a snapshot taken before the role ran, so files that were already there don't count. It doesn't look into `venv`, `.venv`, `node_modules`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache` or `.git`.

`retry` runs the unfinished step again after an error (for example a bad agent reply), with the saved state and the human's earlier answers.

Code paths in this document are relative to the repository root.
