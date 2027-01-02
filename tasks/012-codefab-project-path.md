# 012 — Resolve home-relative project input in the start wizard

- **Type** — Bug
- **Status** — Implemented, full verification pending
- **Blocked by** — none
- **Spec** — [Interactive CLI specification](../docs/interactive-cli-spec.md), start wizard project selection

## Bug details

- **Steps** — Launch `codefab` from `/Users/jafar/Documents/projects/Agents-Fabric-codefab`, enter `/start`, then answer `Documents/projects/notes-backend` at `Project (number or path)`.
- **Actual** — The summary shows `/Users/jafar/Documents/projects/Agents-Fabric-codefab/Documents/projects/notes-backend (unavailable)`.
- **Expected** — The wizard helps the user choose the existing project under their home directory and confirms the resolved path before launching.
- **Evidence** — `infrastructure/start_wizard.py` currently applies `os.path.expanduser` and then `Path.resolve`. Input without `~/` therefore resolves against the current working directory.
- **Immediate workaround** — Enter `~/Documents/projects/notes-backend` or `/Users/jafar/Documents/projects/notes-backend`.

## Proposed behavior

The user approved implementation of this resolution contract and the public console test boundaries when authorizing tasks 011–014. Absolute paths and explicit `~/` paths retain their current meaning. Existing working-directory-relative paths remain supported. If only the corresponding home-relative directory exists, offer its absolute path and require confirmation. If both candidates exist at different locations, show both and require a choice. If neither exists, explain the resolution and allow correction or cancellation. Saved project numbers keep their existing behavior.

## Acceptance criteria

- [ ] The reported input selects the existing home-relative project after explicit confirmation when the working-directory candidate is missing. The prompt and final summary show the selected absolute path.
- [ ] Absolute paths, `~/` paths, existing working-directory-relative paths and saved project numbers work. Two distinct existing candidates require a choice. Missing candidates allow correction or cancellation, and declining or interrupting selection creates no run.
- [ ] Path selection completes before project-policy loading. No agent call or run creation occurs before the wizard's existing final `Start (yes|no)` confirmation, and the existing launch validations still run.

## TDD and verification

1. **RED** — Extend `tests/test_codefab_start.py` using temporary home and working directories, fake ports and offline qualification records. Reproduce the exact `Documents/projects/notes-backend` input with only the home candidate present and assert explicit selection, the resolved summary and the chosen project passed to launch. Confirm failure on the current implementation.
2. **GREEN** — Implement the smallest path-selection change in `infrastructure/start_wizard.py`. Cover absolute, `~/`, working-directory-relative, distinct dual-candidate, same-location, missing-candidate and saved-number inputs. Assert no launch on decline, cancellation or before final confirmation.
3. **Refactor and verify** — Keep existing wizard tests passing. Run focused tests and `make check` in the project's Docker check environment, refresh generated context, update affected prose and run `make context-verify`. Record RED and GREEN results. A manual console check with fake ports verifies the prompts without spending model tokens.

## Likely files

- `infrastructure/start_wizard.py`
- `tests/test_codefab_start.py`
- Relevant path-input guidance in `docs/development.md`

Implementation belongs on the completed `feature/codefab-cli` baseline. This card records planned work.

## Implementation evidence

- Public seam agreed through the user's instruction to proceed with the reviewed tasks. Tests enter through `codefab_main` and the `/start` console harness with fake model and run ports.
- RED observed independently for the reported home-relative input, ambiguous relative input and missing-project correction. GREEN observed after each minimal behavior change.
- Regression coverage includes absolute, `~/`, working-directory-relative, same-location/symlink and saved-number inputs, declined/interrupted choices and separate final confirmation.
- Focused mutation run killed all 55 generated mutants in the two new path-selection helpers. A redundant guard was removed after confirming that the CLI has stored absolute project paths since the original orchestrator implementation.
- Changed helpers have cyclomatic complexity 5 and 8 and full line/branch coverage in the focused suite, yielding CRAP 5 and 8. Manual canonical-helper review found no duplicated implementation. A structural clone metric was not measured.
- Generated context refresh and verification passed. Full final-source `make check-container CHECK_IMAGE=agents-fabric-check:codefab` is running and must pass before merge.
