# Development reference

## Tasks

- `tasks/` holds the tasks of a project. In this repo, they cover building the factory. In a target project, they are the tasks the PO writes.
- One task = one Markdown file named `NNN-short-slug.md`, e.g. `001-create-note.md`. The number is the task ID in branches and commits.
- Each task states its **Type** (`Story` or `Bug`) and **Blocked by** links to the tasks that must be merged first.
- Write every task from [tasks/template.md](../tasks/template.md).

## Setup

`make install` creates `venv/` and installs the `dev` group from `pyproject.toml` (pytest, ruff) and LangGraph. Run it once, after obtaining the environment-change approval required by [AGENTS.md](../AGENTS.md).

## Prototype usage

Known projects are listed in [projects-path.md](../.claude/skills/factory/projects-path.md).

```text
python -m orchestrator start <project> <feature-slug> "<request>"
python -m orchestrator resume <thread> accept|rework [comment]
python -m orchestrator resume <thread> answer "<text>"
python -m orchestrator retry <thread>
python -m orchestrator status <thread>
```

`retry` runs the unfinished step again after an error (for example a bad agent reply), with the saved state and the human's earlier answers.

Code paths in this document are relative to the repository root.
