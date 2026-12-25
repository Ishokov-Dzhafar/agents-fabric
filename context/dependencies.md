# Dependencies & Ecosystem

## Source-verified internal boundaries

```mermaid
graph TD
    CLI[__main__.py] --> Graph[application/graph.py]
    CLI --> Bootstrap[infrastructure/bootstrap.py]
    Bootstrap --> Ports[infrastructure/local_ports.py]
    Bootstrap --> Graph
    CLI --> Logs[infrastructure/logs.py]
    Graph --> State[application/state.py]
    Graph --> Replies[domain/replies.py]
    Graph --> Rules[domain/path_rules.py]
    Ports --> Workspace[infrastructure/workspace.py]
    Ports --> Workspace
    Ports --> Logs
    Ports --> Guards[domain/guards.py]
    Process --> Guards
    CLI --> Guards
    Ports --> Application[application/agent.py]
    Ports --> LLM[infrastructure/llm/claude.py]
    LLM --> Application
    LLM --> Config[infrastructure/llm/config.py]
    LLM --> Errors[infrastructure/llm/errors.py]
    CLI --> Config
    CLI --> Errors
    Ports --> Process[infrastructure/process.py]
    LLM --> Process
    LLM --> Context[infrastructure/llm/context.py]
    LLM --> Workspace
    LLM --> Logs
    Workspace --> Context
    Ports --> Runner[scripts/make_tests.py]
    Workspace --> Rules[domain/path_rules.py]
    Guard[.claude/hooks/developer_guard.py] --> Rules
    Server[make_tests_server.py] --> Ports
    Server --> Workspace
    CLI --> Runner_[application/agent_runner.py]
    Runner_ --> Agent_[domain/agent.py]
    CLI --> Step[infrastructure/agent]
    CLI --> Mcp[infrastructure/mcp]
    CLI --> Server
    Step --> Agent_
    Mcp --> Agent_
```

`Ports` is the graph's side-effect interface. `LocalPorts` implements real operations (agents, Git and GitHub on the host; tests, mutmut and the formatter in the container through `infrastructure/container.py`) and delegates role runs to an `AgentPort`. Tests inject fake ports and controlled subprocesses. Dynamic loading connects `infrastructure/local_ports.py` to `scripts/make_tests.py`, `scripts/mutation_in_container.py` and `scripts/hooks_in_container.py` and the Developer guard to `domain/path_rules.py`.

## Declared packages

The project requires Python 3.12 or newer. Most dependencies use lower bounds. The Kotlin parser libraries, Bandit and pre-commit are pinned, and the repository has no lockfile.

| Package | Declared requirement | Role |
| --- | --- | --- |
| `langgraph` | `>=1.2` | State graph, commands and interrupts. |
| `langgraph-checkpoint-sqlite` | `>=3.1` | SQLite checkpoint persistence. |
| `mcp` | `>=2` | Developer test tool and role tools servers; the E12 workflow server and client over stdio. |
| `defusedxml` | `>=0.7.1` | Untrusted JUnit parsing with XML entity-expansion protection. |
| `tree-sitter-kotlin` | `==1.1.0` | Kotlin grammar qualified with the multiline RR-05g fixture. |
| `tree-sitter` | `==0.27.0` | Parser runtime qualified with the pinned Kotlin grammar. |
| `pytest` | `>=9` | Development test suite; target-project tests run in the container. |
| `ruff` | `>=0.15` | Lint and the `importlib` ban in the inner layers. |
| `pytest-cov` | `>=7` | Graph line and branch coverage gate. |
| `mutmut` | `>=3.9` | Scoped mutation testing (target projects in the container; the factory's own gates on the host). |
| `hypothesis` | `>=6` | Property-based tests of CLI input. |
| `import-linter` | `>=2` | Package-layer dependency contracts (`lint-imports`). |
| `bandit` | `==1.9.4` | Production Python security scanning (SAST). |
| `pre-commit` | `==4.7.0` | Security hooks shared by local commits and CI. |

## Tools and integrations

- `claude -p` launches fresh role processes using repository prompts and permission settings. `FACTORY_MODEL` can select a model. The project's `[tool.factory.llm]` policy in its `pyproject.toml` lists the allowed providers and endpoints; endpoint-override variables (such as `ANTHROPIC_BASE_URL`) are checked against it.
- `git` manages target-project branches, diffs and commits. `origin/HEAD` must identify the default branch for branch operations.
- `gh` creates and inspects pull requests and CI status. Pushes and PR creation occur after the workflow push gate.
- SQLite stores workflow checkpoints locally. `FACTORY_RUNS_DIR` selects the run directory.
- Docker is a runtime requirement for target-project tests, mutation and the formatter: pytest and mutmut run in a no-network container from the image built by `scripts/build_image.py` (`docker/test.Dockerfile`: the project's `requirements.txt`, pytest and mutmut, no project code). The factory's own graph and LLM mutation gates run on the host through `scripts/factory_mutation.py`. Mutation scope matches complete paths under configured `source_paths`, including an exact source file.
- Telegram integration is a design target and is not implemented.

## Extraction artifacts and limitations

`make context-refresh` generates local `.context_cache/ast_manifest.json`, `.context_cache/dependency_graph.json` and `.context_cache/symbol_graph.json`. These artifacts are ignored by Git. The tracked `context/signatures.md` covers production modules under `domain/`, `application/`, `infrastructure/`, `orchestrator/` and `scripts/`, plus `.claude/hooks/developer_guard.py`.

Import matching and caller counts are heuristic. Module-name substrings can create false edges, graph degree can label entrypoints incorrectly, and dynamic or function-local imports can be omitted. Review generated relationships against source. The source-verified boundaries above guide interpretation.

`make context-verify` compares the signature index with current sources and checks context links through the external skill verifier. Prose freshness and exact runtime call relationships require manual review.
