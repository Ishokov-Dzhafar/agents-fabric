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
    Ports --> Runner[scripts/make_tests.py]
    Workspace --> Guard[.claude/hooks/developer_guard.py]
    Server[make_tests_server.py] --> Ports
    Server --> Workspace
```

`Ports` is the graph's side-effect interface. `LocalPorts` implements real host operations. Tests inject fake ports and controlled subprocesses. Dynamic loading connects `ports.py` to `scripts/make_tests.py` and `workspace.py` to the Developer guard.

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

The development environment inspected during generation uses Python 3.15.2. Installed versions are langgraph 1.2.24, checkpoint-sqlite 3.1.3, mcp 2.3.0, pytest 9.2.0, ruff 0.17.6, pytest-cov 7.1.0 and mutmut 3.9.0. These observations do not pin future installations.

## Tools and integrations

- `claude -p` launches fresh role processes using repository prompts and permission settings. `FACTORY_MODEL` can select a model.
- `git` manages target-project branches, diffs and commits. `origin/HEAD` must identify the default branch for branch operations.
- `gh` creates and inspects pull requests and CI status. Pushes and PR creation occur after the workflow push gate.
- SQLite stores workflow checkpoints locally. `FACTORY_RUNS_DIR` selects the run directory.
- Host pytest and mutmut operate on temporary project copies and use the target project's Python environment when available. Mutation scope matches complete paths under configured `source_paths`, including an exact source file.
- Docker execution and Telegram integration are design targets. The implemented test execution currently runs on the host.

## Extraction artifacts and limitations

The skill generates `.context_cache/ast_manifest.json`, `.context_cache/dependency_graph.json` and `.context_cache/symbol_graph.json`. The initial dependency graph reports 49 internal edges, 12 potential entrypoints and seven hubs. Its external dependency list includes standard-library modules and therefore cannot serve as a package inventory.

Import matching is heuristic and can confuse module names with substrings in test filenames. In particular, reported production imports of `tests/test_orchestrator_launch.py` are false edges. Tests can be labeled potential entrypoints by graph degree. Dynamic and function-local imports can be omitted. Hidden directories, including `.claude/`, are outside this scan.

The source-verified relationships above take precedence when interpreting these artifacts. The signature index similarly requires source confirmation for defaults, keyword-only arguments, nested functions and exact caller relationships.
