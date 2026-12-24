# Epics

Planned work beyond the current prototype. [dark-factory-design.md](dark-factory-design.md) stays the authoritative specification: where an epic disagrees with it, the spec wins until the human changes it. Section numbers (§) below refer to the spec. Open questions must be answered before an epic is broken into tasks.

Status: **Partial** = some of it exists in the repository; **Planned** = described in the spec, not built; **Not started** = no implementation of the feature.

## Overview

| Epic | Title | Status | Depends on |
|---|---|---|---|
| E1 | Architecture rules and import linting | Implemented | none |
| E2 | Per-role restrictions | Partial (container done; per-role settings moved to E5) | E1 |
| E3 | Telegram bot for commands and queries | Planned | none (E2 advised) |
| E4 | More test types for factory projects | Partial | E2 advised |
| E5 | Several AI providers | Partial (shared groundwork and reviewer-only API clients; no other provider) | E2 |
| E6 | Factory memory and project memory | Not started | none |
| E7 | Git hooks for developed projects | Not started | E1, E4 (for what they run) |
| E8 | Self-hosted package proxy (Nexus) | Not started | E2 |
| E9 | Deny dependency installs and version changes | Partial | none (E2, E8 complete it) |
| E10 | Hybrid retrieval for target-project repositories | Partial (RR-01..RR-14, RR-16, RR-17 merged, including RR-05b; acceptance of RR-05g, RR-05b and the live RR-15 open) | E1, E2, E5 role-tool restrictions |
| E11 | Hybrid Search homework on top of E10 (header, metadata pre-filter, grounded citations) | Partial (HS-00..HS-05 merged; live HS-06 open) | E10 (RR-13b, RR-13c; RR-15 for the live log) |
| E12 | AI Agents and MCP homework (AgentRunner, SDK MCP server, usage recovery) | Partial (AM-00..AM-17 merged into `feature/agents-and-mcp`, not into `main`; documentation, full offline check, live proof and submission AM-18..AM-21 open) | E10, E11 (Hybrid RAG index), E5 (Claude CLI) |

## Suggested order

This is a proposal. Spec §12 sets its own build order (Telegram is step 5, after the Reviewer), and a full real-agent run of steps 0–4 is still unverified.

1. **E9**: smallest, and closes gaps in protection that already exists.
2. **E1**: moves the agent launch code that E2 changes, so it goes first (decided).
3. **E2**: agent-written code currently runs on the host; most other epics build on isolation.
4. **E8**: pins what goes into the E2 test image.
5. **E4**: fills the test stage before hooks call it.
6. **E7**: runs the checks that E1 and E4 define.
7. **E3**: entry point, matches spec step 5 once the flow underneath is stable.
8. **E6**: needs real runs to show what is worth remembering.
9. **E5**: the human has approved it for the current version after E2. Its plan starts by aligning §2 and the other provider-specific rules with that decision.
10. **E10** adds target-project repository retrieval for Track 3. Offline indexing and search can be built after E1. Role integration requires the E2/E5 visibility restrictions. See [plan](plans/repository-retrieval-plan.md) and [tasks](plans/repository-retrieval-todo.md).
11. **E11** closes the gaps between E10 and the Hybrid Search homework: contextual header, `doc_type`/`component` pre-filtering, grounded prompt, citations with `insufficient_evidence`, named contract tests and a live log. It builds on E10 code and starts after RR-13b/RR-13c for the explain-format tasks. See [plan](plans/hybrid-search-hw-plan.md) and [tasks](plans/hybrid-search-hw-todo.md).
12. **E12** closes homework 7 (AI Agents and a custom MCP server): an `application.AgentRunner` loop with step, token, doom-loop and per-tool approval guards, a separate stdio MCP server on the official SDK, and a diagnostic CLI command over Hybrid RAG. It builds on E10/E11 retrieval. See [plan](plans/e12/plan.md), [checklist](plans/e12/todo.md) and [cards](plans/e12/README.md).

## E1: Architecture rules and import linting

**Goal:** the factory has defined architectures (packages, import rules) and enforces imports with linters.

**Features**
- Package layout and allowed dependency directions, written down.
- A linter that checks those import rules.
- The check runs automatically and fails on a violation.

**Acceptance criteria**
- Package boundaries and import rules are recorded in one place.
- A deliberately forbidden import fails the check and names the file and rule.
- The current code passes, or each exception is listed explicitly.

**Depends on:** none. **Status:** Implemented; `make selftest` and `make evals` have not been run since the move. Packages and rules: [architecture.md](architecture.md#package-layers). Linter, type and build checks of a target project are still a TODO in `infrastructure/local_ports.py`.

**Spec:** §5 (item 5) and §6 require a linter, type check and build after green tests; import rules extend that. §2 puts stack profiles and an architect role out of v1.

**Decided**
- Scope is the factory's own architecture only. Developed projects make their own architecture decisions.
- The factory uses DDD layers: domain, application, infrastructure, as top-level folders in the repository root (`orchestrator/` keeps only the entry points).
- No new factory role. Linters and rules (import rules, Ruff) check the architecture, all run by `make check`.

- `import-linter` checks the layer imports (a new dev dependency; installing it needs approval).
- `domain` uses only the standard library and its own pure modules.
- `application` may depend on `domain`.
- `infrastructure` may depend on both inner layers.
- The aggregated `Ports` interface belongs to `application`.
- The LangGraph workflow lives in `application`.
- Adapter creation and the SQLite connection live in `infrastructure`.
- Code moves layer by layer.
- `scripts/` and `.claude/hooks/` do not follow the layers.

**Open questions**
- None.

**Plan:** [e1-plan.md](plans/e1-plan.md), checklist [e1-todo.md](plans/e1-todo.md) (in Russian).

## E2: Per-role restrictions

**Goal:** no role can do anything beyond its job. Agents stay on the Mac with the existing subscription sign-in.

**Features**
- A separate permission settings file for each role, denying everything the role does not need.
- PO writes only tasks, QA only tests, Developer only code, Reviewer only reads.
- Web search for the PO only, each exact query approved by the user first; no fetching of arbitrary pages.
- No shell for any role; a role gets commands only by a separate human decision.
- Orchestrator path checks before commit stay as a second layer.
- Tests of the target project run in a container with no network and no token (one test image per project, built in advance).
- Hooks of the target project run in that container too, never on the host; only changes the stage may make are copied back.

**Acceptance criteria**
- Each role has its own settings file, and a write outside its job is refused at tool level.
- A search runs only after the user approves the exact query the PO showed, and no role can fetch an arbitrary page or run a shell.
- The Developer cannot see tests.
- `make_tests` never runs agent-written code on the host; without Docker it stops with an error.
- `make selftest` checks these and passes.

**Depends on:** E1 (it moves the agent launch code). **Status:** Partial.

*Done and verified in real pilot runs:* tests, mutation testing and the project's declared formatter run only in a container with no network and no token (image `factory-test:<project folder>`, built in advance); the project's git hooks never run; Docker preflight at `start` (at `resume` and `retry` only before steps that use the container); a Docker failure (`SandboxError`) spends no attempt; `make selftest-container PROJECT=…` checks the container without tokens (4/4 on the pilot); `make evals` needs the eval image and fails with `ERROR` before spending tokens without it (8/9 on the pilot; the `po-tasks` failure is a PO-prompt finding for E5); the `/factory` skill is a deprecated stub. Shell is off for every role; Developer and Reviewer have their own settings.

*Not done:* web search for the PO by consent (task 7), the acceptance path check (task 8) and the real role self-test (task 17). Per-role settings are done (tasks 4–6; since UT-10 the per-role limits live in the shared role tools and `config/role-settings.json` only denies the native tools). The real self-test is mandatory once a free test provider is available, because probing needs real model calls, which E5 provides instead of spending subscription tokens. The acceptance criteria on search and `make selftest` therefore stay open.

**Spec:** agents on the host and the test container follow §9. Web search for the PO extends it.

**Decided**
- Agents do not run in Docker. This replaces the earlier decision, and drops per-role images and a token inside containers.
- Only test runs use a container; test container limits start at 2 CPU, 4 GB, 30 minutes.

**Open questions**
- Can web search be enabled for one role with the current launch flags? Not verified.
- Docker Desktop licence terms for use in a company: to be checked.

**Plan:** [e2-plan.md](plans/e2-plan.md), checklist [e2-todo.md](plans/e2-todo.md) (in Russian).

## E3: Telegram bot for commands and queries

**Goal:** the owner drives and questions the factory from Telegram.

**Features**
- Commands: start a task, accept, rework, answer, retry.
- Queries about factory state.
- Notifications for gates, escalations and limits.

**Acceptance criteria**
- A full feature cycle can be driven from the bot.
- Messages from any ID except the owner's are rejected.
- A reply the gate does not accept changes nothing.
- A status query returns the state of a thread without changing it.

**Depends on:** none technically; E2 is advised before accepting remote input. **Status:** Planned. Only the CLI (`start`, `resume`, `retry`, `status`) exists.

**Spec:** implements §1, §3, §8, §10 and §12 step 5. Free-form queries would extend it; the spec defines tasks, gate replies and notifications only.

**Open questions**
- "Quaries": status commands only, or free-text questions answered by an LLM (which spends subscription tokens)? About the factory, or also about project code?
- One bot for all projects or one per project?
- Where does the bot run, given that the factory runs on the Mac?

## E4: More test types for factory projects

**Goal:** projects built by the factory get several types of tests.

**Features**
- Additional test types beyond the current ones.
- A defined stage and owner for each type.
- Their results feed the factory's gates and reports.

**Acceptance criteria**
- Each chosen test type is listed with when it runs, who writes it and its pass condition.
- A failure of each type blocks the task and produces a report.
- The Developer still sees no test source.
- One real task in the pilot passes with every chosen type.

**Depends on:** E2 advised; types that need services (for example a database) require it. **Status:** Partial. Target projects get pytest tests, mutation testing and acceptance tests. Hypothesis is used for the factory's own code, not required of target projects.

**Spec:** extends §5, §6 and §9. The report format in §9 and the 80% mutation gate assume pytest.

**Open questions**
- Which types: unit, integration, API, end-to-end, property-based, contract, load, security?
- Blocking or advisory? Do they use the Developer's and QA's attempt limits?
- Also for the factory's own code?

## E5: Several AI providers

**Goal:** the factory can run fully on an allowed AI provider without depending on Claude, through one agent interface and several implementations.

**Features**
- Adapters for Codex, Gemini through Antigravity CLI, DeepSeek through `dsh`, and local Ollama, alongside Claude.
- A separate Gemini API Free Tier adapter is the first cloud API integration for testing the factory on synthetic fixtures.
- Default provider supplied by the calling AI chat, with an explicit orchestrator override; the resolved configuration is saved with the factory run.
- A per-project allowlist of providers and service endpoints, checked before project context is sent.
- The same restrictions and reply format for every provider.
- On a provider limit or unavailability, saved state and a choice of allowed providers for continuing after the human's decision.

**Acceptance criteria**
- The factory can complete a task on an allowed alternative provider with no installed Claude client or Claude credentials.
- Provider selection and explicit overrides work without code changes; resuming a run keeps its saved configuration until the human explicitly changes it.
- Each provider passes the restriction self-test and the role evals before use. *Status 2026-12-10: only the Gemini API reviewer profile is qualified; no other provider has passed.*
- A full real task cycle passes on Codex; the other added adapters pass their own restriction self-tests and role evals. *Not done: there is no Codex adapter yet.*
- The Gemini API profile independently passes restriction self-tests and role evals on a synthetic project. It uses a verified Free Tier project without linked billing, pauses when its quota is exhausted or free access is uncertain, and never falls back to a paid model or project. *Partly done 2026-12-10: on `gemini-3.5-flash-lite` and a synthetic project, `make selftest PROVIDER=gemini CLIENT=api` passed (deterministic, no model calls) and `make evals PROVIDER=gemini CLIENT=api` passed both Reviewer cases live, so the profile is admitted ([log](plans/e5-plan.md)). Not verified: the absence of billing (the human's word only) and the pause on an exhausted quota.*
- Token use is logged per stage and provider.
- DeepSeek uses confirmed free quota by default. If payment is required, the factory saves state and offers another provider or separately approved paid continuation; paid use never starts implicitly.

**Depends on:** E2 (current restrictions are Claude CLI flags and would not carry over). **Status:** Partial. Shared groundwork and reviewer-only API clients (Anthropic Messages, OpenAI Chat, Gemini API) exist; only the Gemini API reviewer profile is qualified, live on a synthetic project. The CLI adapters for Codex, Antigravity, DeepSeek and Ollama are not implemented. It also takes over from E2 the per-role settings, the step 0 probes and the role self-test, which need token-spending model calls (free providers).

**Spec:** the human has approved bringing E5 into the current version. Before implementation, align §2 (currently v2), §8 (currently official `claude -p`), §7 (provider identity in approval counters), §9, §13 and ADR 0001 with the decisions below. The plan records these amendments; it does not mark the adapters or restrictions as implemented.

**Decided**
- The purpose is an alternative AI for places where Claude or another tool is not allowed by the company. A complete run must work on one allowed provider without Claude.
- Reuse one agent interface with multiple implementations. The first set adds Codex, Gemini via Antigravity CLI for an individual account, DeepSeek via its official `dsh` client, and local Ollama; Claude remains supported.
- Add one Gemini API Free Tier adapter in a separate priority group for live factory testing. Reuse the common agent interface and a controlled tool loop shared with the future Ollama integration. This path can be qualified before the other new adapters are implemented, after its common prerequisites and E2.
- Gemini API and Antigravity CLI are separate access modes of Gemini. The API profile uses a dedicated Google AI Studio project without linked billing and `GEMINI_API_KEY` from the environment. Confirm the account's actual free quota before real runs. Use synthetic fixtures because free-service content can be used to improve Google products.
- Each project explicitly allows its providers and service endpoints.
- The calling AI chat supplies the default provider. An explicit argument when invoking the orchestrator can override it. Preserve the resolved provider and model for an unfinished run; later configuration changes do not silently replace them.
- On a limit or outage, save state, notify the human and list allowed alternatives. The human chooses how to continue.
- Subscription CLI access is preferred. A direct paid API integration is outside this first implementation. DeepSeek through `dsh` uses confirmed free quota by default, with paid balance use possible only after a separate explicit human approval.
- API keys, when required for the approved access mode, come from the process environment. Native CLI sign-in remains with the CLI.
- Codex gets a full real task cycle for acceptance. Every other adapter still gets its own restriction self-test and role evals.
- Implement after E2, in the current version, with the corresponding specification changes.

**Open questions**
- No remaining product questions from the interview. Technical feasibility must be checked first, especially equivalent role restrictions, the local Ollama tool loop, caller metadata and a verifiable free-only mode in `dsh`. An unsupported restriction or unverified billing mode blocks the affected launch pending a human decision.

**Plan:** [e5-plan.md](plans/e5-plan.md), checklist [e5-todo.md](plans/e5-todo.md) (in Russian).

## E6: Factory memory and project memory

**Goal:** one global memory for the factory, and a separate memory for each project.

**Decided:** these are the two scopes.

**Features**
- Persistent storage for memories.
- Separate memory scopes (see open questions).
- Relevant memory is added to agent context.

**Acceptance criteria**
- A memory saved in one run is available in a later clean session.
- Memory of one project never appears in another project's context.
- Memory given to the Developer contains no test content.
- The human can read, edit and delete entries.

**Depends on:** none. **Status:** Not started. LangGraph saves thread state, which is not memory. The decisions and lessons journal of §8 is not part of the context the orchestrator builds.

**Spec:** extends §8 ("Контекст агента": decisions and lessons journal in the repository). §2 excludes a vector DB and RAG from v1. Interacts with §7 (does a memory change reset counters?) and §9.

**Open questions**
- What goes into global memory, and how is project content kept out of it?
- Where is each stored: factory repo, project repo, or a database?
- Who writes entries: agents, the orchestrator, or only the human?
- Plain files, SQLite, or an existing tool?

## E7: Git hooks for developed projects

**Goal:** git hooks managed by the factory run linters, tests and other checks in developed projects such as `notes-backend`.

**Features**
- Hooks that run lint and tests (and the other chosen checks).
- Installed by the factory into a target project.
- A failing check stops the git operation and is reported.

**Acceptance criteria**
- In a configured project, a commit or push with a lint error or failing test is rejected.
- Setup is repeatable on a fresh clone.
- Factory commits pass through the same checks, and a failure follows the retry rules.
- Agents cannot edit or bypass the hooks.

**Depends on:** E1 and E4 for the checks; E2 if hooks run project code. **Status:** Not started. There are no git hooks. `developer_guard.py` is a Claude Code tool hook, and the CI workflow here checks only this repository.

**Decided:** E2 covers running a project's existing hooks safely, in the container. E7 covers which hooks and checks the factory sets up.

**Spec:** extends §5, §8 and §9. `.git/` is read-only for agents and the Developer's workspace has none (§9). Hooks fired by the orchestrator's commit or push would run agent-written code on the host, against §9.

**Open questions**
- "Git hooks inside factory": hook files kept in the factory and installed into target repos, or also hooks for the factory repo?
- Which events (`pre-commit`, `pre-push`, other) and which checks ("etc")?
- The Developer's tests are hidden: may hook output reach agents?
- Also for human commits in those projects?

## E8: Self-hosted package proxy (Nexus)

**Goal:** libraries are downloaded only in saved, approved versions, through a self-hosted Sonatype Nexus-like proxy.

**Features**
- A self-hosted package repository.
- Only approved, pinned versions are served.
- Factory image builds and project installs use it.

**Acceptance criteria**
- Installing an approved version succeeds through the proxy.
- Installing an unapproved package or version fails.
- A factory build with no direct access to public registries succeeds.
- Adding a version requires an explicit human approval.

**Depends on:** E2. **Status:** Not started. `pyproject.toml` uses lower bounds (`>=`) and there is no lockfile.

**Spec:** extends §9 ("Запуск кода": dependencies are in the image; a new dependency and rebuild need approval). The human builds the image with `scripts/build_image.py`; a new dependency means a rebuild, which needs approval each time. The test container stays without network, so the proxy serves builds, not test runs.

**Open questions**
- Sonatype Nexus itself or a lighter proxy? Where does it run?
- Which ecosystems besides Python (npm, Docker images, others)?
- Does it also apply to the factory's own dependencies and to the human's installs?
- How are the initial approved versions and transitive dependencies chosen and updated?

## E9: Deny dependency installs and version changes

**Goal:** factory agents cannot run `pip install` or change files that set library versions.

**Features**
- Rules denying package installation by any agent.
- Rules denying edits to dependency and lock files.
- A dependency request goes to the human.

**Acceptance criteria**
- Every role's attempt to install a package is refused.
- Edits to every listed dependency file are refused for every role, including nested copies.
- A changed dependency file is also rejected by the orchestrator before commit.
- A dependency request reaches the human with name and reason.
- Tests and `make selftest` cover these denials.

**Depends on:** none. Code run by tests no longer has network (E2 container); E8 limits which versions exist. **Status:** Partial. CLI roles have no shell; settings deny editing root `pyproject.toml` and `setup.cfg`; the Developer's copy-back rejects those names; the Developer prompt forbids adding dependencies and a `dependency` reply escalates. `requirements*.txt`, lockfiles and other manifests are not covered.

**Spec:** extends §9 (protected paths list does not name dependency files). Consistent with §9 "Запуск кода" and factory rule 17 (a new dependency escalates).

**Open questions**
- Which files and ecosystems count as "files with versions of libraries" (also Dockerfiles, CI workflows)?
- `pyproject.toml` also holds tool config: block the whole file (as now for the root one) or only dependency sections?
- After approval, who changes the file: the human or the orchestrator?
- Only factory agents, or also agents building the factory?

## E10 — Hybrid retrieval for target-project repositories

A factory CLI agent uses a target project's diff or error log to find relevant source modules, README sections, ADRs and architecture rules, then produces an analysis with file, line and chunk references.

**Confirmed scope**
- The indexed repository is the project developed by the factory.
- Local SQLite holds FTS5/BM25 and vectors. Hybrid search combines exact identifiers and semantic similarity.
- Source chunks cover Python and Kotlin functions/classes. Documentation chunks follow Markdown sections.
- Embeddings use local Ollama with `nomic-embed-text:latest`. The embedding profile records the resolved model identity so an updated tag requires a new compatible index generation.
- Pure `domain/` contracts define `RetrieverPort`, `SearchQuery`, `RetrievedChunk` and `EmbeddingPort` independently of storage and provider SDKs.
- This is a separate epic. Its deliverables are repository retrieval and evidence-linked analysis; E6 continues to own memory across runs.

**Acceptance criteria**
- A diff and an error log each lead to relevant code and an ADR in a fixed acceptance repository, through hybrid retrieval and an analysis linked to the indexed snapshot.
- Search is scoped to the trusted target project, role and stage. Hidden tests, prohibited production code, secrets and inaccessible historical chunks cannot enter the role's retrieved context.
- The SQLite index survives reopening, updates consistently after repository changes and passes offline acceptance tests with deterministic embeddings. A selected real embedding provider is separately qualified before enabling semantic retrieval in factory runs.

E1 supplies import checks. Integration depends on E2/E5 role-visible workspaces and shared permission enforcement. Individual dependencies are identified in the plan.

RR-01..RR-14, RR-16 and RR-17 are merged; acceptance of RR-05g and RR-05b and the live RR-15 are open. The human requested this Track 3 epic on 2026-12-16. The planned exception in §2 and §8 covers target-project repository retrieval. Detailed scope and implementation choices are in [repository-retrieval-plan.md](plans/repository-retrieval-plan.md). Finite tasks and verification are in [repository-retrieval-todo.md](plans/repository-retrieval-todo.md).

**Before implementation**
- Python and Kotlin, Markdown documentation and local Ollama `nomic-embed-text:latest` are confirmed. RR-01 settles the Kotlin parser, public test seams, limits and remaining storage/integration proposals, including SQLite float BLOBs with cosine.
- Keep implementation, package/model installation, live calls, Git push and any permission expansion subject to the existing approval rules.

## E11 — Hybrid Search homework on top of E10

E10 already provides `RetrieverPort`, SQLite FTS5/BM25, vectors, RRF, structural chunking and the `reviewer/explain` stage. E11 adds only what the homework requires beyond that, as a separate epic.

**Scope**
- Contextual header `[Doc: … | Section: … | Component: …]` in its own column and in the embedded text; `chunk_id` and `content_sha` stay unchanged.
- Metadata pre-filtering by `doc_type` and `component` inside the SQL of both channels, before `LIMIT`.
- Named characterization tests for the RRF formula, FTS escaping and indexing idempotency.
- Grounded prompt: chunks in `<retrieved_chunk>` delimiters, treated as untrusted data.
- The explain reply is extended (not replaced) with `citations[{chunk_id, quote}]` and `insufficient_evidence`; the code verifies every `chunk_id`.
- Live log of a run on Ollama, shared with the E10 acceptance (RR-15).

**Acceptance criteria**
- Each of the seven homework Definition-of-Done items has a named test or command in the matrix of [hybrid-search-hw-plan.md](plans/hybrid-search-hw-plan.md).
- `make check` is green offline with deterministic embeddings.
- The live log is in `docs/plans/e11/live-log.md` and in the PR description.

**Dependencies:** the E10 code on `main`; HS-04 waits for RR-13b, HS-05 for HS-02, HS-04 and RR-13c, HS-06 for HS-05 and RR-15. One branch and one PR per task. Task cards: [plans/e11/](plans/e11/README.md), checklist: [hybrid-search-hw-todo.md](plans/hybrid-search-hw-todo.md). HS-00..HS-05 are merged; the live run HS-06 is open.

## E12 — AI Agents and MCP homework

A diagnostic CLI command investigates a test/CI error or a diff with Hybrid RAG, reads the found context, runs the existing container `make_tests` and stops before saving a Markdown patch proposal. Claude Code CLI plans each step as JSON; `application.AgentRunner` owns the loop and MCP dispatch.

**Scope**
- Pure agent contracts in `domain/agent.py`; `AgentRunner` in `application/` with `max_steps=50`, `max_total_tokens=300_000`, doom-loop detection and approval before destructive tools.
- Separate stdio MCP server on the official SDK: four tools, Resource `repo://architecture-rules`, annotations and Pydantic validation.
- Usage scheme: collect the terminal usage of every Claude call, save it at once to a numeric journal, recover from it after a failure. If full usage cannot be recovered, the investigation stops with `usage_unavailable`; no paid call is repeated to recount.

**Acceptance criteria**
- Every item of the homework 7 Definition of Done has a named test or a live proof in the matrix of [plan.md](plans/e12/plan.md).
- `make check` is green offline in the prepared non-root Docker container.
- MCP evidence and a real runner log are attached to the submission PR.

**Dependencies:** E10/E11 code on `main`. One branch and one PR per card (base: the integration branch `feature/agents-and-mcp`), in the order of [todo.md](plans/e12/todo.md); AM-21 opens the final PR `feature/agents-and-mcp` to `main`. The AM-00 docs PR targets `main`. Self-contained cards: [plans/e12/](plans/e12/README.md). Model calls, installs and pushes need separate approval.

**Status:** AM-00..AM-17 are merged into `feature/agents-and-mcp` and covered by offline tests; `diagnose` has no live run yet. Open: AM-18..AM-21 and the human acceptance. The open E10 (RR-15) and E11 (HS-06) live runs stay open. Known limits: [threat model](security/threat-model.md#остаточные-ограничения).
