# Module Catalog

## Runtime modules

| File | Key interfaces | Responsibility |
| --- | --- | --- |
| [orchestrator/__init__.py](../orchestrator/__init__.py) | Package marker | Defines the orchestrator package. |
| [orchestrator/__main__.py](../orchestrator/__main__.py) | `main`, `execute`, `refusal` | CLI validation, gate replies and status output. `split_options` reads `--provider` and `--client` directly after `start`, `resume` or `retry`; `choose_ports`, `profile_of`, `saved_profile`, `switch_profile` and `alternatives` pick and switch the run profile. |
| [infrastructure/bootstrap.py](../infrastructure/bootstrap.py) | `open_graph`, `checkpoints`, `saved_state`, `check_adapter`, `local_ports`, `check_profile`, `is_qualified`, `qualification_store`, `API_PROVIDERS` | Builds the graph on `LocalPorts`. Manages the SQLite checkpoint connection for the full command and closes it on return or error. `saved_state` reads a thread without ports; `check_adapter` and `local_ports` serve only providers listed in `ADAPTERS` (`claude`) and the `api` clients of `API_PROVIDERS` (`claude`, `codex`), which `local_ports` builds into an `ApiReviewerAgent` only after `check_profile` finds a current qualification record. |
| [application/graph.py](../application/graph.py) | `build_graph`, `declare`, `attempt`, `add_usage`, `StateError` | Fixed workflow, state contracts, gates, retry budgets and escalation. A `limit` or `unavailable` agent failure pauses the run with status `waiting_provider` (`WAITING_PROVIDER`, `PAUSING`) at the node it recorded. `add_usage` appends per-stage provider, model and token counts. Nested stage functions live inside `build_graph`. |
| [application/state.py](../application/state.py) | `State` | Optional-key `TypedDict` for persisted workflow state, including the run profile and `usage_detail` (per stage: provider, model, input and output tokens, `None` when unknown). |
| [infrastructure/local_ports.py](../infrastructure/local_ports.py) | `LocalPorts` | Adapters for snapshots, Git and PR operations on the host (takes an optional `RunProfile`); tests, mutation analysis and the formatter run in the container. `check_sandbox` verifies Docker and the image. Delegates role runs to an injected `AgentPort` and re-exports its result types and parser for existing callers. Before `qa/tests` writes the interface summary `interfaces.md` next to the spec under `docs/factory/` (no-follow, exclusive create, never in `changed_paths` or commits); `surviving_mutants` returns mutant fragments; `commit` stages and commits only the checked paths, none means no commit. |
| [application/__init__.py](../application/__init__.py) | Package marker | Defines the application layer: workflow, state and ports. |
| [application/ports.py](../application/ports.py) | `Ports`, `SandboxError` | Aggregated side-effect interface of the graph (includes `AgentPort` and `check_sandbox`) and the error for a missing Docker daemon or image. |
| [application/agent.py](../application/agent.py) | `AgentPort`, `AgentResult`, `AgentError`, `ErrorCategory`, `Usage`, `RunProfile`, `RoleSettings` | AI-call port with its result and execution error types. `ErrorCategory` (`limit`, `unavailable`, `auth`, `policy`, `format`, `payment_required`) is carried by `AgentError`. `RunProfile` (provider, client, endpoint, restrictions, per-role model settings; no secrets) is checkpointed with the run. |
| [infrastructure/llm/__init__.py](../infrastructure/llm/__init__.py) | `AgentResult`, `AgentError` | Re-exports the application result and error types. |
| [infrastructure/llm/config.py](../infrastructure/llm/config.py) | `Policy`, `load_policy`, `resolve_profile`, `check_run`, `check_endpoint`, `check_ollama`, `check_capability` | Reads the project's provider policy (`[tool.factory.llm]` in its `pyproject.toml`; without one only Claude is allowed; its `models` table declares the reviewer model of each API client), resolves a `RunProfile` and refuses runs the policy, endpoint overrides or caller identity do not allow, with `policy` errors. `check_capability` refuses a role whose structured-output needs the driver does not support. |
| [infrastructure/llm/transport.py](../infrastructure/llm/transport.py) | `make_transport` | Stdlib HTTPS transport to a fixed OpenAI or Anthropic endpoint: key from the env mapping, no redirects, answer bounded to 1 MiB, connection failures reduced to a bare `OSError`. |
| [infrastructure/llm/api_reviewer.py](../infrastructure/llm/api_reviewer.py) | `ApiReviewerAgent` | `AgentPort` for the Reviewer's review stage over an `LLMAdapter`, using the shared role preparation, the two read tools and the bounded operation runner; logs `api_done` or `api_failed`. |
| [infrastructure/llm/errors.py](../infrastructure/llm/errors.py) | `classify`, `failure` | Sorts a client failure into an `ErrorCategory` by HTTP status, never by text. Messages hold closed facts only. |
| [infrastructure/llm/claude.py](../infrastructure/llm/claude.py) | `ClaudeAgent`, `mcp_config`, `parse_reply`, `parse_usage` | Claude CLI commands, launch permissions, MCP configuration, role execution, response decoding and token usage extraction. |
| [infrastructure/llm/codex.py](../infrastructure/llm/codex.py) | `CodexAgent`, `parse_reply` | Runs Codex CLI 0.175.0 under the accepted closed-tools profile with the shared `box` MCP server and a pinned model catalog; decodes the completed-turn JSONL. Real self-test and evals (admission) remain pending UT-13. |
| [infrastructure/llm/context.py](../infrastructure/llm/context.py) | `build_context`, `load_context`, `diff_block` | Ordered prompt assembly from factory rules, project rules, role prompts and stage inputs. |
| [infrastructure/llm/adapter.py](../infrastructure/llm/adapter.py) | `LLMAdapter`, `LLMResponse`, `ToolCall` | Stdlib-only contract between the factory and a model driver: a normalized response with a completion kind (`final`, `tool_calls`, `refusal`, `incomplete`). |
| [infrastructure/llm/review_reply.py](../infrastructure/llm/review_reply.py) | `parse_review_reply`, `ReviewReply`, `ReviewReplyError`, `REVIEW_REPLY_SCHEMA` | Strict parser and JSON Schema for the Reviewer's reply. |
| [infrastructure/llm/review_tools.py](../infrastructure/llm/review_tools.py) | `dispatch`, `REGISTRY` | Reviewer's two read-only tools, `list_project_files` and `read_project_file`: argument validation, allowlist, symlink-safe opens, bounded pagination and a 16 KiB result cap. |
| [infrastructure/llm/role_tools.py](../infrastructure/llm/role_tools.py) | `ToolContext`, `toolset`, `dispatch` | Shared role tools (UT-6, UT-7): per role and stage list/read/search rules over `review_tools` guards, secrets closed for all roles, QA never reads production source, dependency and cache folders skipped; atomic write/edit with stale-version `conflict` and `deprecate_project_file` (manual-delete list, no deletion); QA writes only under top-level `tests/`/`test/` (plus acceptance `tasks/*.md`), Reviewer never writes; not wired into agent launches yet. |
| [infrastructure/llm/role_tools_mcp.py](../infrastructure/llm/role_tools_mcp.py) | `RoleToolsServer`, `Journal`, `DeprecationStore` | Thin stdio JSON-RPC MCP transport for the shared role tools (UT-9): publishes `toolset()` of one role/stage, calls only `dispatch`, writes the write-ahead tool journal `.runs/<run id>/tool-journal.jsonl` and the deprecation list `deprecations.jsonl`. |
| [infrastructure/qa_sources.py](../infrastructure/qa_sources.py) | `production_sources` | Reads the project's production `.py` files for the QA interface summary: skips tests, test config, secrets, environment folders, `.git` and symlinks; 1 MB per file, 2000 files. |
| [infrastructure/__init__.py](../infrastructure/__init__.py) | Package marker | Defines the infrastructure layer. |
| [infrastructure/paths.py](../infrastructure/paths.py) | `REPO_ROOT` | The one definition of the repository root. |
| [infrastructure/process.py](../infrastructure/process.py) | `run` | Logged subprocess execution shared by LLM and host adapters. Checks every command with `check_command` first. |
| [infrastructure/workspace.py](../infrastructure/workspace.py) | `copy_out`, `copy_back`, `files` | Test-free copies, file digests and guarded copy-back. Re-exports context helpers for existing callers. |
| [infrastructure/container.py](../infrastructure/container.py) | `run_container`, `docker_ready`, `image_ready`, `build`, `build_plan`, `read_junit`, `Result`, `ReportError` | The only `docker` caller: runs the no-network test container and reads its bounded reports; checks and builds the image. |
| [infrastructure/hooks.py](../infrastructure/hooks.py) | `declared_command`, `split_paths`, `take_back` | Project formatter declaration and which of its changes the host takes back. Runs nothing. |
| [domain/__init__.py](../domain/__init__.py) | Package marker | Defines the domain layer, standard library only. |
| [domain/guards.py](../domain/guards.py) | `check_command`, `check_ref`, `git_argv`, `NO_HOOKS`, `GuardError` | Guardrails: `git_argv` disables git hooks; allowlisted `git` and `gh` subcommands, forbidden program-running or file-writing options, plain branch and feature names. Standard library only. |
| [domain/path_rules.py](../domain/path_rules.py) | `is_test_path`, `is_protected`, `stage_allows` | Test and protected path rules, and which paths a stage may write. |
| [domain/qa_inputs.py](../domain/qa_inputs.py) | `interface_summary`, `mutant_fragments` | QA inputs without production bodies (UT-6b): signatures of public and dunder names with the first docstring line, literals shown as `...`, unparsable files skipped, 20,000-character cap; surviving mutant fragments `{name, path, line, fragment}` with up to 3 context lines and 2000 characters. Standard library only. |
| [domain/replies.py](../domain/replies.py) | `formats`, `instructions`, `check`, `ReplyError` | Exact role/stage reply schemas and referenced task-file validation. |
| [domain/retrieval.py](../domain/retrieval.py) | `SourceFile`, `Chunk`, `SearchQuery`, `RetrievedChunk`, `EmbeddingProfile`, `RetrieverPort`, `EmbeddingPort`, `RetrievalError` | Pure retrieval contracts, UTF-8 query limits, deterministic chunk identities and stable error codes. Standard library only. |
| [infrastructure/retrieval/ollama.py](../infrastructure/retrieval/ollama.py) | `OllamaEmbedder`, `http_transport` | Local Ollama embeddings with fixed endpoint/model, lazy digest caching, prefixed batches, bounded HTTP responses, vector validation and per-request transient retries. Injectable transport supports offline tests. |
| [infrastructure/retrieval/commands.py](../infrastructure/retrieval/commands.py) | `main`, `USAGE` | Retrieval CLI dispatcher for `index` and `search`, validating command shape, project directory and bounded UTF-8 diff/error input files, loading project policy for indexing and producing safe errors or JSON counts and chunk hits. |
| [application/retrieval.py](../application/retrieval.py) | `IndexReport`, `index_project`, `build_query` | Prepares all source chunks, reuses matching-profile vectors by content hash and validates newly embedded unique texts before one snapshot replacement. Reports file, chunk and embedded text counts with the snapshot identity. `build_query` turns a diff or error text into a bounded search query without splitting characters. |
| [infrastructure/retrieval/project.py](../infrastructure/retrieval/project.py) | `index_path`, `chunk_file`, `open_index`, `reindex` | Combines permitted project files, Python, Kotlin and Markdown chunking and SQLite snapshot replacement, forwarding an optional embedder. Stores each index under a resolved-project-path hash in the factory runs directory. |
| [infrastructure/retrieval/sqlite_index.py](../infrastructure/retrieval/sqlite_index.py) | `SqliteIndex`, `RRF_K`, `BRANCH_LIMIT` | Persistent SQLite chunks, FTS5 BM25 search and optional Float32 vectors. Atomically replaces snapshots and embedding profiles and reuses vectors by content hash. Fuses up to 50 filtered candidates per BM25/cosine branch with RRF k=60, resolves ties by chunk identity and applies `top_k` after deduplication. Uses BM25 alone without an embedder or stored profile and propagates profile mismatches. |
| [infrastructure/retrieval/split.py](../infrastructure/retrieval/split.py) | `make_chunks` | Normalizes line endings and splits source ranges into chunks of at most 3000 UTF-8 bytes, preserving whole lines when possible and splitting oversized lines at character boundaries. |
| [infrastructure/retrieval/chunks_python.py](../infrastructure/retrieval/chunks_python.py) | `python_chunks` | Uses `ast.parse` to separate Python functions, classes and remaining module/class ranges, with decorators, qualified symbols and a whole-file module fallback for parse errors. |
| [infrastructure/retrieval/chunks_kotlin.py](../infrastructure/retrieval/chunks_kotlin.py) | `kotlin_chunks` | Uses tree-sitter to separate Kotlin declarations and module/class gaps, preserving qualified symbols, annotations and unique part numbers for declarations sharing a starting line. Parser errors use whole-file module splitting. |
| [infrastructure/retrieval/chunks_markdown.py](../infrastructure/retrieval/chunks_markdown.py) | `markdown_chunks` | Splits Markdown at headings outside fenced blocks, builds heading ancestry symbols and delegates section ranges to `make_chunks`. |
| [infrastructure/retrieval/files.py](../infrastructure/retrieval/files.py) | `project_files`, `SUFFIXES`, `MAX_FILE_BYTES` | The only way into the retrieval index: the project's `.py`, `.kt`, `.kts` and `.md` files without tests, secrets, links, factory folders, binary or oversized files. Calls no git; `.gitignore` is not read. |
| [orchestrator/make_tests_server.py](../orchestrator/make_tests_server.py) | `make_tests`, `run_tests`, `runs_left`, `main` | Developer MCP tool, hidden-test assembly and run budget. |
| [orchestrator/role_tools_server.py](../orchestrator/role_tools_server.py) | `main` | Entry point of the shared role tools MCP server; launch with `python -P -m orchestrator.role_tools_server` and the `FACTORY_TOOLS_*` environment. |
| [infrastructure/pr_verdict.py](../infrastructure/pr_verdict.py) | `VerdictPorts`, `render`, `redact`, `clean`, `test_material`, `already_posted` | Posts the Reviewer verdicts of a task as a PR comment through a wrapper around `Ports.open_pr`. The reviewer text is untrusted: it is redacted of the project's test material, shown only inside code spans, one line each, cleaned and cut; the text is never logged. |
| [infrastructure/run_dirs.py](../infrastructure/run_dirs.py) | `RUN_ID`, `runs_dir` | The one definition of the run id pattern and of the absolute runs folder (`FACTORY_RUNS_DIR`, else `.runs`), shared by `infrastructure/llm/claude.py`, `infrastructure/llm/role_tools_mcp.py` and `infrastructure/local_ports.py`. |
| [infrastructure/logs.py](../infrastructure/logs.py) | `event`, `SafeFormatter`, `to_files`, `folder`, `LogFile` | Closed technical log metadata (allowed event and exception names, source files), structural exception diagnostics, owner-only log files that reject symlinks, and resilient file handlers. |

`infrastructure/local_ports.py`, `infrastructure/workspace.py`, `domain/replies.py`, `domain/guards.py` and `application/graph.py` form the main production hubs. Source imports establish their relationships. Generated dependency and call graphs use heuristic matching, as detailed in [dependencies](dependencies.md).

## Executable helpers

| File | Key interfaces | Responsibility |
| --- | --- | --- |
| [scripts/import_contracts.py](../scripts/import_contracts.py) | `StdlibOnlyContract`, `ClosedPackagesContract` | Own import-linter contracts: `domain` imports only the standard library and itself; the repository holds no top-level package or Python folder besides the layers and entry points. |
| [scripts/context.py](../scripts/context.py) | `main` | Refreshes production context and verifies current source signatures and context structure/links using the installed skill. |
| [scripts/make_tests.py](../scripts/make_tests.py) | `developer_run`, `run_in_container`, `run_mutation_in_container`, `summarize`, `main` | Test runner that runs pytest and mutmut only in the test container, temporary copies, concise JUnit reports parsed through `defusedxml`, and budget files. |
| [scripts/build_image.py](../scripts/build_image.py) | `main` | Shows the image plan and builds the test image only after a typed `yes`. |
| [scripts/hooks_in_container.py](../scripts/hooks_in_container.py) | `main` | Entrypoint inside the test image: runs the declared formatter on a copy in `/work` and writes `/out/hooks.json`. |
| [scripts/container_probe.py](../scripts/container_probe.py) | `main` | Probes the container from inside (network, host variables, read-only sources) for the self-test. |
| [scripts/claude_tools_probe.py](../scripts/claude_tools_probe.py) | `run_probe`, `verdict`, `main` | Local synthetic Anthropic endpoint and MCP experiment for Claude tool isolation, with fixture effects and closed reports. |
| [scripts/codex_tools_probe.py](../scripts/codex_tools_probe.py) | `run_case`, `classify`, `approval_verdict`, `resources_verdict`, `allowlist_verdict`, `real_model_catalog`, `real_model_verdict`, `main` | Local Responses stub and MCP experiment for Codex tool isolation, synthetic or pinned public model metadata, per-tool approval and fixed-server empty-resource allowlist controls. |
| [scripts/mutation_in_container.py](../scripts/mutation_in_container.py) | `main` | Entrypoint inside the test image: copies code and tests to the `/work` tmpfs, runs mutmut and writes `/out/mutation.json`. |
| [scripts/factory_mutation.py](../scripts/factory_mutation.py) | `FactoryMutation` | Ports of the factory's own mutation gates: the same script on a temporary copy of the factory, without a container. |
| [scripts/graph_mutation.py](../scripts/graph_mutation.py) | `main` | Runs the factory mutation gate for `application/graph.py`. |
| [scripts/llm_mutation.py](../scripts/llm_mutation.py) | `main` | Runs the factory mutation gate for LLM and application modules and the shared process runner. |
| [scripts/step0_selftest.py](../scripts/step0_selftest.py) | `build_sandbox`, `check_tools`, `check_tests_hidden`, `main` | Real-agent security checks for permissions, hidden tests, tool limits and context. |
| [scripts/role_evals.py](../scripts/role_evals.py) | `Case`, `run_case`, `context_for`, `main` | Real-agent behavioral evaluations against controlled fixture projects. |
| [scripts/eval_fixture.py](../scripts/eval_fixture.py) | `diff`, `branch_diff` | Reference fixture and planted bug variants used by role evaluations. |

Self-tests and role evaluations make real `claude -p` calls. Their offline test modules exercise helpers and harness entrypoints with controlled agent responses.

## Security and prompt configuration

The [Developer guard](../.claude/hooks/developer_guard.py), included in the production signature index, supplies `check_path` and `check_search`. It handles protected paths, case folding, symlinks and bounded search scopes. It loads [path_rules.py](../domain/path_rules.py) by file path and refuses every call (exit 2) if that fails, as it does when checking a call raises; the rules file and what would shadow it on import are protected; `infrastructure/workspace.py` imports the same module, so there is one definition of the rules.

[Global rules](../agents/global.md), [PO](../agents/po.md), [QA](../agents/qa.md), [Developer](../agents/developer.md) and [Reviewer](../agents/reviewer.md) prompts define role behavior. The shared [role tools](../infrastructure/llm/role_tools.py) restrict each role and stage; [role settings](../config/role-settings.json) deny the native tools. The [prototype factory skill](../.claude/skills/factory/SKILL.md) coordinates Claude Code subagents. [Task template](../tasks/template.md) is supplied to task-writing stages.

## Test modules

| File | Coverage focus |
| --- | --- |
| [tests/conftest.py](../tests/conftest.py) | Isolated log directories, the container fake and the autouse offline guard. |
| [tests/fake_agent.py](../tests/fake_agent.py) | `FakeAgent`, an `AgentPort` without `claude` calls. |
| [tests/fake_embedding.py](../tests/fake_embedding.py) | Deterministic embedding table, profile changes and document-call recording for offline retrieval tests. |
| [tests/test_retrieval_vectors.py](../tests/test_retrieval_vectors.py) | Vector indexing, content reuse, profile changes, failed updates and project entry points. |
| [tests/test_retrieval_vectors_index.py](../tests/test_retrieval_vectors_index.py) | Vector persistence, filtered cosine ordering, candidate limits and invalid vector rejection. |
| [tests/test_retrieval_hybrid.py](../tests/test_retrieval_hybrid.py) | Hybrid reciprocal-rank scores, deterministic ties, filtered candidates, final result limits and lexical fallback. |
| [tests/test_retrieval_ollama.py](../tests/test_retrieval_ollama.py) | Offline Ollama batching, prefixes, digest caching, retries, invalid responses, bounded HTTP reads and safe errors. |
| [tests/test_retrieval_cli.py](../tests/test_retrieval_cli.py) | Index command JSON output, argument and directory validation, project policy, embedding errors and CLI routing. |
| [tests/test_retrieval_search_cli.py](../tests/test_retrieval_search_cli.py) | Search command query building, diff line filtering, byte truncation, input file validation, index-missing ordering, reindex freshness and chunk JSON output. |
| [tests/test_agent_port.py](../tests/test_agent_port.py) | Agent injection into `LocalPorts`, re-exports and the default agent. |
| [tests/test_architecture.py](../tests/test_architecture.py) | Import contracts and the `importlib` ban, including deliberate violations. |
| [tests/test_context.py](../tests/test_context.py) | Portable skill lookup, production scan scope, signature freshness and context verification. |
| [tests/test_developer_guard.py](../tests/test_developer_guard.py) | Tool restrictions, protected paths, aliases, symlinks and search traversal. |
| [tests/test_graph_mutation.py](../tests/test_graph_mutation.py) | Mutation gate scope and threshold behavior. |
| [tests/test_guardrails.py](../tests/test_guardrails.py) | Command allowlist, forbidden options and hostile branch or feature names refused before any process starts. |
| [tests/test_hypothesis_settings.py](../tests/test_hypothesis_settings.py) | Shared Hypothesis defaults and inheritance for local overrides. |
| [tests/test_project_setup.py](../tests/test_project_setup.py) | Install command order, pip upgrade and project/dev-group installation. |
| [tests/test_retrieval_files.py](../tests/test_retrieval_files.py) | Which project files the retrieval index may see: excluded paths, links, size and text checks. |
| [tests/test_llm.py](../tests/test_llm.py) | Standalone LLM execution and compatibility of result types and context helpers. |
| [tests/test_llm_properties.py](../tests/test_llm_properties.py) | Hypothesis properties for JSON responses, prompt assembly, diff fences and launch arguments. |
| [tests/test_llm_mutation.py](../tests/test_llm_mutation.py) | LLM mutation gate scope, threshold and survivor reporting. |
| [tests/test_log_security.py](../tests/test_log_security.py) | Confidential payload exclusion across CLI, agents, subprocesses, MCP and exception paths, plus protected log destinations. |
| [tests/test_make_tests.py](../tests/test_make_tests.py) | Runner budgets, reports, timeouts and original-project preservation. |
| [tests/test_make_tests_server.py](../tests/test_make_tests_server.py) | MCP protocol, hidden tests, Developer edits and run limits. |
| [tests/test_role_tools_mcp.py](../tests/test_role_tools_mcp.py), [tests/test_role_tools_mcp_hardening.py](../tests/test_role_tools_mcp_hardening.py) | Protocol, parity with direct dispatch, journal, confidentiality, launch and failure hardening of the role tools server. |
| [tests/test_equivalent_mutants.py](../tests/test_equivalent_mutants.py), [tests/test_equivalent_cli.py](../tests/test_equivalent_cli.py) | Equivalent-mutant claims: reply validation, `equivalent` gate, 30% rule, CLI forms (UT-6c). |
| [tests/test_orchestrator_cli.py](../tests/test_orchestrator_cli.py) | Start/resume/status command shapes, gate refusal behavior and SQLite connection cleanup. |
| [tests/test_orchestrator_cli_properties.py](../tests/test_orchestrator_cli_properties.py) | Hypothesis properties: malformed command lines print usage with no side effects. |
| [tests/test_orchestrator_cli_state_properties.py](../tests/test_orchestrator_cli_state_properties.py) | Hypothesis state machine: each thread takes only the actions its state allows; refusals call no ports and change no saved state. |
| [tests/test_orchestrator_graph.py](../tests/test_orchestrator_graph.py) | Fake-port workflow, task ordering, approval gates, retries, file checks and review inputs. |
| [tests/test_orchestrator_launch.py](../tests/test_orchestrator_launch.py) | Agent flags, settings, MCP wiring and result parsing. |
| [tests/test_orchestrator_logs.py](../tests/test_orchestrator_logs.py) | Correlated records, mutation cache reuse, redaction and observable logging cleanup after success or failure. |
| [tests/test_orchestrator_mutation.py](../tests/test_orchestrator_mutation.py) | Scoped mutation execution, statistics and survivor handling. |
| [tests/test_orchestrator_replies.py](../tests/test_orchestrator_replies.py) | JSON reply schemas and malformed reply recovery. |
| [tests/test_orchestrator_stages.py](../tests/test_orchestrator_stages.py) | Compiled-graph stage execution, required-state validation and minimum-state contracts. |
| [tests/test_orchestrator_workspace.py](../tests/test_orchestrator_workspace.py) | Context assembly, copy-back boundaries, Git diffs and snapshots. |
| [tests/test_role_evals.py](../tests/test_role_evals.py) | Fixture validity, case judgments and offline evaluation harness behavior. |
| [tests/test_security_hook.py](../tests/test_security_hook.py) | Bandit pre-commit rejection through its normal entry point. |
| [tests/test_xml_security.py](../tests/test_xml_security.py) | Entity expansion in untrusted JUnit reports rejected by the MCP test tool. |
| [tests/test_step0_selftest.py](../tests/test_step0_selftest.py) | Offline security-check parsing, sandbox fixtures and harness verdict/exit-status aggregation. |
| [tests/test_claude_tools_probe.py](../tests/test_claude_tools_probe.py), [tests/test_codex_tools_probe.py](../tests/test_codex_tools_probe.py) | Local probe verdicts distinguish tool refusal, missing evidence, process failure and observed unsafe effects. |

## Signature navigation

[signatures.md](signatures.md) records extracted names, arguments, return annotations and source lines. It omits default values, keyword-only arguments and nested workflow stages. Caller counts are heuristic. Open the linked source before using an interface whose exact calling convention matters.
