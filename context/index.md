# Codebase Context & Navigation

Agents Fabric coordinates role-based software delivery through a resumable Python CLI. The design targets a Telegram-to-PR factory. The current implementation includes a LangGraph workflow, host adapters with real `claude -p` launches, tests, mutation analysis and the project formatter run in a no-network Docker container, and offline tests. A separate `diagnose` command runs a bounded agent loop over its own MCP server (first live run: AM-20, PR 94). A complete real-agent workflow remains unverified.

## Navigation map

- [Architecture](architecture.md) describes the layers (`domain`, `application`, `infrastructure`), guardrails and the implemented lifecycle.
- [Module catalog](modules.md) locates entrypoints, hubs and test coverage.
- [Signatures](signatures.md) indexes extracted functions and methods.
- [Dependencies](dependencies.md) separates runtime requirements from graph heuristics.
- [Conventions and invariants](conventions.md) records development checks and workflow constraints.
- [Repository instructions](../AGENTS.md) contain the required operating rules.
- [Architecture decision record](../docs/adr/0001-architecture-and-ai-boundary.md) records the layers and the AI boundary.
- [Threat model](../docs/security/threat-model.md) covers trust boundaries, commands and logs.
- [Design specification](../docs/dark-factory-design.md) remains the source of truth.
- [Development reference](../docs/development.md) covers setup and prototype operation.

## Context scope and maintenance

The signature index covers production Python modules under `domain/`, `application/`, `infrastructure/`, `orchestrator/` and `scripts/`, plus `.claude/hooks/developer_guard.py`. Tests are described in the module catalog. Extraction artifacts and heuristic dependency/call graphs live in ignored local `.context_cache/`.

Use `make context-refresh` and `make context-verify` with `SKILL_DIR` pointing to the installed `codebase-context-generator` skill, or set `CODEBASE_CONTEXT_SKILL_DIR` as the default. Verification compares signatures with current sources and checks context links. Review prose freshness and dynamic import/call relationships manually. Consult source for complete signatures and nested graph stages.
