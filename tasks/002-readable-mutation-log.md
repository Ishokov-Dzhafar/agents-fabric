# 002: The log says how many mutants are left and which ones

- **Type:** Story
- **Blocked by:** none (it touches `infrastructure/logs.py` like [001-replay-escalated-thread](001-replay-escalated-thread.md): merge one, then rebase the other)
- **Spec:** [dark-factory-design.md](../docs/dark-factory-design.md)

## Behavior

When the mutation check fails, or the thread escalates after it, `logs/debug.log` shows the mutation result (how many mutants ran, were killed and are left, by kind), the threshold, the attempt, what QA did, and which mutants remain, so the human can see why `qa_mutation: 3 attempts exhausted` happened without opening the checkpoint.

## Edge cases

None of the spec's `EC-` items covers this; the cases below are in the acceptance criteria.

## Today

- `mutation score=0.69 survivors=4`: no total, no killed count, no kinds (`survived`, `no_tests`, crashed), no threshold, no attempt, and no mutant names.
- `agent_done role=qa stage=mutation tokens=955 violations=0`: no sign of whether QA wrote anything.
- `check_mutation_tests` logs `changed_paths paths=0` and then `result status=escalated`. The reason (`qa_mutation: 3 attempts exhausted`) is only in the saved state and in `status`; the log never says why the thread stopped.

## What each part must log

Only closed vocabulary, numbers and validated identifiers cross the log boundary (see "Decisions"). All names below are new fields or events in `infrastructure/logs.py`.

| Part | Must log |
|---|---|
| **Orchestrator, `mutation` node** (`LocalPorts._mutation`) | One `mutation` event per run: `ran`, `killed`, `survived`, `no_tests`, `crashed` (all counts), `score`, `threshold`, `attempt` (the QA attempt this score starts, 0 for the first run), `survivors` (count handed to QA). |
| **Orchestrator, survivors** | One `mutants` event per run with the remaining mutants: for each, its identifier and kind (`survived`, `no_tests`, `crashed`); at most 20, then `more=<n>`. Never the diff. |
| **QA** (`agent_start` / `agent_done`, stage `mutation`) | `attempt` on start; on done: `tokens`, `violations` as today, plus `wrote` (number of files changed by this attempt) and `survivors_seen` (how many mutants the report given to QA contained). This tells "QA got no mutants" from "QA saw them and wrote nothing". |
| **Orchestrator, `check_mutation_tests`** | The check outcome as a closed value: `ok`, `nothing_written`, `forbidden_paths`, with `paths` (count) and `attempt`. |
| **Orchestrator, escalation** (`escalate()`) | One `escalated` event: `stage` (existing enum), `reason` as a closed code (`attempts_exhausted`, `questions_limit`, `forbidden_files`, `no_task_ready`, `developer_dispute`, `developer_dependency`, `pr_closed`), `attempts`, and for `qa_mutation` the last `score` and `survivors`. The free-text reason stays out of the log. |
| **Orchestrator, failed git or gh command** (`infrastructure/process.py`, `process_failed`) | Today only `exit_code`. Add `tool` and `subcommand` (closed sets from the allowlist in `domain/guards.py`) and `cause`, a closed code chosen by `process.run` from the exit code and the text of stderr: `branch_exists`, `not_a_repository`, `dirty_tree`, `merge_conflict`, `auth_failed`, `no_remote`, `timeout`, `other`. The stderr text itself is never logged. |
| **PO, Developer, Reviewer** | Only `attempt` on their `agent_start` (shared code with QA). No other change. |

## Acceptance criteria

- After a run that escalates with `qa_mutation: 3 attempts exhausted`, `debug.log` shows, in order: each `mutation` event with counts and score, each `mutants` event, each QA `agent_done` with `wrote` and `survivors_seen`, each check outcome, and the `escalated` event with a `reason` code. Reading these lines alone, the human can tell whether the score moved between attempts and whether QA wrote anything.
- Test: a fake mutation run with 13 mutants (9 killed, 3 survived, 1 `no_tests`) logs `ran=13 killed=9 survived=3 no_tests=1 crashed=0 score=0.69 threshold=0.8`.
- Test: more than 20 remaining mutants log 20 identifiers and `more=<n>`.
- Test: a QA attempt that writes nothing logs `wrote=0` and the check outcome `nothing_written`, and a QA attempt given an empty report logs `survivors_seen=0`.
- Test: every escalation cause of the graph logs an `escalated` event whose `reason` is one of the codes above, and none logs free text.
- No mutant diff, source line, file path, command argument, request, comment or reply text reaches any log file. A regression test in `tests/test_log_security.py` feeds a mutant whose name, diff and path carry a planted secret string and checks that the string is in no log line.
- A mutant identifier that does not match the allowed pattern is dropped from the event, and the event still logs the counts.
- Test: a fake `git switch -c` that fails with exit 128 and stderr `fatal: a branch named 'x' already exists` logs `process_failed tool=git subcommand=switch exit_code=128 cause=branch_exists`. A failure with unknown stderr logs `cause=other`. A planted secret string in stderr appears in no log line.
- Reading only the last 30 lines of `debug.log` after an escalation, a programmer can name the stage, the cause code and the numbers (score, threshold, killed, left, attempt). A test checks that those lines exist and are in that order.
- `status` output and the checkpoint are unchanged.
- [docs/development.md](../docs/development.md) (Logs section) and [threat-model.md](../docs/security/threat-model.md) (LLM02 line) describe the new fields and say that mutant identifiers, but no diffs or paths, are logged.
- `make check` stays green with 100% line and branch coverage of `application/graph.py`, and `make mutation` stays at or above 80%.

## Decisions

- **Added later (the human, after thread `f18239a5` failed):** a failed `git switch -c` escaped as `exit_code=128` with no cause in the log. The failed-command row and its test above are not implemented by the first commit of this task.

- **Goal (the human):** a log a programmer can read. When something fails, the last lines of `debug.log` must name the stage, the cause and the numbers, without opening the checkpoint.
- Counts, thresholds and attempt numbers fit the existing closed vocabulary (`COUNTERS`) and need no policy change.
- **No diffs in any log** (the human's decision). Diffs contain source code, which the design keeps out of logs (LLM02).
- Mutant identifiers (mutmut names, such as `module.function__mutmut_3`) are logged only if they match a strict pattern (`[A-Za-z0-9_.]{1,120}`). This is the one new kind of value in the log, so the tests below pin it.
- At most 20 mutants per event, then `more=<n>` (default; the human did not object).
