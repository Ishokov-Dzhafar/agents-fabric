# 014 — Brand the interactive terminal

- **Type** — Story
- **Status** — Implemented, final verification recorded in the PR
- **Blocked by** — none
- **Spec** — [Interactive CLI specification](../docs/interactive-cli-spec.md)

## Behavior

Opening `codefab` shows a compact Codefab logo and a consistent background across the visible interactive viewport. The session remains readable while entering commands, answering wizard questions and receiving run updates.

## Proposed design

Use the existing [cyan Code Cube logo](../docs/assets/codefab-logo-cyan.svg) as the reference for a compact terminal-compatible CF cube with the Codefab wordmark. Provide a readable ASCII rendering for limited character support and a compact wordmark for narrow terminals. Show the logo once at startup alongside the existing `/help` and `/quit` guidance.

The user approved this palette when authorizing implementation of tasks 011–014.

| Role | Color |
|---|---|
| Background | Dark slate `#161B22` |
| Main text | Soft white `#E6EDF3` |
| Secondary text | Gray `#9DA7B3` |
| Logo and accent | Existing cyan `#06B6D4` |

Use a minimum text contrast ratio of 4.5:1 as a readability benchmark, following [W3C contrast guidance](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html). Evaluate the chosen colors together. The palette is a design recommendation without a claim that one background is best for every programmer.

Before implementation, check terminal-emulator support and restoration behavior to choose the smallest compatible rendering mechanism. The intended background covers the visible Codefab viewport, including command output and wizard prompts. Confirm any reduced background scope with the user. Keep transcript scrolling usable and restore the prior terminal appearance when the session ends. Terminal configuration belongs to the user and remains outside this task's application changes.

## Approved test seams

The user approved these public test seams when authorizing implementation of the reviewed tasks. Tests enter through the installed CLI and `codefab_main` with real PTY I/O.

1. Launch the public `codefab` entry point in a controlled PTY. Observe the startup logo, rendered viewport, `/help`, wizard prompts and updates through terminal-visible output.
2. Resize the PTY and exit through `/quit`, EOF and a controlled failure. Observe readable rendering, preserved command behavior and terminal restoration at the same boundary.
3. Run `codefab --help` and the existing non-interactive entry paths with captured streams. Observe their documented text, exit codes and machine-readable output where applicable.

Use fake model/run ports behind the public interface so the checks stay offline. Assert visible outcomes using independently specified expectations. Keep internal styling objects and private rendering functions outside the test assertions.

## Acceptance criteria

- [ ] A supported interactive terminal shows the agreed compact logo once at startup and the agreed palette across the visible Codefab viewport. Narrow-terminal rendering and resizing remain readable. Normal text meets the agreed contrast benchmark.
- [ ] Input, wizard answers, background run updates, scrolling and current cancellation behavior remain usable. `/quit`, EOF and error cleanup restore terminal appearance. Existing color-capability handling is respected, with plain readable output for `NO_COLOR`, `TERM=dumb` and unsupported color capabilities.
- [ ] Help and non-interactive automation preserve their existing output and exit behavior. The implementation uses the existing declared terminal dependencies and keeps application styling confined to the Codefab session.

## TDD and verification

1. Use the user-approved design and public terminal seams for each RED → GREEN slice.
2. **RED → GREEN** — Add one failing public-entry startup-logo test, observe the intended failure, then implement the smallest passing slice.
3. **RED → GREEN** — Add one failing viewport-background test at the agreed PTY boundary, observe failure, then implement the smallest passing slice. Repeat one behavior at a time for resize, plain-output fallback and restoration.
4. **Refactor and verify** — Review each green slice for unnecessary state or branches before the next cycle. Run focused tests and `make check` in the project's Docker check environment. Refresh generated context, update affected prose and run `make context-verify`. Record RED and GREEN results and inspect a terminal transcript or screen capture. No real model calls are needed.

## Likely files

- `infrastructure/interactive.py`
- Existing public-entry and terminal tests under `tests/`
- Relevant terminal behavior guidance in `docs/development.md`

Implementation belongs on the completed `feature/codefab-cli` baseline. This card records planned work.

## Implementation evidence

- Startup shows an ASCII CF cube and wordmark, with a compact wordmark below 24 columns. Completion menus share the palette, including metadata and scrollbars. Selected rows use dark text on cyan with reverse video explicitly disabled.
- Session-local SGR attributes preserve the emulator's default palette. Previous visible rows, including content below the cursor and the final row, move into scrollback before fill. Actual size changes preserve the viewport in scrollback and redraw the input. Unchanged-size edits do not repeatedly scroll the viewport.
- Canonical toolkit dumb/unknown types use plain output. `NO_COLOR`, including an empty value, and explicit one-bit depth retain normal VT editing/history without theme colors or fill. Other ANSI types retain their existing toolkit output without the theme.
- RED → GREEN reproduced missing startup branding, missing viewport styling, dropped prior footer/bottom rows, monochrome and unsupported-ANSI editing degradation, narrow plain-terminal branding and completion-menu palette mismatches.
- Independent terminal-cell observations verify the palette, effective reverse-video colors, cursor state, preserved transcript and default-color restoration on quit, EOF and a controlled terminal-output error. Public PTY tests also verify mid-line editing, history and input retention after resize.
- All 56 generated new-module mutants were killed, with zero survivors or timeouts. The installed mutation tool skips contextmanager generators, so additional representative session-guard and cleanup fault injections are recorded separately in the PR.
- Final focused/full Docker checks, coverage, complexity, context verification and independent review results are recorded in the PR before merge.
