# 015 — Render the official Codefab logo in Apple Terminal

- **Status** — Implemented, final verification and review recorded in the PR
- **User approval** — Cyan Unicode-pixel rendering for Apple Terminal through the existing public CLI/PTY test boundary

## Behavior

The startup banner shows the official CF cube and Codefab wordmark as cyan Unicode quadrant pixels. The image fits a 72-column, 12-row region and keeps the source logo's physical aspect ratio with standard terminal cells. Plain, monochrome, narrower and unencodable output uses the compact Codefab wordmark. Guidance retains the product name and `/help` and `/quit` commands.

## Provenance

The static mask comes from `docs/assets/codefab-logo-cyan.png`, SHA-256 `aaeed4aa14401c4a2406024113d7e83d714269f051cc84e3a358a23edec3c9776`.

The one-time native conversion command was

```sh
sips -s format bmp -z 24 144 docs/assets/codefab-logo-cyan.png --out /tmp/codefab-logo-144x24.bmp
```

The top-down 32-bit BMP alpha channel is thresholded at 128. Each two-by-two sample becomes one standard Unicode quadrant glyph, using top-left, top-right, bottom-left and bottom-right bits with weights 1, 2, 4 and 8. The lookup is ` ▘▝▀▖▌▞▛▗▚▐▜▄▙▟█`. Runtime uses the resulting static rows and the existing cyan style.

## TDD and verification

- A public installed-CLI regression failed on the old ASCII cube and passed on the official logo's reference silhouette.
- Public PTY observations cover independent cube and wordmark landmarks, the 72/71-column boundary, monochrome/plain output and an ASCII-encoded stream.
- Existing lifecycle, palette, resizing, input/history, completion-menu and cleanup checks remain part of verification.
- Focused tests, mutation results, context verification, full Docker checks and independent review are recorded in the PR before merge.
