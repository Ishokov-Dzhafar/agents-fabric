# System Architecture

## Overview

A CLI-driven LangGraph workflow coordinates PO, QA, Developer and Reviewer stages. Graph state is checkpointed in SQLite. A `Ports` protocol separates orchestration from agent launches, project files, tests, mutation analysis, Git and GitHub operations.

The [design specification](../docs/dark-factory-design.md) describes the intended factory. The implemented adapters run agents, Git and GitHub on the host; project tests, mutmut and the project formatter run in a no-network Docker container. Telegram entry and earned auto-approval remain planned. Actual `claude -p` adapters exist, while the full real-agent workflow remains unverified.

```mermaid
graph TD
    Human[Human CLI commands] --> CLI[orchestrator.__main__]
    CLI --> Graph[LangGraph workflow]
    CLI --> SQLite[SQLite checkpoints]
    Graph --> Ports[Ports protocol]
    Ports --> Local[LocalPorts host adapters]
    Local --> Guards[domain.guards check_command and check_ref]
    Guards --> Git
    Local --> Agent_[AgentPort]
    Agent_ --> LLM[llm.ClaudeAgent / ApiReviewerAgent]
    LLM --> Agent[claude -p role process]
    Local --> Git[git and gh]
    Local --> Container[infrastructure/container.py]
    Container --> Checks[Docker container: pytest, mutmut and formatter]
    Local --> Workspace[Test-free Developer workspace]
    Workspace --> MCP[make_tests MCP server]
    MCP --> Hidden[Temporary copy with hidden project tests]
    Agent --> Replies[Strict JSON reply validation]
    Replies --> Graph
```

## Subsystems

- [Package layers](../docs/architecture.md#package-layers) records the packages and the import rules: the layers `domain`, `application` and `infrastructure` are top-level folders in the repository root, with dependencies only `infrastructure` to `application` to `domain`. [ADR 0001](../docs/adr/0001-architecture-and-ai-boundary.md) explains the decision.
- [CLI](../orchestrator/__main__.py) validates command shapes, selects a thread, opens checkpoints, streams stage events and prints JSON status. `resume` supplies a gate reply (after a failed gate step it first forks the checkpoint, so LangGraph does not replay the old reply). `start`, `resume` and `retry` accept `--provider <name> [--client <name>]` directly after the command word; `start` resolves the run profile against the project's policy, and on `resume` or `retry` the option switches a paused thread to another allowed provider that has an adapter. `retry` reruns a failed pending node; on an escalated thread it continues at the node the escalation recorded (`resume_at`, from the `CONTINUE` table in `graph.py`) and logs one `replay` event. `status` of an unknown thread exits 2 with `thread <id>: not found`.
- [Graph](../application/graph.py) fixes stage order, declares state requirements, routes retries and escalations, pauses a run with status `waiting_provider` when an agent fails with category `limit` or `unavailable` (the CLI status prints the category's phrase; other categories fail the node as before), and keeps agent execution separate from interrupt gates.
- [State](../application/state.py) stores project and feature identity, task dependencies, current branch, checked paths, committed sources, reports, mutation score, attempts, usage, per-stage `usage_detail` (provider, model, input and output tokens), the run profile and terminal status.
- [Ports](../application/ports.py) defines the side-effect boundary. [`LocalPorts`](../infrastructure/local_ports.py) launches agents, verifies project files, runs tests and mutation checks, manages branches and commits, pushes and opens PRs.
- [LLM](../infrastructure/llm/README.md) owns Claude CLI launches, MCP and permission file preparation, response decoding and prompt assembly. `LocalPorts` takes an `AgentPort`, a `RunProfile` and an optional `EmbeddingPort` in its constructor, `ClaudeAgent` by default. [config.py](../infrastructure/llm/config.py) loads the project's provider policy and resolves and checks the profile; [errors.py](../infrastructure/llm/errors.py) classifies failures into `ErrorCategory`. [adapter.py](../infrastructure/llm/adapter.py), [review_reply.py](../infrastructure/llm/review_reply.py) and [review_tools.py](../infrastructure/llm/review_tools.py) hold the model-driver contract, the strict Reviewer reply parsers and the read-only review tools; [role_tools.py](../infrastructure/llm/role_tools.py) is the shared per-role read side planned for all clients, not yet wired in; [api_reviewer.py](../infrastructure/llm/api_reviewer.py) runs them over the OpenAI or Anthropic HTTP drivers through [transport.py](../infrastructure/llm/transport.py), for the `api` client of `claude` and `codex` (review and explain stages, model declared in the project's policy, admitted by a qualification record). Only the `claude` provider has a CLI adapter today (`bootstrap.ADAPTERS`). A thread saved before E5 resolves to `LEGACY_PROFILE`.
- [Application](../application/agent.py) declares the AI-call port `AgentPort` with `AgentResult` and `AgentError`. It imports only the standard library. `Ports` includes `AgentPort`. `AgentError` carries an `ErrorCategory`; `Usage` and `RunProfile` live here too.
- [Container](../infrastructure/container.py) is the only module that calls `docker`: `run_container` starts the test image with no network, a read-only app and tests, a tmpfs `/work`, a pids limit and user `nobody`, and reads bounded reports from `/out`. `image_ready`, `docker_ready` and `build` check or build the image, which is built only by [build_image.py](../scripts/build_image.py) from [test.Dockerfile](../docker/test.Dockerfile) after the human types `yes`. A missing Docker daemon or image raises `SandboxError`, which `Ports.check_sandbox` surfaces before any token is spent. [Hooks](../infrastructure/hooks.py) read the project's declared formatter and take back only the changes the stage may write (`stage_allows`); the formatter runs through [hooks_in_container.py](../scripts/hooks_in_container.py).
- [Processes](../infrastructure/process.py) provides subprocess execution shared by LLM and host adapters, with technical progress metadata in logs.
- [Workspace](../infrastructure/workspace.py) copies a project without tests or Git metadata for the Developer and applies permitted changes back. It re-exports the prompt helpers from `infrastructure/llm/context.py` for existing callers. Its path predicates come from [path rules](../domain/path_rules.py), which the [Developer guard](../.claude/hooks/developer_guard.py) loads by file path.
- [Guardrails](../domain/guards.py) hold `check_command`, `check_ref` and `git_argv`, which prefixes git calls with `NO_HOOKS` (`core.hooksPath=/dev/null`). `infrastructure/process.py` runs every command through `check_command`: `git` and `gh` only with the subcommands the factory uses and without options that run a program or write a file. `LocalPorts` and the CLI `start` command check branch and feature names with `check_ref`. `GuardError` messages never repeat the refused value.
- [Replies](../domain/replies.py) defines exact JSON keys for each role/stage and validates types, task paths and verdict consistency.
- [Retrieval contracts](../domain/retrieval.py) define source files, chunks, validated search queries, results and embedding profiles with `RetrieverPort` and `EmbeddingPort`. Chunk identities use content hashes, source paths, starting lines and part numbers.
- [Ollama embeddings](../infrastructure/retrieval/ollama.py) implement `EmbeddingPort` with fixed local HTTP transport, document/query prefixes and batches of 16. The profile lazily caches the model digest. Bounded JSON responses must contain finite 768-dimensional vectors, and transient failures receive up to two retries per request. Tests inject a transport.
- [Retrieval index](../infrastructure/retrieval/sqlite_index.py) implements `RetrieverPort` with SQLite FTS5 BM25 and cosine search. Full replacements commit chunks, search entries, optional Float32 vectors, embedding profile and snapshot identity atomically. Search filters each branch by path prefix, kind, document type and component before ranking up to 50 candidates, then sums reciprocal ranks with k=60. It resolves equal fused scores by chunk identity, deduplicates chunks and applies `top_k` after fusion, returning snapshot metadata. Without an embedder or stored profile it uses BM25 alone. `nearest` returns up to 50 cosine-ranked chunk identities without a similarity threshold. A mismatched embedding profile raises `profile_mismatch`.
- [Python chunking](../infrastructure/retrieval/chunks_python.py) parses supplied source text with `ast` and recurses through module and class bodies. Functions retain their nested definitions. The [shared splitter](../infrastructure/retrieval/split.py) normalizes line endings and limits each chunk to 3000 UTF-8 bytes while retaining source line ranges and the supplied file hash.
- [Markdown chunking](../infrastructure/retrieval/chunks_markdown.py) separates sections at headings outside fenced blocks and records their heading ancestry in each symbol. It delegates section ranges, including introductory text, to the shared splitter.
- [Kotlin chunking](../infrastructure/retrieval/chunks_kotlin.py) parses `.kt` and `.kts` with tree-sitter, retaining qualified declaration symbols and recursing through class and object bodies. Parser errors use whole-file module splitting. Declarations sharing a line retain overlapping ranges with distinct part numbers for each starting line.
- [Retrieval file list](../infrastructure/retrieval/files.py) returns the only project files that may be indexed, so hidden tests and secrets never reach the index.
- [Project indexing](../infrastructure/retrieval/project.py) combines the permitted file list, Python, Kotlin and Markdown chunkers and SQLite index. `reindex` passes all sources and an optional embedder to the [indexing use case](../application/retrieval.py), which prepares every chunk before replacing the snapshot once and returns file, chunk and newly embedded text counts with the snapshot identity. Matching-profile vectors are reused by the hash of the embedded text, and each new content is embedded once. Invalid vectors or embedding failures preserve the previous snapshot. The index path uses the resolved project path hash under the factory runs directory. The [retrieval CLI](../infrastructure/retrieval/commands.py) implements `retrieval index <project>`, loading project policy before indexing and returning JSON counts and snapshot identity, and `retrieval search <project> (--diff|--error) <file> [--doc-type code|doc|adr]... [--component <folder>]`, which validates a bounded UTF-8 input file, reindexes only when the index already exists and returns the top chunks with line numbers or `no_evidence` as JSON, and `retrieval explain <project> (--diff <file>|--error <file>) [--provider <name>] [--client <name>]`, which resolves the profile like `start`, runs one read-only `("reviewer", "explain")` call over the retrieved chunks, requires `citations` or an explicit `insufficient_evidence` refusal (without calling the agent when there are no chunks), checks every cited chunk_id and reports `stale` when a cited file changed since retrieval. The [query builder](../application/retrieval.py) `build_query` keeps only diff change lines or the tail of an error trace, truncated to 3000 UTF-8 bytes without splitting characters. [`LocalPorts`](../infrastructure/local_ports.py) gives the Developer's `code` stage the top 8 index fragments matching the first 3000 bytes of the task file as untrusted `repository_context` when the project index exists; a retrieval failure leaves the stage unchanged with a `retrieval_skipped` event.
- [Role tools MCP server](../orchestrator/role_tools_server.py) publishes the shared tools of one role and stage over stdio and journals every call before it runs (UT-9; not yet launched by the Claude adapter, UT-10).
- [MCP test server](../orchestrator/make_tests_server.py) exposes a parameterless `make_tests` tool. It combines Developer code with hidden project tests in a temporary copy and returns a bounded report.
- [Logging](../infrastructure/logs.py) validates closed event metadata and writes owner-only debug and error logs, rejecting symlinks at the final log-file entries. Exception diagnostics retain structural frames. CLI and MCP boundaries return safe error notices. Logging failures warn without replacing the original operation outcome.

## Diagnostic agent

`diagnose` in the [CLI](../orchestrator/__main__.py) bypasses the graph: `AgentRunner` asks one tool-less `claude -p` for the next action and runs tools through a stdio MCP server started by the hidden `mcp-server` mode. It stops before the destructive `save_patch_proposal`. See [the architecture page](../docs/architecture.md#diagnostic-agent-e12).

## Lifecycle

1. `start` records the request and project path. PO clarifies questions until it writes a specification. Human gates approve the specification and task list.
2. Tasks are selected in ID order once their `blocked_by` dependencies have merged. Each task starts a branch from the updated default branch. Specification and task files are committed when needed.
3. QA writes tests. The factory checks that they fail before implementation, validates changed paths, and waits for approval before committing them.
4. Developer receives a test-free copy and a fresh role context. Up to five `make_tests` calls are available per run. The factory copies allowed edits back, verifies code and checks paths before the code approval gate and commit.
5. Mutation testing targets changed Python sources. Scores below 80% send survivors to QA for stronger tests. Failing strengthened tests route back to Developer. Reviewer receives the latest report, mutation score and branch diff.
6. Review and push gates precede `open_pr`. The factory waits for human merge acknowledgement, checks PR state and CI, then advances to the next task. Closed PRs escalate and red CI returns to Developer.
7. QA acceptance can create further bug tasks. Their file numbers must continue consecutively from the highest task id, in reply order. Invalid numbering raises `ReplyError` before the gate so `retry` repeats QA. The gate checks again for saved states from older code and returns invalid numbering to QA with feedback. An accepted defect-free result sets status to `done`.

## Persistence and failure handling

Checkpoints live in `.runs/orchestrator.sqlite`, overridden by `FACTORY_RUNS_DIR`. Gate payloads advertise their accepted reply words. Agent nodes and gate nodes stay separate because LangGraph restarts an interrupted node when resuming.

The graph allows three attempts per bounded stage and three answered PO question rounds before escalation (`MAX_QUESTION_ROUNDS`). Human rework reruns the stage without consuming an additional attempt. Protocol and missing-state failures leave a pending node for CLI `retry`. PO and Reviewer snapshots detect writes outside their permitted scope, including changes to already-dirty files.

`make check` runs Ruff, the `lint-imports` layer contracts, pytest with graph coverage and the Bandit security hooks. Current `verify_code` runs pytest in the test container. Target lint, type and build checks described by the design remain future integration work.
