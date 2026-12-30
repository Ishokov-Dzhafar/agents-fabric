# Engineering Conventions & Invariants

## Source authority

[AGENTS.md](../AGENTS.md) defines required development rules. The Russian [design specification](../docs/dark-factory-design.md) is the source of truth for intended behavior. Generated context describes the implementation and identifies pending design integrations.

## Style and change scope

Python modules and functions use snake_case. Types use PascalCase and constants use uppercase names. Ruff checks `E`, `F`, `W` and `I` with a 100-character line limit. Match the existing code style and make surgical changes.

Side effects belong behind `Ports`. The graph uses `Command` updates and routing. `State` is a partial `TypedDict`, with stage requirements checked by `declare`. Role replies are JSON objects with exact keys validated by `replies.check`.

## Error handling

`StateError` identifies missing or blank stage state. `ReplyError` records malformed role/stage replies. `AgentError` represents failed agent runs and unusable result payloads and carries an `ErrorCategory` (`limit`, `unavailable`, `auth`, `policy`, `format`, `payment_required`) derived from structured markers, never from client text; its message holds closed facts only. Only `limit` and `unavailable` pause the run as `waiting_provider` for a human provider choice. Failures remain checkpointed so the human can correct their cause and invoke `retry`.

The `diagnose` agent has its own errors: `AgentExecutionError` and `McpToolError` carry closed codes only, tool failures are `ToolResult` values, and nothing is checkpointed or retried after the run ends.

Budget exhaustion, forbidden changes, disputes and dependency requests can produce explicit escalation status. Unknown gate replies keep the gate waiting. Logging errors issue a warning while preserving the operation's behavior.

## Tests and verification

Write a failing test under `tests/` before production code. Graph tests use scripted fake ports. Adapter and CLI tests use temporary projects, monkeypatching and controlled subprocess responses. Tests override log destinations through a shared fixture.

```bash
make check-image
make check-container
```

`make check-image` builds the shared `agents-fabric-check:local` image from runtime and development dependencies in `pyproject.toml` and prepares the pre-commit environments. The build downloads dependencies and requires environment-change approval. Rebuild when the dependency manifests or image recipe change.

`make check-container` runs the existing `make check` in that image on a temporary source snapshot with no network access. A changed `pyproject.toml` or `.pre-commit-config.yaml` causes an outdated-image failure and requests a rebuild. CI builds the same image with a layer cache and runs the same command on every pull request and push to `main`. Inside the image, `make check` runs `make lint` (Ruff and the `lint-imports` layer contracts), `make cov` (the whole pytest suite, requiring 100% line and branch coverage for `application/graph.py`) and `make security` (Bandit and the log-confidentiality tests through pre-commit). Run `make mutation` after graph or graph-test changes. The graph mutation threshold is 80%.

`make mutation-llm` applies the same 80% threshold to LLM and application modules and the shared process runner. Hypothesis properties for LLM contracts are part of the ordinary pytest suite.

`make check-container CHECK_TARGET=security` runs the existing `make security` gate in the image. Its pre-commit hooks run Bandit over production Python code and the logging regression tests. Their managed Python environments use explicit dependencies from `.pre-commit-config.yaml` and are prepared during the image build. Hook installation changes the Git environment and requires the repository's environment-change approval. Hook regression tests use the image's `PRE_COMMIT_HOME` cache.

`tests/conftest.py` loads the shared Hypothesis `project` profile with `max_examples=200` and `derandomize=True`. A local `@settings(max_examples=...)` overrides the example limit and inherits the other profile settings. Generation is deterministic until the test, Python or Hypothesis changes, and `derandomize=True` disables the example database.

The Makefile declares no separate type-check target. `make install` creates the host CLI environment and installs dependencies, requiring the approval specified by repository rules. `make selftest` and `make evals` invoke real `claude -p` calls and spend subscription tokens. They are separate from `make check`.

## Critical invariants

- Keep stage order in orchestration code. Gate nodes must never launch agents because interrupt resumption reruns the node.
- Preserve human approval gates, including approval before push. Merge and deployment remain human actions.
- Keep Developer code and context isolated from hidden tests. Return bounded reports and keep surviving mutant details within QA context.
- Share test/protected path predicates through `domain/path_rules.py`. Respect symlink and case-folded path handling.
- Validate changed paths before approval. Commit exactly the approved paths. Track all committed source changes for scoped mutation analysis.
- Keep run profiles free of secrets, and provider failure messages free of client output. Provider choice is a human action through `--provider`; a project without a declared policy allows only Claude.
- Keep PO writes within specification/task files and Reviewer read-only behavior enforced through snapshots.
- Preserve three-attempt limits and five Developer test calls per run. Human rework, including on an open PR at the merge gate, does not consume a new attempt.
- Keep specification, factory rules, workflow, prompts and permission settings consistent whenever a behavior change touches them.
- Keep dependencies pointing `infrastructure` to `application` to `domain`. `domain` imports only the standard library, and the inner layers do not import `importlib`.
- Route every subprocess through `infrastructure/process.py` so `check_command` applies, and validate branch and feature names with `check_ref`. Errors must not repeat the refused value.
- Do not suppress a security finding (`# nosec`, `# noqa: S...`, Bandit skips or weaker check settings) to pass a check. Fix the cause or ask the human.
- Obtain approval before deleting files, changing environments or pushing Git changes. Ask before adding a factory role.

## Operational data

Checkpoint files default to `.runs/`. Logs default to `logs/debug.log` and `logs/errors.log`, with `FACTORY_LOGS_DIR` overriding their directory. The logging boundary accepts closed event metadata and structural diagnostic frames. Free text, paths, process arguments/output, exception messages and source lines are excluded. Files use owner-only permissions, and symlinks at the final log-file entries are rejected. The configured parent directory may resolve through symlinks. CLI and MCP errors expose safe notices. Historical logs retain their contents, and checkpoints and temporary context remain confidential artifacts. The Developer's test-free workspace is distinct from factory logs and checkpoint storage.
