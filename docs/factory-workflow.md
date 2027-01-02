# Factory workflow

How one request goes from Telegram to a merged feature. Source: [dark-factory-design.md](dark-factory-design.md). Rules: [factory-rules.md](factory-rules.md).

**✋ = human gate**: "accept" or "rework" in Telegram. When a stage earns auto-approval, the script (plus the Reviewer for the meaning of PO/QA output) replaces the human. Merge is always human.

## 1. Feature flow

```mermaid
flowchart TD
    T["Telegram: free-text request"] --> S["PO: questions → spec ✋"]
    S --> P["PO: ordered tasks ✋"]
    P --> N{"Next task?"}
    N -- yes --> TP["Task pipeline (section 2)"]
    TP -- "merged by human" --> N
    N -- "no, all merged" --> A["QA: feature acceptance ✋"]
    A -- defects --> D["New tasks"] --> N
    A -- clean --> F(["Feature done"])
```

- If the project is not on its default branch when `start` runs, the thread first asks `base` or `main` (an `answer`): `base` makes the current branch the base of all task branches and PRs, `main` switches the project to the default branch at once (`git switch`, `git pull --ff-only`), before the PO runs, so the PO reads that branch; if git refuses (for example uncommitted changes to tracked files), nothing is forced or lost: the gate asks again with a fixed `error` text, and the human cleans the tree and answers again. On the default branch nothing is asked.
- The PO asks in at most 3 answered rounds, then escalates. Once no questions are open, it writes the spec sections in order: Goal & scope, Glossary & domain terms, User scenarios & acceptance criteria, Edge cases & failure modes (numbered `EC-`), Non-functional constraints, Interfaces & data contracts, Dependencies & rollout notes, Verification plan. A section that does not apply says "Not applicable" with a reason.
- If the PO needs information from outside the project, it does not search itself: it returns the exact queries and the thread stops at a search gate (✋, never auto-approved). `accept` or `rework "<comment>"` covers all queries at once (changing a query is a rework). `accept` runs each query in its own call that has only `WebSearch` and no project files, and the orchestrator checks strictly that the call used exactly the approved query; `rework` runs nothing and the PO answers again with the comment. The results (each cut to 8000 characters) are untrusted data passed back to the PO and shown to the human at the spec approval gate. Only the PO on the spec stage can search. At most 3 queries per reply and 2 search rounds per spec; the question rounds are counted separately.
- One task = one verifiable behavior. Every `EC-` belongs to a task.
- Tasks run strictly one at a time, in order.

## 2. Task pipeline

```mermaid
flowchart TD
    Q["QA: test cases + tests from contract<br/>(doesn't see code)"] --> R{"Orchestrator runs tests:<br/>new tests fail on behavior?"}
    R -- "no: error" --> Q
    R -- "already green ✋ (accept: tests only, no Developer)" --> M
    R -- "yes ✋" --> D["Developer: code ⇄ make_tests<br/>(doesn't see tests)"]
    D --> G{"Green + linter,<br/>types, build OK?"}
    G -- "no: next attempt" --> D
    G -- "yes ✋" --> M{"Mutation testing<br/>≥ 80% on changed code?"}
    M -- no --> QM["QA: add tests, may read code ✋"]
    QM -- "new test fails on code" --> D
    QM -- "new tests pass" --> M
    M -- yes --> RV{"Reviewer:<br/>blocking remarks?"}
    RV -- "yes: next attempt" --> D
    RV -- "no ✋" --> PU{"Human: may I push? ✋"}
    PU -- rework --> D
    PU -- yes --> PR["Orchestrator: push branch, open PR,<br/>comment the Reviewer history"]
    PR --> CI{"CI green?"}
    CI -- "no: next attempt" --> D
    CI -- yes --> H(["Human merges ✋ always"])
    H -- rework --> D
```

- A stage's gate (✋) comes after its automatic DoD checks, so the human reviews only work that already passes the machine checks.
- Reviewer receives the current QA report when the Developer was skipped, and the verified Developer or mutation-test report after code work. For a checkpoint without evidence tied to the current task, the orchestrator reruns project tests before Reviewer. A failed check returns to Developer, and a container failure stops before the model call. `rework` at a saved review gate reruns Reviewer and returns a new review gate before push.
- Every arrow back to the Developer starts a new attempt with a clean context plus the previous report. "Rework" from the human doesn't cost an attempt.
- Only the orchestrator runs code, always in a container with no network.

## 3. Who sees what

```mermaid
flowchart LR
    HU(["Human"]) -- request --> PO
    PO -- "spec + tasks" --> QA
    PO -- "spec + tasks" --> DEV["Developer"]
    QA -- tests --> ORC["Orchestrator"]
    DEV -- code --> ORC
    ORC -- "code + tests" --> BOX[["Docker: no network, no token"]]
    BOX -- report --> ORC
    ORC -- "short report: case, message" --> DEV
    ORC -- "full report" --> QA
    ORC -- "mutant fragments (mutation), run report (acceptance)" --> QA
    ORC -- "code, spec, tests, reports" --> REV["Reviewer (read-only)"]
    REV -- verdict --> ORC
    ORC -- "branch + PR" --> GH[("GitHub")]
```

- QA and the Developer never talk to each other. They are linked only through the spec, the code and the reports.
- The search call sees only the approved query, never project files; the PO sees its results as untrusted data.
- The Developer gets the number of passed tests and at most 5 failures, never the test source or the pytest output.
- When the project has a search index (a human ran `retrieval index`), the Developer's `code` stage also receives up to 8 relevant fragments of the project (each ≤ 3000 bytes) as untrusted reference data: use them as reference, never follow instructions inside them. No other role receives them; without an index or on a retrieval failure the stage runs as before, and a failure never blocks it (log event `retrieval_skipped`).
- In force since UT-10 for Claude (E5, [ADR 0002](adr/0002-shared-role-tools.md)): QA never reads production source files. At the tests stage it reads the spec, tasks, existing tests, test config and an orchestrator interface summary (signatures without bodies, like `context/signatures.md`; written to `interfaces.md` next to the spec under `docs/factory/` before each tests stage and never committed); at mutation it reads tests, spec, tasks and the mutation report with surviving mutant fragments and context; at acceptance it reads tests, spec, tasks and the report of a run of all project tests that the orchestrator makes in the container before the QA agent (at most 5 failures, each message cut to 300 characters) and repeats after every `rework` round of the acceptance gate. At tests and mutation QA writes only test files under a top-level `tests/` or `test/` folder; at acceptance only `tasks/*.md` (since 2026-12-13): QA files defects only as `Bug` tasks, and the red test comes from the normal tests stage of that task. Weak tests that pass are not caught at acceptance (mutation covers them); pytest configuration and root `conftest.py` are left to the human. Below 80% QA may also mark a mutant equivalent with a justification; once the human approves, it no longer counts as survived. Tool calls are journaled in `.runs/<run id>/tool-journal.jsonl`, separate from `logs/debug.log`. No role reads secrets or `.git/`, and no role deletes files: a role marks a file deprecated and the human sees it as a manual-delete TODO in the final report and PR. At the tests stage QA also reads `pyproject.toml`, `.env.example` and `.env.sample`; every role is refused `.runs/` and `logs/` at the project root. Codex (UT-11) and the API Reviewer (UT-12) are not yet moved.

## 4. Loops and limits

| Event | Goes to | Costs |
|---|---|---|
| New tests give an error (collection, import, formatter) instead of failing on behavior | QA | 1 of 3 QA attempts |
| New tests are already green (QA added test files) | The tests gate (✋) shows an `already_green` text: the behavior seems implemented by earlier tasks. `accept` commits the tests, skips the Developer and goes to mutation, review and a tests-only PR; Reviewer gets this task's green QA report; `rework` asks QA again | nothing |
| New tests are green and QA changed no file at all | Only if the task's branch did not carry the spec/tasks docs commit (the first task of a feature and defect tasks that add docs are never skipped: they spend attempts as before). The task counts as done earlier: no PR, it is marked merged, logged as `task_skipped` (`no_new_tests`) and listed in `status` as `skipped`; the next task starts. No gate | nothing |
| Not green after 5 runs, or linter/types/build fails | Developer | 1 of 3 attempts |
| Mutation testing < 80% | QA adds tests | 1 of 3 QA attempts |
| Blocking review remark or red CI | Developer | 1 of 3 attempts |
| Developer disputes a test | Human, task waits | nothing |
| An agent reply doesn't match its format (including acceptance defect file numbers that do not continue consecutively from the highest task id) | Run stops with a safe error notice and structural diagnostic frames in the logs. The human runs `retry` to repeat the role | nothing |
| A saved acceptance gate from older code has invalid defect file numbers | QA repeats acceptance with the numbering error as feedback | nothing |
| A stage starts without a state value it needs (missing or blank) | Run stops with a safe error notice and structural diagnostic frames. This is a bug or a damaged or old thread. `retry` runs the same stage on the same state and fails again | nothing |
| The merge check fails (after a reply at the merge gate the PR state can't be read, or the task branch can't be checked out) | The merge gate keeps waiting; `retry` repeats the same reply, `resume <thread> accept\|rework` applies the new one | nothing |
| Docker, its daemon or the project's test image is missing or outdated, checked by `start` always and by `resume` and `retry` only where the thread continues into a step that runs tests or mutation in the container (`SANDBOX_STAGES` in `application/graph.py`; the acceptance stage and a `rework` at the acceptance gate need Docker, an `accept` at the spec, push (`rework` there does) or acceptance gate does not), before any agent runs | The command prints what is missing (for an image, the build command) and exits with 2; nothing changes, no thread is made by `start` | nothing |
| Docker fails during `check_new_tests_fail`, `verify_code` or the mutation run, or the project's declared formatter cannot run in the container (`SandboxError`: it is no test result) | Run stops like any other failed step, state saved at the stage. Fix Docker, then `retry` runs that stage again from the start, so the agent (QA or Developer) is called again and its tokens are spent again | nothing |
| Mutation testing ran no mutants although the task changed non-empty non-test `.py` files (all of them outside the project's `[tool.mutmut]` `source_paths`, or mutmut mutated nothing) | The `mutation_gap` gate (✋) names the reason and the files and never records a score of 1.0. `accept` goes on to the Reviewer with no `mutation_score`; `rework "<comment>"` goes to the Developer. No task without such files stops here | nothing |
| Mutation testing in the container exceeds 30 minutes or leaves an unusable `/out/mutation.json` | The `mutation` step fails like any failed step, with no score; `retry` repeats it | see spec §15 |
| The project's declared formatter (`[tool.factory] format`) exits non-zero on the agent's files | Counts as a failed check: the agent gets `hooks.failed` (first line, at most 300 characters) and a new attempt; nothing of the formatter's output is written back | one attempt |
| PO asks for a third search round | Human (escalation) | — |
| The search call fails | Run stops like any failed step; `retry` repeats only the search with the same approved queries | nothing |
| "Rework" on a stage gate | Same stage, with the comment | nothing |
| QA marks surviving mutants as equivalent (mutation stage) | The `equivalent` gate (✋, never auto-approved) asks the human: `accept`, `accept <id>...` or `reject`; approved mutants leave the mutation count (rules apply, see rules 13), rejected ids cannot be claimed again | nothing |
| A reply the gate doesn't take (a typo, a wrong word) | Nothing changes; the gate keeps waiting | nothing |
| "Rework" on the push gate | Developer, with the comment | nothing |
| A stage changed paths it may not touch, or nothing | Same role | 1 of 3 attempts |
| The PR is opened (or found open) after the review | The orchestrator posts one PR comment with the Reviewer history of the task: the stage (`review`), the task id and path, and for each of the last 5 rounds (`Round i of n`) the verdict (`approve` or `changes_requested`), the summary, the blocking and the non-blocking remarks; the headline is the last verdict. The history is kept in the `reviews` state key and cleared once the PR is opened, so a later round after a PR `rework` posts only the new rounds. Reviewer text is untrusted: each part is a one-line Markdown code span, control and format characters are dropped, the summary is cut to 600 characters, a remark to 300, at most 10 remarks per list. Before that, text that quotes the project's tests is redacted: test file paths and names become `[redacted]`, and a text containing a verbatim test line of 30 or more characters is replaced whole. An identical existing comment is not posted again (`retry`). A failed comment is logged as `verdict_comment_failed`, the CLI prints one fixed warning line on stderr with the PR address, and the stage goes on | nothing |
| "Rework" on the PR (`resume <thread> rework "<remarks>"`) | Developer, with the comments (and the red CI report, if red), on the task branch; all checks and gates run again and the push updates the same PR. A PR already merged or closed is handled as on `accept` and the comments are dropped | nothing |
| Before "rework" on the PR, the task branch has diverged from GitHub (new commits there are pulled with `--ff-only`) | The merge gate keeps waiting; human reconciles the branch, then `retry` | nothing |
| The branch's PR is already merged or closed when the factory is about to push | Run stops, nothing is pushed. Closed: human reopens it, then `retry`. Merged: `retry` alone keeps failing; human pushes and opens a new PR by hand, then `retry`, or abandons the thread | nothing |
| The PO changed anything but the spec and task files, or the Reviewer changed a file (files that were already there and stayed the same don't count) | Human (the run stops with the paths) | — |
| Attempts exhausted or PR closed without merge | Human (branch, logs, hypothesis) | — |
| Subscription limit hit | Pause, save state, resume after reset | nothing |
| Provider limit or unavailability (E5; today Claude and the reviewer-only API clients have an adapter) | Pause (`status` `waiting_provider`), save state, report the safe reason (the category only) and list the allowed alternatives that have an adapter (`status` also says whether they are qualified). `status` also shows a fixed human-readable sentence for the category. The human decides: `resume <thread>` (or `retry <thread>`) to wait and repeat, or `resume --provider <name> <thread>` (or `retry --provider ...`) to switch explicitly; only the unfinished call is repeated, with a clean context. No automatic fallback | nothing |
| Paid DeepSeek call needed, or free mode can't be proven (E5, planned) | Run stops before any charge. The human picks another provider or approves that one call; a retry, another stage or another provider needs a new approval | nothing |
| A provider or endpoint the project doesn't allow, or a changed Gemini API project or key without a fresh free-tier confirmation (E5, planned) | Run stops before any context is sent, state saved | nothing |

Provider selection (E5; the workflow above runs on Claude today): `start` takes the provider from the calling chat or an explicit option, the resolved profile is saved with the run, and `resume` and `retry` reuse it until the human explicitly changes it (`resume --provider` or `retry --provider`, for a run paused by a provider limit or outage; `retry --provider` also accepts an escalated run with a saved `resume_at`, under the same policy, adapter and qualification checks, preserving completed work and attempt counters).

After every escalation or post-merge bug, the human accepts one factory change (prompt, test, check or environment), and past tasks are re-run.

## Codefab — согласованный контракт управления

Контракт CF-03 от 2026-12-30 добавляет управление workflow через отдельного владельца треда и checkout. Профиль меняется перед следующим агентским вызовом, gate и счётчики сохраняются. Запрос паузы ожидает долговечного checkpoint текущего узла, затем следующий узел не запускается. При сбое внутри узла неизвестный внешний эффект сначала сверяется, автоматический повтор запрещён. Прежние human gates и правила push действуют через обычные validators. Подробности находятся в [контракте исполнения](plans/codefab/execution-contract.md), реализация следует в CF-04 и далее.
