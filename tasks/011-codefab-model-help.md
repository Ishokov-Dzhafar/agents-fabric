# 011 — Explain model selection in console help

- **Type** — Story
- **Status** — Implemented, final verification recorded in the PR
- **Blocked by** — none
- **Spec** — [Interactive CLI specification](../docs/interactive-cli-spec.md), console help and start wizard

## Behavior

`/help` explains how to choose a provider, client and model through `/start`, with the example `claude`, `claude`, `sonnet`. Users can discover this workflow from the console.

## Acceptance criteria

- [ ] `/help` describes the wizard's provider, client and model questions and includes the Claude example. It explains that `/start` selects the model interactively and ignores `FACTORY_MODEL`.
- [ ] Help explains that a selected model requires successful qualification, and shows `/threads`, `/status <row>`, `/model <model>` for changing an existing run. A change during an active agent call applies to the next call.
- [ ] Help remains consistent with the implemented wizard and model-selection rules, including Claude effort availability, and retains the existing command list.

## TDD and verification

1. Add a failing offline test exercising `/help` through the console's normal entry point and asserting the required instructions and example.
2. Make the smallest help-text change that passes the test. Reuse the existing console test fixtures and fake ports.
3. Run the focused tests and `make check` in the project's Docker check environment. Refresh generated context, update affected prose and run `make context-verify` after implementation. Record the RED and GREEN results.

## Likely files

- `infrastructure/interactive.py`
- Existing console help tests under `tests/`, with a focused regression test if needed

Implementation belongs on the completed `feature/codefab-cli` baseline. This card records planned work.

## Implementation evidence

- The user approved the public console test seam when authorizing implementation of tasks 011–014.
- RED reproduced missing guidance through `codefab_main` with controlled prompt input. The existing command list was visible while the new provider/client/model explanation was absent.
- GREEN adds the minimal six-line explanation and retains the existing command list. The regression enters `/help` through the console entry point and checks the visible guidance.
- Focused tests, final Docker verification and independent review results are recorded in this task's PR before merge.
