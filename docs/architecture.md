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

## Agent configuration

- `agents/global.md` is the factory's global `AGENTS.md`, given to every role first.
- `agents/*.md` contains role prompts.
- `config/*settings.json` contains per-run permission settings. The Developer and the read-only Reviewer get their own.

## Prototype implementation

Until the LangGraph orchestrator exists, the [/factory skill](../.claude/skills/factory/SKILL.md) makes a Claude Code session the orchestrator. Roles run as subagents from `.claude/agents/factory-*.md`, which point at `agents/*.md`.

- `scripts/make_tests.py` is the Developer's only way to run code. It runs pytest in a temp copy and returns a short report with no test source.
- `.claude/hooks/developer_guard.py` keeps the Developer away from tests, test config and repo settings.
- Tests for both are in `tests/`.
- The LangGraph orchestrator is in `orchestrator/`. Its LLM adapter and prompt assembly live in [`orchestrator/llm/`](../orchestrator/llm/README.md). `LocalPorts` takes an `AgentPort` ([`orchestrator/application/agent.py`](../orchestrator/application/agent.py)) for role launches, `ClaudeAgent` by default. Tests run the workflow with fake ports, and real-agent verification remains covered by step 0.
- `scripts/role_evals.py` (`make evals`) checks each role's work on a fixture project through `LocalPorts.run_agent` ([development reference](development.md#role-evals)).

Code paths in this document are relative to the repository root.
