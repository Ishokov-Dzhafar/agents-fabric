# Factory architecture

## Roles (v1)

| Role | Does | Prompt |
|---|---|---|
| PO | Clarifying questions, spec, ordered tasks | [agents/po.md](../agents/po.md) |
| QA | Tests before code, mutation testing, feature acceptance | [agents/qa.md](../agents/qa.md) |
| Developer | Production code, never sees tests | [agents/developer.md](../agents/developer.md) |
| Reviewer | Read-only check against the spec | [agents/reviewer.md](../agents/reviewer.md) |

## Orchestration

The orchestrator is Python + LangGraph code. It fixes the stage order, runs `claude -p` per role in a clean context, runs code only in a Docker container with no network (`make_tests`), and opens PRs.

Telegram → PO spec ✋ → PO tasks ✋ → for each task, QA tests ✋ → Developer ⇄ `make_tests` ✋ → mutation testing ≥ 80% → Reviewer ✋ → PR → human merge. ✋ is a human gate until the stage earns auto-approval.

The [factory workflow](factory-workflow.md) contains flow diagrams and the retry/escalation table.

## Package layers

This section is the one record of the packages and import rules; other documents link here.

| Package or module | Holds | May import |
|---|---|---|
| `orchestrator/domain/` | Reply formats and checks, test and protected path rules | Standard library and `domain` |
| `orchestrator/application/` | LangGraph workflow, state, `Ports` and `AgentPort` | `domain`; LangGraph |
| `orchestrator/infrastructure/` | LLM adapter, git, `gh`, tests, processes, logs, SQLite and wiring | `application`, `domain` |
| `orchestrator/__main__.py`, `orchestrator/make_tests_server.py` | Entry points, outside the layers | The layers |

`make check` enforces this with `lint-imports` ([`pyproject.toml`](../pyproject.toml), `[tool.importlinter]`; the stdlib-only contract is [`scripts/import_contracts.py`](../scripts/import_contracts.py)) and Ruff:

- Dependencies go only `infrastructure` → `application` → `domain`.
- The entry points are the only exceptions: any other new module or package directly under `orchestrator/` must be a layer, and no layer imports an entry point.
- `domain` has no LangGraph, MCP or LLM SDKs; `application` has no MCP or LLM SDKs. These are lists of packages, so add a new SDK to them.
- `domain` and `application` may not import `importlib` (`TID251`): `lint-imports` doesn't see dynamic imports.
- `scripts/` and `.claude/hooks/` don't follow the layers. The hook loads `domain/path_rules.py` by file path.

Not caught by these checks: `application` or `infrastructure` importing `scripts`, code in a subfolder without `__init__.py`, and `__import__`. `infrastructure/local_ports.py` loads `scripts/make_tests.py` by file path.

## Agent configuration

- `agents/global.md` is the factory's global `AGENTS.md`, given to every role first.
- `agents/*.md` contains role prompts.
- `config/*settings.json` contains per-run permission settings. The Developer and the read-only Reviewer get their own.

## Prototype implementation

Until the LangGraph orchestrator exists, the [/factory skill](../.claude/skills/factory/SKILL.md) makes a Claude Code session the orchestrator. Roles run as subagents from `.claude/agents/factory-*.md`, which point at `agents/*.md`.

- `scripts/make_tests.py` is the Developer's only way to run code. It runs pytest in a temp copy and returns a short report with no test source.
- `.claude/hooks/developer_guard.py` keeps the Developer away from tests, test config and repo settings, and denies a call (exit 2) when it cannot check it. Its path rules are in `orchestrator/domain/path_rules.py`; `orchestrator/infrastructure/workspace.py` applies them to the Developer's copy.
- Tests for both are in `tests/`.
- The LangGraph orchestrator is in `orchestrator/`. Its LLM adapter and prompt assembly live in [`orchestrator/infrastructure/llm/`](../orchestrator/infrastructure/llm/README.md). `LocalPorts` ([`orchestrator/infrastructure/local_ports.py`](../orchestrator/infrastructure/local_ports.py)) takes an `AgentPort` ([`orchestrator/application/agent.py`](../orchestrator/application/agent.py)) for role launches, `ClaudeAgent` by default. The graph's side-effect interface `Ports` is declared in [`orchestrator/application/ports.py`](../orchestrator/application/ports.py). Tests run the workflow with fake ports, and real-agent verification remains covered by step 0.
- `scripts/role_evals.py` (`make evals`) checks each role's work on a fixture project through `LocalPorts.run_agent` ([development reference](development.md#role-evals)).

Code paths in this document are relative to the repository root.
