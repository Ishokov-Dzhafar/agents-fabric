# Agents Fabric

A personal "dark factory": AI agents take a task from a Telegram message to a pull request. The human approves stages, merges and deploys.

This file is for agents **building** the factory. Factory agents never receive it. Each one gets the target project's `AGENTS.md`, the global `AGENTS.md` and its own role file.

## Status

Design phase. The orchestrator graph exists in `orchestrator/` and is tested with fake ports only; real agents aren't wired in. Next is build step 0, the security self-test (design §12).

## Roles (v1)

| Role | Does | Prompt |
|---|---|---|
| PO | Clarifying questions, spec, ordered tasks | [agents/po.md](agents/po.md) |
| QA | Tests before code, mutation testing, feature acceptance | [agents/qa.md](agents/qa.md) |
| Developer | Production code, never sees tests | [agents/developer.md](agents/developer.md) |
| Reviewer | Read-only check against the spec | [agents/reviewer.md](agents/reviewer.md) |

The **orchestrator** is Python + LangGraph code, not an LLM. It fixes the stage order, runs `claude -p` per role in a clean context, runs code only in a Docker container with no network (`make_tests`), and opens PRs. Add a new role only after asking the human.

## How it works

Telegram → PO spec ✋ → PO tasks ✋ → for each task: QA tests ✋ → Developer ⇄ `make_tests` ✋ → mutation testing ≥ 80% → Reviewer ✋ → PR → human merge. ✋ is a human gate until the stage earns auto-approval.

## Documents

- [docs/dark-factory-design.md](docs/dark-factory-design.md): the spec (in Russian) and the **source of truth**. When another doc disagrees with it, fix that doc.
- [docs/factory-rules.md](docs/factory-rules.md): the invariants. Read before changing isolation, limits or gates.
- [docs/factory-workflow.md](docs/factory-workflow.md): flow diagrams and the retry/escalation table.
- `agents/global.md`: the factory's global `AGENTS.md`, given to every role first. `config/*settings.json`: the per-run permission settings (Developer gets its own).
- `agents/*.md`: the role prompts. Keep them minimal: every line costs tokens on every run, and any edit resets that stage's auto-approval counter.

When you change one of these, update the others in the same change.

## Tasks

- `tasks/` holds the tasks of a project: in this repo, the work of building the factory; in a target project, the tasks the PO writes.
- One task = one Markdown file named `NNN-short-slug.md`, e.g. `001-create-note.md`. The number is the task ID in branches and commits.
- Each task states its **Type** (`Story` or `Bug`) and **Blocked by**: links to the tasks that must be merged first.
- Write every task from [tasks/template.md](tasks/template.md).

## /factory prototype

Until the LangGraph orchestrator exists, the `/factory` skill ([.claude/skills/factory/SKILL.md](.claude/skills/factory/SKILL.md)) makes a Claude Code session the orchestrator. Roles run as subagents from `.claude/agents/factory-*.md`, which point at `agents/*.md`. Known projects are listed in [.claude/skills/factory/projects-path.md](.claude/skills/factory/projects-path.md).

- `scripts/make_tests.py` is the Developer's only way to run code. It runs pytest in a temp copy and returns a short report with no test source.
- `.claude/hooks/developer_guard.py` keeps the Developer away from tests, test config and repo settings.
- Tests for both are in `tests/`.
- The LangGraph orchestrator is in `orchestrator/`: tests run it with fake ports only, and `LocalPorts.run_agent` stays unverified until step 0. Usage: `python -m orchestrator start <project> <feature-slug> "<request>"`, `resume <thread> accept|rework [comment]`, `resume <thread> answer "<text>"`, `status <thread>`.

## Checks

- `make install` once: creates `venv/` and installs the `dev` group from `pyproject.toml` (pytest, ruff) and LangGraph.
- Work test-first: write a failing test in `tests/`, then the code.
- `make check` runs `ruff check` and `pytest`. It must pass before any change is done.

## Stack

Python, LangGraph, the official `claude -p` on a subscription, Docker, pytest + a mutation tool, a Telegram bot, `gh`. The factory and the target project live in separate repositories. Pilot: `notes-backend`, a notes CRUD service (FastAPI, pytest; in-memory storage now, PostgreSQL later).

# Requirements
- If command delete some code or file, or change environments, or pushing changes automatically to git like (rm -rf , drop, force push, etc) ask me for approve.
- Use Test Driven Development principal in this project.
- After work you checking linters and test. Fix all error of these command and checking again until all errors are fixed.
