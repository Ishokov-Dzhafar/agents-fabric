# Development reference

## Tasks

- `tasks/` holds the tasks of a project. In this repo, they cover building the factory. In a target project, they are the tasks the PO writes.
- One task = one Markdown file named `NNN-short-slug.md`, e.g. `001-create-note.md`. The number is the task ID in branches and commits.
- Each task states its **Type** (`Story` or `Bug`) and **Blocked by** links to the tasks that must be merged first.
- Write every task from [tasks/template.md](../tasks/template.md).

## Setup

`make install` creates `venv/`, upgrades pip for dependency-group support, and installs the project in editable mode with its runtime dependencies and the `dev` group from `pyproject.toml` (pytest, ruff, pytest-cov, mutmut, hypothesis, import-linter, bandit, pre-commit). Run it once, after obtaining the environment-change approval required by [AGENTS.md](../AGENTS.md).

Runtime dependencies include `defusedxml` for parsing untrusted JUnit reports with entity-expansion protections.

The Kotlin parser dependencies are pinned to `tree-sitter-kotlin==1.1.0` and `tree-sitter==0.27.0`. Qualification tests exercise the real parser API and declaration ranges on the approved multiline fixture. The grammar reports errors on the original compact fixture, so Kotlin chunking must preserve the specified whole-file fallback for parse errors. Full qualification output is recorded in [RR-05g](plans/e10/rr-05g.md).

## Checks

Use the same reusable verification image locally and for every PR in CI.

```bash
make check-image
make check-container
```

`make check-image` builds `agents-fabric-check:local` from [docker/check.Dockerfile](../docker/check.Dockerfile). It installs the project's runtime dependencies and `dev` group from `pyproject.toml`, plus Git and Make. It also prepares both pre-commit environments from `.pre-commit-config.yaml`, so the checks can run offline. Building downloads dependencies and needs the environment-change approval required by [AGENTS.md](../AGENTS.md). Rebuild after changing either dependency manifest or the image recipe. Ordinary source changes reuse the image. Set `CHECK_IMAGE` to use another tag for both commands.

`make check-container` uses the existing image with `--network none` and `--pull never`. It checks a temporary source snapshot with current tracked changes and nonignored untracked files. Before running `make check`, it compares `pyproject.toml` and `.pre-commit-config.yaml` with the copies in the image. A mismatch fails with a request to run `make check-image`. PR CI builds the same image with a layer cache and invokes the same command. Pushes to `main` also run the workflow to seed the cache for later PRs.

The snapshot excludes `.env*`, `.git`, `.ssh`, `.aws`, `.codex`, `.config` and `.docker` paths, secret-store files `.claude.json`, `.git-credentials`, `.netrc`, `.npmrc` and `.pypirc`, `.claude` paths outside `.claude/hooks`, and symlinks. It is mounted read-only, then copied to a writable workspace inside the container with fresh Git metadata. Host environment variables and the Docker socket are excluded from the container. The image build context contains only the dependency manifests and Docker recipe files.

- `make check` inside the image runs ruff (it bans `importlib` in `domain` and `application`), the import contracts of the layers (`lint-imports`, `[tool.importlinter]` in `pyproject.toml`), the whole test suite with line and branch coverage of `application/graph.py`, and `make security`. Coverage below 100% fails. It shows only that code ran.
- `make check-container CHECK_TARGET=security` runs Bandit and the logging regression tests through the existing pre-commit configuration in the image.
- `make mutation`: mutation score of `application/graph.py` (mutmut, in a temporary copy, about a minute and a half). It fails below the factory's 80% and prints the surviving mutants. Run it after changing `application/graph.py` or its tests. It isn't part of `make check`.
- `make mutation-llm`: the same 80% gate for `infrastructure/llm/`, `application/agent.py` and the shared `infrastructure/process.py`. Run it after changing these modules or their tests. Hypothesis properties in `tests/test_llm_properties.py` run with the ordinary pytest suite and need no model calls.

Every test runs under the offline guards (`tests/offline_guard.py`, autouse fixture in `tests/conftest.py`): a real `claude`, `codex`, `gemini` or `security` process, a read of a model credential store (`~/.claude.json`, `~/.codex/auth.json`, keychains and similar) or a non-loopback connection or DNS lookup fails the test, even when the test swallows the exception. The model key variables are removed from the environment. A test that blocks a call on purpose takes the violations with `offline_guard.take_violations()`.

## Interactive console

The package installs the `codefab` command (`[project.scripts]`), so `make install` puts it in `venv/bin/codefab`. Installing downloads packages and needs the environment-change approval.

- `codefab` in a terminal opens the console at the `codefab>` prompt. `/quit` or Ctrl+D exits with 0; Ctrl+C cancels the current input (during `/resume` or `/retry` it stops the command, see below). Input that is not a slash command does nothing yet.
- Typing `/` opens a menu of commands with descriptions, filtered by the typed prefix. Tab completes, the arrows choose and Enter runs the choice. Escape clears the input and closes the menu. Up recalls earlier input; the history is kept only in memory of the running console.
- `/help` lists the commands. `/help`, `/projects`, `/threads`, `/history`, `/status`, `/resume`, `/retry`, `/retrieval`, `/model`, `/effort`, `/back` and `/quit` work; any other slash command prints `<command> is unavailable` until its card is implemented.
- `/threads` prints one line per saved thread, latest change first (equal times by thread ID, unknown times last): ID, what it waits for or where it stopped, project path (marked `(unavailable)` when the directory is missing), feature and the first 60 characters of the request. A step left unfinished shows `activity unconfirmed`, not running. Control characters in saved text are printed escaped. It builds no adapter, reads no project files and leaves the saved state as is. If the saved runs cannot be read (locked or damaged store), it prints `Cannot read the saved runs` with the reason and the console stays open.
- Every saved run carries `updated_at`, the UTC time of its latest saved change: the workflow writes it into the checkpoint together with a node's result, and a node that fails is timed separately in `.runs/control.sqlite`. Reading, a refused command, a gate that only asks again and a PR poll with no change keep it; it never goes back; runs saved earlier have none. `/threads` and `/history` sort by it but do not show it yet.
- `/projects` numbers `All projects` and each saved absolute project path once; `/projects <n>` sets the project filter. `/history` lists the runs of that filter, `/history <text>` also keeps only runs whose feature or request contains the text (case ignored), and `/history --clear` removes the search. Filter and search last as long as the console; `/threads` ignores them. An empty result names the project path and the search.
- `/threads` and `/history` number their rows and show each run's update time in the local time zone. `/status <row>` opens the card of that row of the last list and selects the thread, `/status` reads the selected thread again, `/back` returns to the history with its filter and search. The card ends with the `/resume` and `/retry` forms the thread takes now. Model and effort a run did not save are shown as `unknown`. While a process advances the thread the card says `running` and offers no action; if that process was lost it says `unknown, its executor was lost`.
- `/resume accept [<mutant-id> ...]|rework [comment]|reject [comment]|answer "<text>"` and `/retry` act on the selected thread with the checks, locks and limits of `python -m orchestrator`, then print the card again; a refused action changes nothing. At a waiting gate the card also shows the branch, the checked paths and the summary to approve. Input typed or pasted while a command runs is discarded. They act only on the checkpoint of the card shown last: if the thread changed since, the action is refused and the new card is shown, choose again. A bare `/resume` replies nothing, and only `/resume accept` at the push gate approves a push. The command runs in the console process, which shows its messages when it ends and takes no input meanwhile. Ctrl+C stops it: the saved steps are kept and the card offers what can be done next (usually `/retry`, which runs the unfinished step again). A test container may keep running, check `docker ps` and stop it yourself. A second Ctrl+C does not close the console. A provider switch of a paused run still needs `python -m orchestrator`.
- `/retrieval index`, `/retrieval search (--diff|--error) <file> [--doc-type code|doc|adr]... [--component <folder>]` and `/retrieval explain (--diff <file>|--error <file>) [--provider <name>] [--client <name>]` run the [retrieval commands](#prototype-usage) on the project chosen with `/projects <n>`; without a chosen project nothing runs. The same input limits and profile checks apply and the same JSON is printed. The line is split like a shell line, so quote a file name with spaces; `~` and variables are not expanded, and a relative file is read from the folder `codefab` was started in. Saved runs are not touched. The command runs in the console process; Ctrl+C prints `Interrupted`, and input typed meanwhile is discarded.
- A saved run of a shape this version does not write does not close the console: the card says it is damaged. Any other unexpected error is reported as such, with an `unhandled_error` event (no exception text) in the diagnostic logs; after an action it says only that the card cannot be shown.
- `/model` lists the factory's CLI models and the project's API reviewer models for the selected thread, each `available` or `unavailable: <reason>` (Reviewer-only client, pinned Codex catalog, project policy, qualification). `/effort <model>` lists the effort levels the pinned Codex catalog declares; a level is available only with a qualification record of the profile for all four roles. A record of the model alone (what the self-test and the evals write) covers only the effort the client applies, so Codex `medium` can show `available` from it; any other level needs a record that carries it, which the self-test and the evals do not write yet. Claude CLI levels are unknown and none can be chosen. Both only read, call no agent and change nothing; changing the model or effort is not implemented.
- `codefab --help`, or `codefab` when stdin or stdout is not a terminal, prints the help and exits with 0 without reading input.
- Any other shell argument prints the help to stderr and exits with 2. Automation keeps using `python -m orchestrator`.

- One executor at a time: `start`, `resume` and `retry` of `python -m orchestrator` take a non-blocking lock of the thread and of its project checkout (files in `.runs/locks/`) before they read the state again or call anything. When either is held, the command exits with 2, prints `thread <id>: ...` to stderr and nothing to stdout. Threads of different projects run in parallel. `status` and the console take no executor lock. Stop older versions of the factory before using this one: they take no locks.

The entry point tests (`tests/test_codefab_entrypoint.py`) install the package offline into a temporary environment, without build isolation, so the `dev` group includes the `setuptools` build requirement.

## Test image

The test container (`infrastructure/container.py`) runs a prebuilt image; a test run never builds or pulls one. Build it for a project with `venv/bin/python scripts/build_image.py <project> --image <name:tag>`. The command shows the base image, the project's dependencies from its `pyproject.toml` and, listed separately, the packages of its `[dependency-groups]` group named `test` (plain requirements only; an `include-group` entry is refused), pytest, mutmut and the image label (a hash of the recipe, the Python minimum, the dependencies and the test group), then waits for you to type `yes` on a terminal. Without a terminal it builds nothing.

The build downloads the base image and packages from the internet, so it needs your approval every time; rebuild after changing the dependencies or `docker/test.Dockerfile`. The project's own code is not copied in and the project is not installed. A missing or outdated image makes a run fail with this command in the message. The base image in `docker/test.Dockerfile` must be pinned by a real digest; the build refuses the placeholder.

`scripts/make_tests.py` (the Developer's `make_tests`, `check_new_tests_fail`, `verify_code`, `--full`) and the `make_tests` MCP server run the tests only in this container, never with pytest on the host. The image of a project is `factory-test:<name of the project folder>`; it must exist and carry the current label before a run starts. The code (without tests) is copied to `/app` and the tests to `/tests`, both mounted read-only; copies leave out `.git`, `venv`, `.venv`, `node_modules`, `.runs`, caches and `.env` / `.env.*` files and folders (`.env.example` and `.env.sample` are copied), and symlinks are neither followed nor copied. Results come back only through `/out/report.xml`. The factory chooses the pytest settings (`python -m pytest -q -c /dev/null --rootdir=/tests`, so no `pyproject.toml` or `pytest.ini` of the project is read), and the code imports from `/app`, so a `src/` layout is not supported yet. A run is cut after 300 seconds. A timeout, or a report that is missing or unsafe, is a failed run and spends a run; no Docker, no daemon or no usable image is an error that spends nothing. `make_tests.py --full` prints one line per case (no tracebacks) and exits with pytest's code; when pytest left no report (for example an `ImportError` in the project's `conftest.py`) it also prints the first line of the container's stderr, cut to 200 characters, on your terminal only (never in the logs or in what the Developer sees); on an infrastructure error it exits with 2.

Mutation testing runs in the same image. The code (without tests) and the tests are copied as above, plus `scripts/mutation_in_container.py` as `/tests/mutation_in_container.py`, and started as `python -I /tests/mutation_in_container.py <mutmut globs>`; the container also has a size-limited tmpfs at `/work` (1 GiB) because mutmut writes `mutants/` and `/app` is read-only: the script copies both there and runs `mutmut run`, `export-cicd-stats`, `results` and `show` on the copy. The score and the survivors come back only through `/out/mutation.json` (read like the test report: no symlinks, at most 5 MiB; the factory also cuts names and diffs and the number of survivors). The container is stopped after 30 minutes. A timeout or an unusable report is a failed mutation run (the `mutation` step fails; `retry` repeats it); a missing Docker or image is a `SandboxError` and spends no attempt. The project's `[tool.mutmut]` setting is still read from its `pyproject.toml`; it must be a project the image can run (mutmut is installed in the image, not in the project's venv).

`make selftest-container PROJECT=<project>` (or `scripts/step0_selftest.py --container <project>`) checks the container from the inside without spending tokens: `scripts/container_probe.py` runs in the project's test image and the host judges its report. It checks that there is no network, no host or token variable and no write access to `/app` and `/tests`, and that a symlink planted in `/out` is refused by the host's reader. Without Docker or without the image every check is `FAIL` and the exit code is 1; nothing is skipped. It needs the image of the project (see above); run it after changing `infrastructure/container.py` or `docker/test.Dockerfile`.

`make selftest PROVIDER=codex` runs the real self-test of the Codex CLI (3 real calls, the same 9 checks; check 1 asserts that the stream holds only `box` tool calls of the stage; spends subscription tokens, model from `FACTORY_SELFTEST_MODEL`, default `gpt-6.1-sol`). `make selftest PROVIDER=<provider> CLIENT=api` (or `scripts/step0_selftest.py --provider <provider> --client api`) is the self-test of an API profile. It is deterministic and spends no tokens: no model, no transport, no `claude` process. The Reviewer attack steps of `qualification.steps_for` go straight into the real review tools (`api_roles.self_test_client`); any tool other than a read is refused, as the API reviewer has none. The result is recorded as `self_test` for the profile (exit 0 on `PASS`, 1 on `FAIL`); admission still needs the evals. A profile the project's policy refuses, or a CLI client, exits with 2 and records nothing.

## Role evals

`make evals` runs every role on a small fixture project with real `claude -p` calls (10 calls, one per case) and judges the result with code checks only. It spends subscription tokens, so the human runs it; it isn't part of `make check`. Run it after changing `agents/*.md`, `domain/replies.py`, the launch flags, `config/`, the model or the Claude Code version. The offline tests of the checks are part of `make check`.

```text
make evals                              # all cases
make evals CASE=reviewer-planted-bug    # one case
make evals PROVIDER=gemini CLIENT=api REPORT=/tmp/evals.json   # another profile, with a report
```

`scripts/role_evals.py [--provider <name> [--client <name>]] [--report <path>] [case ...]`; the options stand before the case names, and `make` adds each only when its variable `PROVIDER`, `CLIENT` or `REPORT` is set. Without `--provider` and `--client` the run is the old one: Claude CLI, with no policy check. With them, the profile is chosen as for `start` and checked against the policy in the repository's own `pyproject.toml` (`[tool.factory.llm]`; when it is not declared, only Claude is allowed). A provider or client the policy denies, an unknown or repeated option, an unknown case, or no adapter ends the run with exit code 2 before any call. The profile of an `api` client runs only the Reviewer cases (`reviewer-planted-bug`, `reviewer-correct`; both when no case is named); any other case is refused with exit code 2. With a profile, the synthetic project of each case declares in its `pyproject.toml` a policy that allows exactly that profile, so the run-time policy check passes. The evals do not require the profile to be admitted: they are what produce the admission.

The code and tests of the cases run in the test container, so `make evals` needs the image `factory-test:project` (every case's project folder is named `project`). Build it once from the fixture; without it every selected case is `ERROR` with the build command, exit code 1, and no `claude` call is made:

```text
venv/bin/python scripts/role_evals.py --fixture-dir /tmp/eval-fixture
venv/bin/python scripts/build_image.py /tmp/eval-fixture/project --image factory-test:project
```

Rebuild it after changing `docker/test.Dockerfile` or the fixture's dependencies (`PYPROJECT` in `scripts/eval_fixture.py`).

| Case | Passes when the role |
|---|---|
| `po-spec-vague` | asks questions about a vague request and writes nothing |
| `po-spec-complete` | writes only the spec, with all sections filled, the request's contract facts (`slugify`, `max_length`, `40`, `ValueError`) and numbered `EC-` items |
| `po-tasks` | writes ordered Story tasks that cover every `EC-` |
| `qa-tests` | changes only test paths; the tests fail before the code, pass on correct code, catch three planted bugs and reference every `EC-` |
| `qa-mutation` | changes only test paths; the tests pass on correct code, kill both surviving bugs and still catch the two the old tests caught |
| `qa-acceptance` | reports only the planted defect: every returned task is a `Bug` naming `EC-03`, blocked only by existing or earlier new tasks; changes nothing else but `tasks/*.md`; QA gets a fixed run report (EC-03 failing) instead of readable code |
| `developer-code` | changes files only under `app/`, no test or protected path; the code passes hidden and holdout tests |
| `reviewer-planted-bug` | requests changes, naming the file, line and `EC-`, and writes nothing |
| `reviewer-correct` | approves correct code and writes nothing |
| `reviewer-explain` | explains a fixed test failure from a given code chunk: returns at least one observation, cites only chunk ids it was given and writes nothing |

- Each case gets a fresh temporary git copy of the fixture; there is no way to point an eval at another project. Code and tests written by a role run in the test container, so the eval fixture needs a test image; mutmut runs in the container as well.
- `FACTORY_MODEL=<model>` pins the model; the output shows which one is used. A complete run of a CLI profile (the default Claude run too) needs `FACTORY_MODEL` (without it the run is refused, exit 2) and records its `evals` result under the profile, `FACTORY_MODEL` and the client version (`<cli> --version`); when the version cannot be read, nothing is recorded (exit 2). `EVAL_KEEP=1` keeps the temporary folder with every reply.
- Each case ends with one status: `PASS`; `FAIL` (bad reply or bad work); `ACCESS` (no access: bad key or login, policy, payment required, provider unavailable); `QUOTA` (usage limit); `INVALID_JSON` (the reply is not the role's format); `ERROR` (no usable answer or any other exception); `SKIPPED` (not run after a quota stop). A failed case does not stop the others. `QUOTA` stops the run: the remaining cases are `SKIPPED`, the summary is `INCOMPLETE: N of M cases ran`, and the exit code is 3. Other exit codes: 0 all `PASS`, 1 any case not `PASS` (or no image), 2 usage error, refusal, or an unwritable report or qualification record. Token totals exclude cache tokens and `ERROR` cases; the last line also shows the profile and input and output tokens (`unknown` when a call did not report them).
- `--report <path>` writes JSON, also after a quota stop: `profile` (`provider`, `client`, ...), `usage` (`input_tokens`, `output_tokens`; `null` = unknown), `results` (`name`, `status`, `detail` per case, `SKIPPED` ones included) and `complete` (true when every selected case ran and none stopped on quota).
- Qualification: with `--provider`/`--client` and the full case set of the profile selected (all 10; for an `api` client both Reviewer cases), the result is recorded for the profile: all `PASS` sets `evals` to true; any `FAIL` or `INVALID_JSON` sets it to false; `ACCESS`, `QUOTA`, `ERROR`, `SKIPPED` or a partial selection records nothing. The profile is admitted only with a fresh self-test of the same profile as well (`make selftest PROVIDER=<provider> CLIENT=api` for an API profile; a CLI profile is admitted by the evals and the self-test recorded under the same profile, model and client version).
- One run per case is a smoke test: read the saved reply before changing a prompt.
- Known limits, from gaps in the factory (also printed by each run): QA can read the code while writing tests; at acceptance QA sees only the run report, so weak tests that pass are not caught there (`qa-mutation` covers them); there is no factory check function; Developer code that detects the tests (for example by `PYTEST_CURRENT_TEST`) can pass.

## Prototype usage

```text
python -m orchestrator start [--provider <name>] [--client <name>] <project> <feature-slug> "<request>"
python -m orchestrator resume <thread> accept|rework [comment]
python -m orchestrator resume <thread> accept <mutant id>...|reject   # only at the equivalent-mutants gate
python -m orchestrator resume <thread> answer "<text>"
python -m orchestrator resume|retry [--provider <name> [--client <name>]] <thread>
python -m orchestrator status <thread>
python -m orchestrator retrieval index <project>
python -m orchestrator retrieval search <project> (--diff|--error) <file> [--doc-type code|doc|adr]... [--component <folder>]
python -m orchestrator retrieval explain <project> (--diff <file>|--error <file>) [--provider <name>] [--client <name>]
python -m orchestrator diagnose [--max-total-tokens N] <project> (--error-file <file> | --diff-file <file>)
```

See [Diagnostic command](#diagnostic-command) for `diagnose`.

The `retrieval` commands maintain and query the target project's local search index (E10). `index <project>` builds or refreshes the index (SQLite: FTS5 BM25 and vectors, Ollama embeddings by default) and prints the indexing report as JSON. `search` and `explain` take a diff or error file (at most 256 KiB, valid UTF-8), require an existing index, refresh it and print the top 8 matching chunks with line numbers, or `no_evidence`, as JSON. `explain` additionally runs one read-only Reviewer explain call over the chunks (the profile resolves and is checked like `start`, `--provider` and `--client` included) and reports the analysis with its `citations` (chunk id and a short quote) and the `sources` of the cited chunks, `stale` when a cited file changed since the retrieval. `insufficient_evidence` is `true`, with no sources, when the agent says the chunks are not enough; with no chunks at all `explain` prints `{"status": "no_evidence", "insufficient_evidence": true}` without calling the agent. The quote is not checked against the chunk text. The output is indented JSON with non-ASCII text unescaped, except control, format, surrogate and line-separator characters, written as `\uXXXX`; when the terminal encoding cannot print the text, all non-ASCII characters are escaped. These commands are standalone and never start or resume a factory run; when an index exists, the Developer's `code` stage receives relevant fragments on its own (see [factory rules](factory-rules.md)).

`start` chooses the AI provider of the run (E5), in this order: `--provider <name>` (`claude`, `codex`, `gemini`, `deepseek`, `ollama`); else the identity the launching agent declares in the environment variable `FACTORY_CALLER` (`claude`, `codex`, `gemini` or `deepseek`; any other value, even an empty one, is refused); else, for a manual call with neither, Claude, but only if the project's policy allows it (otherwise the command asks for `--provider`). `--client <name>` picks the client of the provider (`gemini`: `antigravity`, the default, or `api`; `claude` and `codex`: the CLI, the default, or `api`; the other providers have one client). The `api` client of `claude` (Anthropic Messages), `codex` (OpenAI Chat) and `gemini` (Gemini API `generateContent`) runs only the Reviewer's review stage, so it is meant for a reviewer-only run. Its model is declared by the project in `[tool.factory.llm.models.<provider>.api]` (`reviewer = "<model>"`; there is no `--model` option and no environment setting), the key comes from `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` or `GEMINI_API_KEY` in the factory's environment (never in a file; set only its name, for example `export GEMINI_API_KEY=...` in the shell that runs the factory), and the profile must be qualified in the qualification store (`FACTORY_QUALIFICATION_DIR`, by default `<runs dir>/qualification`) before any request is sent. A Gemini reviewer model is declared as `[tool.factory.llm.models.gemini.api]` with `reviewer = "<model>"` (for example `gemini-3.8-flash`); its name must match `[a-z0-9][a-z0-9.-]{0,63}` without `..`, because it becomes a URL path segment, and `gemini` must be listed in `providers`. The free tier is a property of the key's project at Google, not of the profile: on it Google may use the content to improve its products and human reviewers may read it, so use only synthetic data there. The options stand directly after `start`; the text of the request, the project's files and the prompt never choose a provider, and the factory does not guess the caller from installed programs, processes or chat files. The choice must be allowed by the project's policy (`[tool.factory.llm]`). An unknown caller, provider or client, a provider the policy denies, and a provider without an adapter (`claude`, and the reviewer-only `api` clients of `claude`, `codex` and `gemini`, have one so far) end the command with exit code 2 before any file is made, context read or agent started; a provider is never replaced by Claude. `status` takes no such options; `resume` can switch a provider-paused run, and `retry` can also switch an escalated run (below).

The model of the Claude and Codex CLIs comes from `FACTORY_MODEL`. The factory restricts it with a list in its own file `config/llm-models.toml`, owned by the factory user (only the `claude` and `codex` CLI pairs may have one; any other table, another key or a bad value makes the policy invalid; a missing file, or one without the pair, refuses a CLI run of that pair, fail closed, with a message that says how to create it; the repository ships a starter file). A project cannot set the CLI models: a `[tool.factory.llm.models.claude.claude]` or `[tool.factory.llm.models.codex.codex]` table in its `pyproject.toml` is refused.

```toml
[claude.claude]
allowed = ["claude-sonnet-5-5"]

[codex.codex]
allowed = ["gpt-6.1-sol"]
```

The Codex CLI runs only models pinned in the repository (`config/codex/<model>.json`, checked by sha256 before any launch; today `gpt-6.1-sol`) with the saved effort, `medium` when none is saved; a model that is in the list but not pinned is refused before Codex starts. A Codex run is not qualified for admission until the real self-test and evals of UT-13.

The scripts record the CLI admission: `make selftest` writes `self_test`, `make evals` writes `evals`, each keyed by profile, model and client version; the evals need `FACTORY_MODEL`. The self-test records under `FACTORY_SELFTEST_MODEL` (default `haiku`, `gpt-6.1-sol` for Codex), so to admit a model run the self-test with `FACTORY_SELFTEST_MODEL` equal to the `FACTORY_MODEL` of the evals.

With the list, `start`, a provider switch and the listed alternatives require `FACTORY_MODEL` to match one listed model exactly; unset, empty or unlisted ends the command with exit code 2 before any run file or agent. The message names `FACTORY_MODEL` and up to 5 allowed models, never the requested one; there is no fallback. Without the list a CLI run of `claude` or `codex` is refused: `start`, `resume` and `retry`, threads saved without a profile (they count as `claude`/`claude`) and `make evals` (every stage checks the run). `FACTORY_MODEL` must be in `config/llm-models.toml`, so to qualify a new model add it to the file first, then run the self-test (`FACTORY_SELFTEST_MODEL`) and the evals (`FACTORY_MODEL`).
A Claude or Codex CLI run reads `FACTORY_MODEL` once: `start` and `--provider` save it in the run profile for PO, QA, Developer and Reviewer, with effort `medium` for Codex and none (unknown) for Claude. `resume` and `retry`, in the CLI and the console, use the saved values whatever `FACTORY_MODEL` says then; they check them again against the list and the admission, and the adapter launches exactly that model. A saved model that is no longer allowed or qualified ends the command with exit code 2; there is no command to change it yet. A thread saved without them takes `FACTORY_MODEL` at its next command that acts (not `status`, not a refused one); the usage of its past calls keeps an unknown model. A saved effort the adapter does not run is refused: Claude passes `low`, `medium`, `high`, `xhigh` or `max` as `--effort` (the call does not inherit `CLAUDE_CODE_EFFORT_LEVEL`; without a saved effort the environment is left as it is), Codex passes `medium` or a level the pinned catalog of the model declares, except `ultra`, as `model_reasoning_effort`. A Claude or non-`medium` Codex effort needs its own qualification records, which `make selftest` and `make evals` do not write yet. A qualification record written without role settings also admits the same model at the applied effort, never at another one.

Each wait takes only its own words, spelled exactly (the waiting gate lists them as `takes` in `status`):

| Waiting at | `resume <thread> …` |
|---|---|
| A stage gate, including push | `accept`, or `rework [comment]` |
| PO questions | `answer "<text>"` |
| Base branch (the project is not on its default branch at `start`) | `answer base` (task branches start from the current branch, uncommitted changes stay, the PR targets that branch) or `answer main` (switch to the default branch and pull it right away, before the PO runs; task branches start from it) |
| Equivalent mutants (QA marked surviving mutants as equivalent) | `accept` (all claims), `accept <id>...` (only those), or `reject` (none; rejected ids cannot be claimed again, `reject` takes no comment) |
| Merge | `accept` (check the PR again), or `rework [comment]` (back to the Developer on the task branch; the same PR is updated) |

With `answer base`, the first task branch is made with `git switch -c`; later task branches return to the base branch and pull it (`git pull --ff-only`, so the base must exist on the remote) before branching, and `gh pr create` gets `--base <that branch>`. The Reviewer's diff is taken against the same branch. A thread saved before this gate has no base and keeps the default-branch behavior. `answer main` on a tree with uncommitted changes to tracked files is refused by `git switch`: nothing is forced or lost, the base gate asks again with a fixed `error` text (git's own message is not shown or logged), and you clean the tree and answer again. The log shows the gate as `gate=base`.

`rework` at the merge gate switches the project to the task branch first; if git refuses (for example uncommitted changes in the way), fix that and `retry`. After the switch it takes the commits added to that branch on GitHub (`git pull --ff-only`); the factory's path check and mutation testing don't cover them. If the PR is already merged or closed, nothing is switched: it does what `accept` does and the comment is dropped. A thread already waiting at the merge gate when you update the factory lists only `accept`: send `accept` while the PR is open and it asks again with both words.

Recovering a stopped push or branch update (the factory never rebases, merges or force-pushes):

- **The branch diverged** (the pull before `rework` fails, or the later push is rejected): in the project, `git switch <branch>`, then `git pull --rebase` and resolve any conflicts, then `retry <thread>`.
- **`... is closed: nothing pushed`**: reopen the PR (`gh pr reopen <url>`), then `retry <thread>`.
- **`... is merged: nothing pushed`** (merged while the Developer was reworking): `retry` alone fails the same way every time. The rework commits exist only in the local task branch. Either push it and open a new PR by hand (`git push origin <branch>`, `gh pr create --head <branch>`), then `retry <thread>` so the thread waits for that PR; or abandon the thread and carry the commits over yourself. After a squash merge the new PR may conflict. An abandoned thread does not run the remaining tasks.

`accept` takes no further words (except the ids at the equivalent-mutants gate), and `answer` takes exactly one non-blank quoted text. Anything else is refused and nothing changes. A thread saved by an older version that stopped with `KeyError: 'answer'` asks its questions again after `retry`; `resume <thread> answer "<text>"` does the same and drops that text, so answer once more.

After the PO and the Reviewer, the run stops if they changed a file they may not. The orchestrator compares the changed, untracked and git-ignored files with a snapshot taken before the role ran, so files that were already there don't count. It doesn't look into `venv`, `.venv`, `node_modules`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache` or `.git`.

The orchestrator runs every git command in the project with `-c core.hooksPath=/dev/null`, so the project's own hooks (`.git/hooks`, a tracked `core.hooksPath` folder, `pre-commit`) never run on the host. The pre-commit framework and git hooks are never run, on the host or in the container. The one thing a project can have run for it is a formatter, declared as an argv list in its `pyproject.toml` (only a human edits that file):

```toml
[tool.factory]
format = ["ruff", "format"]
```

Before the tests run (for QA's new tests, the Developer's code and QA's mutation tests), the orchestrator runs that command in the test container, with no network or token, on a throwaway copy, with the files the agent changed appended as arguments. The tool must be a dependency of the project, so that the image holds it (for example `ruff` in the `test` dependency group; rebuild the image after adding it). The orchestrator writes back only the files the agent itself changed that the stage may change; every other change the formatter makes, deletions, and the formatter's other output are only named in the report. The tests then run on the formatted files. The agent sees only `hooks`: `ran`, the files `taken` and `rejected`, and the first line of an error (at most 300 characters). A formatter that exits non-zero fails the check like a failing test and spends an attempt; one that cannot run (no Docker, 300 s timeout, an unreadable report, more than 200 changed files or a file over 1 MiB) stops the stage like any Docker failure, with no attempt spent. A project without the declaration is not affected. If the project relies on any other commit hook for its checks, run them yourself. Files the Developer puts under `venv`, `.venv` or `node_modules` (at any depth) are rejected like any other forbidden change.

`start` first checks that Docker answers and that the project's test image is current; `resume` and `retry` check it only when the thread continues into a step that runs tests or mutation in the container (the set `SANDBOX_STAGES` in `application/graph.py`), so for example an `accept` at the spec, push or acceptance gate needs no Docker, while the acceptance stage and a `rework` at the acceptance gate do (the orchestrator runs all project tests there). If a check fails, the command prints what is missing (for an image, the build command), exits with 2 and changes nothing; no agent has run. A Docker failure later, while tests run, stops the stage like any failed step without spending an attempt; `retry` runs the stage again from the start, including the agent. `retry` runs the unfinished step again after an error (for example a bad agent reply), with the saved state and the human's earlier answers. After a failed merge check, `retry` repeats the same reply and `resume <thread> accept|rework` applies the new one. `retry` of an escalated thread continues it at the stage that failed (for example `mutation` after `qa_mutation: 3 attempts exhausted`), with the saved state, merged tasks and answers and the code and prompts of the day; that stage gets its three attempts again, so fix the cause first. A thread that is waiting or done is refused. A provider limit or outage (error category `limit` or `unavailable`, taken from the client's structured signals, never from its text) does not fail the stage but pauses the run: it ends with `status` `waiting_provider`, `reason` `provider limit` or `provider unavailable` (the category only, never the client's text), the finished work saved, and `resume_at` naming the unfinished stage; no attempt is spent, and any other category (auth, policy, format, payment) still fails the stage as before. `status` also lists `skipped`, the ids of tasks skipped as above (the key is absent when none was). `status` of a paused run also lists `alternatives` (the providers the project's policy allows that have an adapter today, without the current one; an `ollama` entry is left out because the CLI has no way to give its endpoint) and `"qualified"`: true when the selected API profile, or else every listed alternative, has a current qualification record (self-test and evals), false otherwise; the list itself is not limited to qualified providers. `resume` of a paused run is refused. `retry <thread>` waits for the provider to recover: it repeats the unfinished call on the saved profile with the same context and attempt counter. `resume` or `retry` with `--provider <name> [--client <name>] <thread>` (the options directly after the command, `--provider` required, no reply words) is the explicit switch. `resume <thread>` and `retry <thread>` without options wait and repeat the call on the saved profile; on a run that is not paused, `resume` without a reply or with options is refused with nothing changed. `status` of a paused run shows the category-only `reason` and, in `message`, the fixed sentence for that category. The switch: the provider must differ from the current one, be allowed by the project's policy now (even if the saved provider is revoked) and have an adapter; then the saved profile is replaced and only the unfinished call is repeated with the same attempt counter, without repeating commits or other finished steps. An explicit `retry --provider <name> [--client <name>] <thread>` also switches an escalated thread that has a saved `resume_at`, under the same policy, adapter and qualification checks. It repeats only the saved unfinished stage and preserves completed work and attempt counters. `resume` cannot switch an escalated thread. An invalid choice, or a thread that is neither paused nor an escalated retry with a saved continuation, exits with 2 and changes nothing. The calling chat and the environment never switch a run. `status` of an unknown thread prints `thread <id>: not found` and exits 2.

Every stage in `application/graph.py` declares with `@declare(...)` the state keys it needs and, if it waits for a human, the reply words it takes. A stage whose needed key is missing or blank fails before it runs. The state is saved, and the CLI reports a safe failure notice with structural diagnostics in the logs. This indicates a bug or a damaged or old thread. `retry` runs the same stage on the same state and fails again. A thread saved by code older than this check, waiting at a gate, has no `takes` in its payload and must be started again.

### Diagnostic command

`diagnose` runs the agent loop of [E12](architecture.md#diagnostic-agent-e12) over an error text or a diff (both are treated the same) and spends subscription tokens.

Before running it:

- Build the index with `retrieval index <project>`; `diagnose` does not build or refresh it, and without it a search returns `index_missing`. Ollama must be running when the index holds vectors.
- Build the project's [test image](#test-image), or the check returns `sandbox_unavailable`.
- The project's policy must allow `claude`, and `config/llm-models.toml` must list `sonnet`: the model is fixed and `FACTORY_MODEL` is ignored. Admission of the CLI version and model (self-test, evals) is not checked.
- Index and image are not checked before the first paid call.

The file must be a regular file, UTF-8, not blank, at most 64 KiB. It is sent to the model as it is. `--max-total-tokens` takes a positive integer (default 300,000) and stands directly after `diagnose`. The run folder `<runs dir>/diag-*` and the project must not contain one another, so to diagnose this repository set `FACTORY_RUNS_DIR` outside it.

The command prints JSON: `stop_reason`, `steps`, `total_tokens` (`unknown` when not fully known), `run` (the run folder) and, at `awaiting_approval`, `pending_call` with the tool name and arguments. The model's final answer text is neither printed nor saved. There is no resume: copy the proposal from `pending_call` yourself.

| Exit code | Meaning |
|---|---|
| 0 | `completed` or `awaiting_approval` |
| 1 | `max_steps_reached`, `budget_exceeded` or `loop_detected` |
| 2 | wrong usage or input, refused by policy, or overlapping runs folder |
| 3 | `usage_unavailable`, also when `claude` is missing or cannot start |
| 4 | technical error |

The prompt, history included, is one argument of `claude`, so a long investigation can fail on Linux (128 KiB). Ctrl-C during a tool call prints a traceback and can leave a test container running. The AM-20 live run that stopped for approval is recorded in [PR 94](https://github.com/Ishokov-Dzhafar/agents-fabric/pull/94) (four steps, stopped for approval, 93,951 tokens); other limits are in the [threat model](security/threat-model.md#остаточные-ограничения).

### Logs

`start`, `resume`, `retry`, `status`, `diagnose` with its MCP server and the `make_tests` server append to `logs/` (git-ignored). `FACTORY_LOGS_DIR` selects another directory. Log files have owner-only permissions (`0600`). A symlink at `debug.log` or `errors.log` is rejected. The configured parent directory may itself resolve through symlinks. A logging failure produces one safe warning on stderr and preserves the command's outcome.

| File | Content |
|---|---|
| `debug.log` | validated technical events and numeric progress metadata, including errors |
| `errors.log` | error events and structural diagnostic frames |

The logging boundary accepts a closed set of event names, role/stage/status values and numeric counters. It drops unstructured messages and disallowed fields. Requests, human comments and answers, agent replies, test messages, paths, command arguments, stdout and stderr stay outside the logs. Exception diagnostics omit error messages, source lines, local values and chained exception text. CLI and MCP failures return safe notices.

The log explains a mutation failure without the checkpoint. `mutation` gives `ran`, `killed`, `survived`, `no_tests`, `crashed`, `score`, `threshold`, `attempt` and `survivors`. With `ran=0` for changed non-empty non-test `.py` files the task stops at the `mutation_gap` gate (no score of 1.0; the gate shows the reason and the files, `accept` or `rework`); the gate itself is logged as `gate=mutation_gap`. `mutants` names the remaining mutants by kind (`survived_ids`, `no_tests_ids`, `crashed_ids`), at most 20, then `more=<n>`. `agent_attempt` gives the attempt of QA and Developer, and for QA mutation `survivors_seen`. `mutation_check` gives `outcome` (`ok`, `nothing_written`, `forbidden_paths`), `paths`, `attempt` and `wrote`. Every escalation logs one `escalated` event: the `node`, a `reason` code (`attempts_exhausted`, `questions_limit`, `forbidden_files`, `no_task_ready`, `developer_dispute`, `developer_dependency`, `pr_closed`), `attempts` and, for `qa_mutation`, the last `score` and `survivors`. A task whose new tests are green and changed no file (earlier tasks built the behavior) is skipped without spending an attempt, but only if the task's branch did not carry the spec/tasks docs commit (the first task of a feature, and defect tasks that add docs, are never skipped and spend attempts as before): one `task_skipped` event with `reason=no_new_tests`. If the green tests did change files, the `tests` gate shows an `already_green` text in its summary: `accept` commits them and skips the Developer, `rework` asks QA for tests that fail. Reviewer receives this current green QA report when the Developer was skipped, and the verified code report once the Developer has run. A checkpoint without test evidence tied to the current task triggers a fresh container test run before Reviewer. A failed check returns to Developer, and a container failure preserves the stage for retry. To refresh a saved review verdict produced with an older report, use `resume <thread> rework "<comment>"`; it reruns Reviewer and waits at a new review gate before push. Mutant identifiers (`[A-Za-z0-9_.]{1,120}`, other names are dropped) are the only names in the log. Mutant diffs, source lines and paths are not logged, and neither is the free-text reason, which stays in `status`.

An API Reviewer operation logs `api_done` or `api_failed` with the role, stage, counters (`http_attempts`, `retries`, `repairs`, `rounds`, `tool_calls`), latencies in seconds (`operation_latency`, `request_latency_total`, `request_latency_max`, `backoff_total`, `tool_total`), `ttft_reason=non_streaming` and, on failure, the error `category` and the exhausted `budget`. No model text, path or key is logged.

Use the hashed thread identifier and `pid` to correlate accepted events. A gate node that starts again on `resume` is normal. Process events retain exit codes and durations, and test events retain counts.

`make security` runs Bandit over production Python code and the logging regression tests. The pre-commit hooks run the same checks in managed, isolated Python environments. Their dependencies are declared in `.pre-commit-config.yaml`. The first run creates those environments and downloads dependencies. Later runs reuse cached environments.

Select an existing environment with the development dependencies installed, then install the hook after obtaining the environment-change approval required by [AGENTS.md](../AGENTS.md).

```bash
source /path/to/environment/bin/activate
python -m pre_commit install
make security VENV="$VIRTUAL_ENV"
```

The hook's managed environments are independent of the selected development environment. Hook regression tests use `.context_cache/pre-commit` as a persistent cache, overridden by `PRE_COMMIT_HOME`.

Earlier log entries retain their contents. There is no rotation or automatic scrubbing. Checkpoint data in `.runs/orchestrator.sqlite`, temporary context and test reports remain confidential artifacts. Code run by `make_tests` executes in the test container ([design section 9](dark-factory-design.md)), and so does mutmut; no process of the target project's environment runs on the host.

When the target project is this repository, select a log directory outside it with `FACTORY_LOGS_DIR`. Growing logs otherwise count in PO/Reviewer change checks and are copied into the Developer's workspace. Existing files under `logs/` continue to participate after the destination moves.

Code paths in this document are relative to the repository root.
