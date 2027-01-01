# 013 — Add concise guidance to start-wizard prompts

- **Type** — Story
- **Status** — Implemented, final verification recorded in the PR
- **Blocked by** — none
- **Related tasks** — [011 — Model-selection help](011-codefab-model-help.md), [012 — Project-path selection](012-codefab-project-path.md)

## Behavior

Every `/start` question briefly explains what the user should enter, with a useful example or the available choices. The guidance appears at the question where it is needed. Existing required answers, cancellation and launch confirmation retain their behavior.

## Proposed prompt wording

These examples are a wording proposal. Render provider, client, model and effort choices from the existing project policy and model metadata so the prompt stays accurate.

| Question | Short guidance |
|---|---|
| Project | `Project — saved number or repository path, e.g. ~/Documents/projects/notes-backend. Relative paths use the current directory` |
| Feature | `Feature — branch identifier using letters, digits, ., _, - or /, e.g. add-health-endpoint` |
| Request | `Request — describe the desired result, e.g. Add GET /health returning JSON with status ok` |
| Provider | `Provider — choose the model provider from <allowed providers>` |
| Client | `Client — choose how Codefab calls this provider from <supported clients>` |
| Model | `Model — qualified model from the list above, e.g. sonnet` |
| Effort | `Effort — choose the reasoning level from <supported levels>` |
| Start | `Start — launch the run shown above? Type yes to start. Any other answer cancels` |

Use the `sonnet` example only when supported by the selected provider/client and available qualification. The project guidance also accepts absolute paths. Align relative-path guidance with task 012 if its proposed resolution behavior is implemented first. Where no default is implemented, the wording asks for an explicit value. Where an existing default is actually applied, describe it accurately.

The feature example follows `domain.guards.check_ref`. Keep its existing validation authoritative, including the 100-character limit, alphanumeric first character and prohibited sequences/suffixes. Effort guidance appears only when the current wizard asks for effort. Preserve cancellation on an empty answer, Ctrl+C or EOF and the requirement for a fresh final `yes`.

## Acceptance criteria

- [ ] All eight existing question types give concise, actionable guidance with an example or supported choices. Project guidance distinguishes home, absolute and working-directory-relative paths, and Request describes the expected task goal. Prompt help uses at most two short lines per question, excluding existing choice lists and the final summary.
- [ ] Provider/client/model/effort wording matches the selected project's supported choices and qualification. Conditional effort questions and final confirmation remain accurate. Examples and wording introduce no new validation or assumed defaults.
- [ ] Existing selection, cancellation, summary and launch behavior passes its regression tests. No agent call or run creation occurs before the existing final confirmation, and the complete wizard can be exercised offline through the console entry point.

## TDD and verification

1. **RED** — Extend `tests/test_codefab_start.py` through the existing `/start` console test harness and fake input/ports. Assert guidance for Project, Feature, Request, Provider, Client, Model, conditional Effort and Start. Cover a qualified Claude profile, a profile with declared effort choices, project-policy-dependent choices and cancellation. Record failure against the current short prompts.
2. **GREEN** — Make the smallest prompt-text change in `infrastructure/start_wizard.py`, reusing existing policy and model-option data. Keep the prompt field names recognizable to existing callers and tests. Reuse existing fixtures and retain validation ownership and behavior.
3. **Refactor and verify** — Run focused tests and `make check` in the project's Docker check environment. Refresh generated context, update affected prose and run `make context-verify`. Record RED and GREEN results. Review a captured offline wizard transcript for brevity and confirm no real model calls were made.

## Likely files

- `infrastructure/start_wizard.py`
- `tests/test_codefab_start.py`
- Relevant wizard guidance in `docs/development.md`

Implementation belongs on the completed `feature/codefab-cli` baseline. This card records planned work.

## Implementation evidence

- The user approved the public console test seam when authorizing tasks 011–014. Tests enter through `codefab_main` and the existing `/start` harness using fake model/run ports.
- RED then GREEN verified task-input guidance and profile/final-confirmation guidance in separate slices. Review-driven regressions also reproduced the misleading API option and missing selected-provider/client context before those prompts were corrected.
- The focused wizard suite passes 54 tests. It covers policy-specific Claude choices, Codex effort guidance, no available CLI launcher, cancellation and retained final confirmation.
- Client guidance reuses the unchanged canonical provider metadata and explicitly labels API as Reviewer-only. Entering `api` retains its existing refusal behavior. The change adds no control-flow complexity.
- Final mutation, context, full Docker check and independent review evidence are recorded in the PR before merge.
