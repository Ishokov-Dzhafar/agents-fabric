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

## Project overview

Agents Fabric is a Python 3.12+ LangGraph factory that coordinates PO, QA, Developer and Reviewer stages through a resumable CLI. Host adapters exist for Claude, tests, mutation analysis and GitHub. Telegram entry, Docker isolation and earned auto-approval remain planned.

## Commands

Run commands from the repository root with its existing virtual environment.

```bash
make lint
make test
venv/bin/pytest tests/test_orchestrator_graph.py
make check
```

`make check` requires 100% line and branch coverage of `orchestrator/graph.py`. Run `make mutation` after graph or graph-test changes. Setup uses `make install` and remains subject to environment-change approval. There is no separate build or type-check target.

The application entrypoint is `python -m orchestrator`, with `start`, `resume`, `retry` and `status` commands. Consult [development](docs/development.md) before running the prototype.

## Architecture and generated context

- [Context index](context/index.md)
- [Architecture and lifecycle](context/architecture.md)
- [Module catalog](context/modules.md)
- [Signature index](context/signatures.md)
- [Dependencies and extraction limitations](context/dependencies.md)
- [Conventions](context/conventions.md)

`orchestrator/__main__.py` is the CLI entrypoint. `graph.py` owns stage order. `ports.py` owns side effects, and `workspace.py` shares path rules with `.claude/hooks/developer_guard.py`. Generated graphs are navigation aids with heuristic import/call resolution.

## Invariants

Keep agent nodes separate from interrupt gates. Preserve hidden-test isolation, exact role reply validation, checked-path commits, bounded retries and human push approval. The design specification remains authoritative when generated context and intended behavior differ.

## Generated context maintenance

After code changes, refresh the manifests and signatures, update affected context pages, and run the verifier. Locate the installed `codebase-context-generator` skill scripts on the current machine. On the generating machine they are in `/Users/jafar/.codex/skills/skills/codebase-context-generator/scripts`.

```bash
SKILL_DIR=/Users/jafar/.codex/skills/skills/codebase-context-generator
python3 "$SKILL_DIR/scripts/ast_scanner.py" --root . --summary && \
python3 "$SKILL_DIR/scripts/dependency_graph.py" --manifest .context_cache/ast_manifest.json && \
python3 "$SKILL_DIR/scripts/symbol_graph.py" \
  --manifest .context_cache/ast_manifest.json \
  --save-graph .context_cache/symbol_graph.json \
  --export-signatures context/signatures.md && \
python3 "$SKILL_DIR/scripts/verify_context.py" --root .
```

The scripts are external skill resources. Adjust `SKILL_DIR` when the skill is installed elsewhere. Review heuristic graph output against source, including dynamic imports and files under hidden directories.
