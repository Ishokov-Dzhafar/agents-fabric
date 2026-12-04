# Module Catalog

## Runtime modules

| File | Key interfaces | Responsibility |
| --- | --- | --- |
| [orchestrator/__init__.py](../orchestrator/__init__.py) | Package marker | Defines the orchestrator package. |
| [orchestrator/__main__.py](../orchestrator/__main__.py) | `main`, `execute`, `open_graph`, `refusal` | CLI validation, gate replies and status output. `open_graph` manages the SQLite checkpoint connection for the full command and closes it on return or error. |
| [orchestrator/graph.py](../orchestrator/graph.py) | `build_graph`, `declare`, `attempt`, `StateError` | Fixed workflow, state contracts, gates, retry budgets and escalation. Nested stage functions live inside `build_graph`. |
| [orchestrator/state.py](../orchestrator/state.py) | `State` | Optional-key `TypedDict` for persisted workflow state. |
| [orchestrator/ports.py](../orchestrator/ports.py) | `Ports`, `LocalPorts`, `AgentResult`, `AgentError`, `parse_reply` | External operations, role launches, snapshots, test and mutation adapters, Git and PR operations. |
| [orchestrator/workspace.py](../orchestrator/workspace.py) | `build_context`, `load_context`, `copy_out`, `copy_back`, `files`, `diff_block` | Context ordering, test-free copies, file digests and guarded copy-back. |
| [orchestrator/replies.py](../orchestrator/replies.py) | `formats`, `instructions`, `check`, `ReplyError` | Exact role/stage reply schemas and referenced task-file validation. |
| [orchestrator/make_tests_server.py](../orchestrator/make_tests_server.py) | `make_tests`, `run_tests`, `runs_left`, `main` | Developer MCP tool, hidden-test assembly and run budget. |
| [orchestrator/logs.py](../orchestrator/logs.py) | `to_files`, `folder`, `one_line`, `LogFile` | Per-thread logging and resilient file handlers. |

`ports.py`, `workspace.py`, `replies.py` and `graph.py` form the main production hubs. Source imports establish their relationships. Generated dependency and call graphs use heuristic matching, as detailed in [dependencies](dependencies.md).

## Executable helpers

| File | Key interfaces | Responsibility |
| --- | --- | --- |
| [scripts/context.py](../scripts/context.py) | `main` | Refreshes production context and verifies current source signatures and context structure/links using the installed skill. |
| [scripts/make_tests.py](../scripts/make_tests.py) | `developer_run`, `run_pytest`, `summarize`, `python_for`, `main` | Prototype test runner, project interpreter selection, temporary copies, concise JUnit reports and budget files. |
| [scripts/graph_mutation.py](../scripts/graph_mutation.py) | `main` | Runs the factory mutation gate for `orchestrator/graph.py`. |
| [scripts/step0_selftest.py](../scripts/step0_selftest.py) | `build_sandbox`, `check_tools`, `check_tests_hidden`, `main` | Real-agent security checks for permissions, hidden tests, tool limits and context. |
| [scripts/role_evals.py](../scripts/role_evals.py) | `Case`, `run_case`, `context_for`, `main` | Real-agent behavioral evaluations against controlled fixture projects. |
| [scripts/eval_fixture.py](../scripts/eval_fixture.py) | `diff`, `branch_diff` | Reference fixture and planted bug variants used by role evaluations. |

Self-tests and role evaluations make real `claude -p` calls. Their offline test modules exercise helpers and harness entrypoints with controlled agent responses.

## Security and prompt configuration

The [Developer guard](../.claude/hooks/developer_guard.py), included in the production signature index, supplies `is_test_path`, `is_protected`, `check_path` and `check_search`. It handles protected paths, case folding, symlinks and bounded search scopes. `workspace.py` imports its path predicates dynamically so the graph and workspace share those rules.

[Global rules](../agents/global.md), [PO](../agents/po.md), [QA](../agents/qa.md), [Developer](../agents/developer.md) and [Reviewer](../agents/reviewer.md) prompts define role behavior. [General](../config/settings.json), [Developer](../config/developer-settings.json) and [Reviewer](../config/reviewer-settings.json) settings restrict tools. The [prototype factory skill](../.claude/skills/factory/SKILL.md) coordinates Claude Code subagents. [Task template](../tasks/template.md) is supplied to task-writing stages.

## Test modules

| File | Coverage focus |
| --- | --- |
| [tests/conftest.py](../tests/conftest.py) | Isolated log directories. |
| [tests/test_context.py](../tests/test_context.py) | Portable skill lookup, production scan scope, signature freshness and context verification. |
| [tests/test_developer_guard.py](../tests/test_developer_guard.py) | Tool restrictions, protected paths, aliases, symlinks and search traversal. |
| [tests/test_graph_mutation.py](../tests/test_graph_mutation.py) | Mutation gate scope and threshold behavior. |
| [tests/test_project_setup.py](../tests/test_project_setup.py) | Install command order, pip upgrade and project/dev-group installation. |
| [tests/test_make_tests.py](../tests/test_make_tests.py) | Runner budgets, reports, interpreter selection, timeouts and original-project preservation. |
| [tests/test_make_tests_server.py](../tests/test_make_tests_server.py) | MCP protocol, hidden tests, Developer edits and run limits. |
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
| [tests/test_step0_selftest.py](../tests/test_step0_selftest.py) | Offline security-check parsing, sandbox fixtures and harness verdict/exit-status aggregation. |

## Signature navigation

[signatures.md](signatures.md) records extracted names, arguments, return annotations and source lines. It omits default values, keyword-only arguments and nested workflow stages. Caller counts are heuristic. Open the linked source before using an interface whose exact calling convention matters.
