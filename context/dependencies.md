# Dependencies & Ecosystem

## Source-verified internal boundaries

```mermaid
graph TD
    CLI[__main__.py] --> Graph[graph.py]
    CLI --> Ports[ports.py]
    CLI --> Logs[logs.py]
    Graph --> State[state.py]
    Graph --> Replies[replies.py]
    Graph --> Workspace[workspace.py]
    Ports --> Workspace
    Ports --> Logs
    Ports --> Application[application/agent.py]
    Ports --> LLM[llm/claude.py]
    LLM --> Application
    Ports --> Process[process.py]
    LLM --> Process
    LLM --> Context[llm/context.py]
    LLM --> Workspace
    LLM --> Logs
    Workspace --> Context
    Ports --> Runner[scripts/make_tests.py]
    Workspace --> Guard[.claude/hooks/developer_guard.py]
    Server[make_tests_server.py] --> Ports
    Server --> Workspace
```

`Ports` is the graph's side-effect interface. `LocalPorts` implements real host operations and delegates role runs to an `AgentPort`. Tests inject fake ports and controlled subprocesses. Dynamic loading connects `ports.py` to `scripts/make_tests.py` and `workspace.py` to the Developer guard.

## Declared packages

The project requires Python 3.12 or newer. Dependencies use lower bounds and have no lockfile in the repository.

| Package | Declared requirement | Role |
| --- | --- | --- |
| `langgraph` | `>=1.2` | State graph, commands and interrupts. |
| `langgraph-checkpoint-sqlite` | `>=3.1` | SQLite checkpoint persistence. |
| `mcp` | `>=2` | Parameterless Developer test tool over stdio. |
| `pytest` | `>=9` | Development test suite and target-project verification. |
| `ruff` | `>=0.15` | Lint and import checks. |
| `pytest-cov` | `>=7` | Graph line and branch coverage gate. |
| `mutmut` | `>=3.9` | Scoped mutation testing. |
| `hypothesis` | `>=6` | Property-based tests of CLI input. |

## Tools and integrations

- `claude -p` launches fresh role processes using repository prompts and permission settings. `FACTORY_MODEL` can select a model.
- `git` manages target-project branches, diffs and commits. `origin/HEAD` must identify the default branch for branch operations.
- `gh` creates and inspects pull requests and CI status. Pushes and PR creation occur after the workflow push gate.
- SQLite stores workflow checkpoints locally. `FACTORY_RUNS_DIR` selects the run directory.
- Host pytest and mutmut operate on temporary project copies and use the target project's Python environment when available. Mutation scope matches complete paths under configured `source_paths`, including an exact source file.
- Docker execution and Telegram integration are design targets. The implemented test execution currently runs on the host.

## Extraction artifacts and limitations

`make context-refresh` generates local `.context_cache/ast_manifest.json`, `.context_cache/dependency_graph.json` and `.context_cache/symbol_graph.json`. These artifacts are ignored by Git. The tracked `context/signatures.md` covers production modules under `orchestrator/` and `scripts/`, plus `.claude/hooks/developer_guard.py`.

Import matching and caller counts are heuristic. Module-name substrings can create false edges, graph degree can label entrypoints incorrectly, and dynamic or function-local imports can be omitted. Review generated relationships against source. The source-verified boundaries above guide interpretation.

`make context-verify` compares the signature index with current sources and checks context links through the external skill verifier. Prose freshness and exact runtime call relationships require manual review.
