# Agents Fabric

Instructions for agents building the factory. Factory agents never receive this file. Each gets the target project's `AGENTS.md`, `agents/global.md` and its role prompt.

## Required rules

- Work test-first. Write a failing test in `tests/`, then the code.
- Make surgical changes. Touch only what the task needs: don't improve or refactor adjacent code, comments or formatting, and match the existing style. Remove only what your change made unused; mention other dead code instead of deleting it.
- Run `make check` (ruff and pytest) before finishing. Fix failures and rerun until it passes.
- Ask for approval before commands that delete code or files, change environments, or push Git changes.
- Ask the human before adding a factory role.
- `make selftest` makes real `claude -p` calls and spends subscription tokens. Re-run it after every Claude Code update and every change of launch flags or `config/` (design §12). It is not part of `make check`.
- Keep role prompts minimal. Every line costs tokens on every run, and edits reset that stage's auto-approval counter.
- [docs/dark-factory-design.md](docs/dark-factory-design.md) is the specification (in Russian) and source of truth. Fix other documents when they disagree.
- Keep the specification, factory rules, workflow, global prompt, role prompts and permission settings consistent in the same change.

## Read when relevant

- For project background, status or stack, read [docs/context.md](docs/context.md).
- Before changing roles, prompts, permission settings, orchestration or agent execution, read [docs/architecture.md](docs/architecture.md).
- Before changing isolation, limits or gates, read [docs/factory-rules.md](docs/factory-rules.md).
- For stage order, approvals, retries or escalation, read [docs/factory-workflow.md](docs/factory-workflow.md).
- Before creating tasks, setting up the project or running the prototype, read [docs/development.md](docs/development.md).
