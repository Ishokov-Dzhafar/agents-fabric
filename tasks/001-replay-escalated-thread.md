# 001: Replay an escalated thread from the stage that failed

- **Type:** Story
- **Blocked by:** none
- **Spec:** [dark-factory-design.md](../docs/dark-factory-design.md)

## Behavior

After the human fixes the factory (a prompt, a check or the code), an escalated thread can be run again from the stage where it stopped, with its saved state and its merged tasks, instead of starting the whole feature again.

## Edge cases

None of the spec's `EC-` items covers this; the cases below are in the acceptance criteria.

## Acceptance criteria

- `python -m orchestrator retry <thread>` (no new command) takes a thread with `status: escalated` and continues it at the stage named by the escalation `reason`, for example `qa_mutation` for `qa_mutation: 3 attempts exhausted`.
- The attempt counter of that stage starts again from 0. Counters of other stages, the current task, merged tasks, answers to PO questions and the branch stay as saved.
- The report of the failed stage is rebuilt, not copied from the failed attempt: a replayed `qa_mutation` runs the mutation check again and gives QA the new `mutation_score` and `survivors`.
- The thread runs with the code and prompts of the factory at replay time, not the ones at the time of the failure.
- A thread that is not escalated (running, waiting at a gate or done) is refused with a message and nothing changes. A thread of an unknown id prints `thread <id>: not found` and exits 2, as `status` does.
- Every escalation of the graph can be continued: each `escalate(...)` records the node to continue at, so the list is complete by construction and a new escalation cannot be added without it. This covers exhausted attempts (any stage), PO questions over the limit, PO or Reviewer changing forbidden files, no task ready, a Developer dispute or dependency, and a PR closed without merge. A test fails if an escalation lacks the node.
- Continuing at a node the human has not fixed the cause for escalates again; it never loops without the attempt limit.
- The replay asks for no extra approval: it is the same `retry` the human already runs, and the reset counter gives the stage its three attempts again.
- The replay is written to the logs as one event with the stage name and no free text. Requests, comments and answers stay out of the logs.
- Every new graph branch is covered by tests; `make check` keeps 100% line and branch coverage of `application/graph.py`, and `make mutation` stays at or above 80%.

## Decisions

- Extend `retry`; there is no `replay` command. Today `retry` repeats an unfinished step after an error, while an escalated thread has ended at `END`.
- No extra human approval for the replay; the three attempts of the stage are the limit.
- Any stage can be continued, not only `qa_mutation` (decision of the human).
- Tests sit at two seams, through fake ports: the CLI (`main([...], ports=fake)`) and the graph run.
