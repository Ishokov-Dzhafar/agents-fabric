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

## AI providers

Today `ClaudeAgent` and `ApiReviewerAgent` are the `AgentPort` implementations; the second serves the Reviewer's review and explain stages over the Anthropic, OpenAI or Gemini API (clients `claude/api`, `codex/api` and `gemini/api`, model declared in the project's `[tool.factory.llm.models.<provider>.api]`, key from `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` or `GEMINI_API_KEY`, admission through the qualification store). E5 (planned, not implemented) adds Codex, Gemini (Antigravity CLI and Gemini API Free Tier), DeepSeek through `dsh` and local Ollama behind the same port, each with the full agent contract from [ADR 0001](adr/0001-architecture-and-ai-boundary.md): restricted tools, `make_tests`, hidden tests, verifiable JSON. The provider is chosen by the calling chat or an explicit option, the resolved profile (provider, client, model and effort per role, endpoint, restriction profile) is saved in the run state and changed only explicitly, and each project allows a list of providers and endpoints. There is no automatic fallback. See [spec §8](dark-factory-design.md#провайдеры-ии-e5-запланировано) and [the E5 plan](plans/e5-plan.md).

## Package layers

This section is the one record of the packages and import rules; other documents link here. The three layers are top-level folders in the repository root; `orchestrator/` holds only the entry points. The names are generic: a target project's own `domain/` or `infrastructure/` must never be found before the factory's on `sys.path` (see the note below).

| Package or module | Holds | May import |
|---|---|---|
| `domain/` | Reply formats and checks, test and protected path rules, retrieval types and ports | Standard library and `domain` |
| `application/` | LangGraph workflow, state, `Ports` and `AgentPort` | `domain`; LangGraph |
| `infrastructure/` | LLM adapter, git, `gh`, tests, processes, logs, SQLite and wiring | `application`, `domain` |
| `orchestrator/__main__.py`, `orchestrator/make_tests_server.py`, `orchestrator/role_tools_server.py` | Entry points, outside the layers (`python -m orchestrator` is unchanged) | The layers |

`make check` enforces this with `lint-imports` ([`pyproject.toml`](../pyproject.toml), `[tool.importlinter]`; the stdlib-only contract is [`scripts/import_contracts.py`](../scripts/import_contracts.py)) and Ruff:

- Dependencies go only `infrastructure` → `application` → `domain`.
- The repository may hold only the layers, `orchestrator` and `scripts` as top-level folders or modules with Python files (`tests/`, `venv/` and `mutants/` and hidden folders are not looked into), and `orchestrator/` only `__init__`, `__main__` and `make_tests_server`; anything else fails the `closed_packages` contract, with or without `__init__.py` and from any working directory. No layer imports an entry point or `scripts`.
- `domain` has no LangGraph, MCP or LLM SDKs; `application` has no MCP or LLM SDKs. These are lists of packages, so add a new SDK to them.
- `domain` may not import the database drivers `sqlite3`, `psycopg` or `pgvector`.
- `domain` and `application` may not import `importlib` (`TID251`): `lint-imports` doesn't see dynamic imports.
- `scripts/` and `.claude/hooks/` don't follow the layers. The hook loads `domain/path_rules.py` by file path.

Not caught by these checks: code in a subfolder of a layer without `__init__.py`, and `__import__`. `infrastructure/local_ports.py` loads `scripts/make_tests.py` by file path.

Every Claude role's MCP server `box` (shared role tools; the Developer's also carries `make_tests`, run through `make_tests_server.run_tests`) runs as `python -P -m orchestrator.role_tools_server` with `PYTHONPATH` set to the repository root and the project copy as its working directory. `-P` (Python 3.11+) keeps the working directory off `sys.path`, so a target project's own `domain/`, `application/` or `infrastructure/` folder cannot shadow the factory's; `PYTHONPATH` is still honoured and is how the server finds the factory. The project's pytest runs in the container, so its tests never see the factory's path. Rule: the launch keeps `-P` (`infrastructure/llm/claude.py`, `mcp_config`). Changing the launch flags means re-running `make selftest` (`AGENTS.md`); it has not been re-run since `-P` was added.

## Agent configuration

- `agents/global.md` is the factory's global `AGENTS.md`, given to every role first.
- `agents/*.md` contains role prompts.
- `config/role-settings.json` is the only per-run settings file: it allows nothing and denies the native tools (UT-10). Claude runs with `--tools ""` and one fixed MCP server (`python -P -m orchestrator.role_tools_server`) that carries the shared role tools of [ADR 0002](adr/0002-shared-role-tools.md); the role, stage and path limits live only in `infrastructure/llm/role_tools.py`. QA writes only under a top-level `tests/` or `test/` folder (plus `tasks/*.md` at acceptance), never reads production source files (it reads tests, `tasks/`, `docs/factory/` and, at the tests stage, `pyproject.toml`, `.env.example`, `.env.sample`) and gets an interface summary and surviving mutant fragments from the factory instead. Every role is refused `.runs/` and `logs/` at the project root. The factory writes the summary to `interfaces.md` next to the spec under `docs/factory/` before each `qa/tests` (never committed) and reports only mutant fragments (UT-6b).

## Prototype implementation

The [/factory skill](../.claude/skills/factory/SKILL.md) is deprecated: it only prints that and names `python -m orchestrator` as the replacement. Roles run as subagents from `.claude/agents/factory-*.md`, which point at `agents/*.md`.

- `scripts/make_tests.py` is the Developer's only way to run code. It runs pytest in the project's test container (no network, no token) and returns a short report with no test source. Mutation testing and the project's formatter run in the same container ([development reference](development.md#test-image)).
- `.claude/hooks/developer_guard.py` keeps the Developer away from tests, test config and repo settings, and denies a call (exit 2) when it cannot check it. Its path rules are in `domain/path_rules.py`; `infrastructure/workspace.py` applies them to the Developer's copy.
- Tests for both are in `tests/`.
- The LangGraph workflow is in `application/graph.py`, with CLI entry points in `orchestrator/`. Its LLM adapter and prompt assembly live in [`infrastructure/llm/`](../infrastructure/llm/README.md). `LocalPorts` ([`infrastructure/local_ports.py`](../infrastructure/local_ports.py)) takes an `AgentPort` ([`application/agent.py`](../application/agent.py)) for role launches, `ClaudeAgent` by default. The graph's side-effect interface `Ports` is declared in [`application/ports.py`](../application/ports.py). Tests run the workflow with fake ports, and real-agent verification remains covered by step 0.
- `scripts/role_evals.py` (`make evals`) checks each role's work on a fixture project through `LocalPorts.run_agent` ([development reference](development.md#role-evals)).
- `infrastructure/retrieval/sqlite_index.py` combines filtered FTS5 BM25 and cosine candidates using reciprocal rank fusion with k=60 and up to 50 candidates per branch. It orders equal scores by chunk identity and applies `top_k` after fusion. Without an embedder or stored embedding profile, search uses BM25 alone. A profile mismatch raises `profile_mismatch`. Each chunk has a header (path, symbol, component) that is part of the embedded text; the schema version is stored in `meta['schema']`, and an index with an older schema is recreated. Both branches apply the `path_prefix`, `kinds`, `doc_types` and `component` filters in SQL, before the candidate limit.
- `infrastructure/retrieval/ollama.py` implements `EmbeddingPort` for local `nomic-embed-text:latest` at `127.0.0.1:11434`. It prefixes document and query inputs, batches up to 16 texts, validates bounded responses and retries transient failures twice. The embedding profile lazily caches the model digest from `/api/tags`. Tests use an injected transport.
- `infrastructure/retrieval/commands.py` implements `retrieval index <project>`, `retrieval search <project> (--diff|--error) <file> [--doc-type code|doc|adr]... [--component <folder>]` and `retrieval explain <project> (--diff <file>|--error <file>) [--provider <name>] [--client <name>]`. The CLI entry point delegates retrieval arguments before workflow option parsing. Indexing loads project policy first, uses Ollama embeddings by default and prints indexing counts and snapshot identity as JSON. Search validates a bounded UTF-8 input file, requires an existing index before reindexing, and prints the top chunks with line numbers or `no_evidence` as JSON. Explain resolves the profile like `start`, runs one read-only `("reviewer", "explain")` call over the retrieved chunks (CLI or API client), passed as `text` inside `<retrieved_chunk>` boundaries with such tags in the body, `path` and `symbol` escaped, checks every cited chunk_id and reports `stale` when a cited file changed since retrieval. The reply either carries `citations` (chunk_id and a quote of at most 300 characters) or says `insufficient_evidence` and then has no citations, observations or sources. All three commands print indented JSON with non-ASCII text unescaped, except control, format, surrogate and line-separator characters, written as `\uXXXX`; when stdout cannot encode the text, the whole output is ASCII-escaped.
- `LocalPorts` injects repository context for the Developer only: when the project index exists, its `code` stage receives up to 8 fragments (each ≤ 3000 bytes) matching the first 3000 bytes of the task file, added to a copy of the context as `repository_context` and marked as untrusted reference data. The embedder is an injected `EmbeddingPort`, built as `OllamaEmbedder` at the first retrieval. Without an index, or on a retrieval failure, the stage runs unchanged and only a `retrieval_skipped` event reaches the log; no other role receives the key.

Code paths in this document are relative to the repository root.
