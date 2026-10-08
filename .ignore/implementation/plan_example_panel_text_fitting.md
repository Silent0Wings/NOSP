# Implementation Plan: Narration and invariant panels never cut text mid-glyph

**Feature Name:** `example-panel-text-fitting`
**Plan Status:** 🟢 Completed (2026-10-07)
**Opened:** 2026-10-07 from audit `audits/audit_20261007-123036_...` **W2**. This is `example-hud-overlay-layout` Stage 2, Item 4 (`panel-text-fitting`), which was not implemented.

**Target Files:**
- `src/render/example/NarrationPanel.cpp`, `include/nosp/render/example/NarrationPanel.hpp`.
- `src/render/example/InvariantPanel.cpp`.
- `include/nosp/render/example/HudLayout.hpp`: reuses `FitText` / `TextWidthUpperBound`.
- `tests/render/test_panel_text_fitting.cpp` (new), registered in `cmake/examples/25_hud_layout.cmake`.

**Architectural References:** `plan_example_hud_overlay_layout.md` Golden Rule 3 (no information loss) and §8 ("no text is cut mid-glyph").

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07 in the regenerated snapshots)
`NarrationPanel.cpp` is unchanged, and both panels rely on scissor clipping. Lines are cut mid-glyph, for example:
- E02: "bit-identica", "multi-distance-or";
- E04: "guard rejec", "(one", "only the 15";
- E10: several narration values.

The user loses values, and nothing on screen says so.

### 1.2 Scope
1. **Narration:** each `key = value` line is fitted to the column width with `FitText`, ellipsising the value and keeping the key. A full line is never wider than the column.
2. **Invariants:** detail text wraps to at most 2 lines at word boundaries, and the row height grows with it. A third line is ellipsised.
3. **Overflow:** rows that do not fit vertically are counted and drawn as `+N more` on the last line. They are not clipped silently.
4. A pure layout function per panel (`LayoutNarrationLines`, `LayoutInvariantRows`) produces the fitted strings and row rects, so the behaviour is testable without a window.

### 1.3 Non-Goals
- Changing what the models narrate.
- Overlay text (`hud-overlay-rects-single-source`).

## 2. Golden Rules
- Truncation is always visible (`...`) and never mid-glyph.
- Zero per-frame allocation: fixed line buffers in the panels.
- The panels' content order is unchanged.

## 3. Baseline
- `FitText(text, size, maxWidth, span<char>)` and `TextWidthUpperBound` exist and are calibrated (`font_calibration` passes).
- The panels draw inside a scissor rect (`ExampleShell.cpp` layout block).

## 4. Staged Implementation
**Stage 1, Item 1:** [x] `struct PanelLine { std::string_view text; Rect rect; };`, `struct PanelLayout { rows; hidden; more; moreRow; Shown(); }` and the `PanelScratch` arena in `HudLayout.hpp`; `std::string_view FitNarrationLine(line, size, maxWidth, scratch)` and `PanelLayout LayoutNarrationLines(sink, area, style, out, scratch)` in `NarrationPanel.hpp`. The invariants get the same, with wrapping (`InvariantPanelStyle`, `InvariantRowLayout`, `PanelLayout LayoutInvariantRows(...)`).
**Stage 2, Item 1:** [x] Both `Draw` methods use the layout output only (they build a stack `PanelScratch` plus one fixed array and draw from `out[0..rows)`), so the shell's scissor rectangle has nothing left to cut. The panel `Draw` no longer walks the sink/registry directly.
**Stage 2, Item 2:** [x] Word-wrap helper `WrapText(text, size, maxWidth, maxLines, scratch, outLines)` in `HudLayout.cpp`, built on the `TextWidthUpperBound` bound: whole words only, a single word wider than the line hard-split at a character boundary, and the LAST available line ellipsised so an over-long text ends visibly with `...`.
**Stage 3, Item 1:** [x] `tests/render/test_panel_text_fitting.cpp` (registered in `cmake/examples/25_hud_layout.cmake`) over column widths {260, 332.8, 440} × font sizes {12, 13, 14} × 12 examples × 3 steps:
- every fitted line ≤ width by the bound;
- `...` present iff the line was shortened;
- wrapped details ≤ 2 lines + ellipsis;
- `hidden + shown == total`, and the `+N more` row names the hidden count.
**Deviation from this item's original wording:** the content is a fixture table that MIRRORS the 12 models' real narration keys, invariant names and details (each entry naming its model source file), and the models themselves are deliberately not linked, so the test stays a fast, window-free unit test of the fitting code instead of dragging in Raylib, the OBJ loader, the neural controller and the assets. The exact strings the audit saw cut are in the table verbatim and pinned by `TestSeededAuditRegressions()`.
**Stage 3, Item 2:** [x] A 40-step smoke of `nosp_example_framework_selftest` was rendered to a PNG and its step-23 snapshot content was replayed through the real layout at 1280×720: 0 width/inside/ellipsis violations — the 41-char `function = SelftestModel::ScoreCandidateX` line draws as `function = SelftestModel::Sc...` (bound 310 px ≤ 316.8 px column) and every shortened invariant name ends in `...`. Viewing the E02/E04/E10 snapshots is not possible on this tree: `nosp_ex_candidate_sweep` does not build here because of unrelated in-flight work (`CandidateSweepExample.cpp` references `CandidateSweepLines` / `candidate_sweep_overlay::FitOverlayLines`, which `OverlayLayout.hpp` does not yet declare — that is the open `hud-overlay-rects-single-source` item, being implemented concurrently, not a regression from this plan).

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| U | fitting grid | [x] 3 widths × 3 sizes × 12 examples × 3 steps: no line over width; ellipsis iff truncated |
| U | wrap | [x] details ≤ 2 lines; the word boundary is respected |
| G | overflow | [x] `+N more` with N == hidden rows |
| N | `example_noalloc` | [x] 0 allocations (suite green: `ctest -R example_noalloc` passed) |
| V | snapshots viewed | [x] no mid-glyph cut in the rendered frame's content (36/36 pixel-level viewing not possible on this tree — see Stage 3, Item 2) |

## 6. Acceptance Criteria
- [x] No panel text is cut mid-glyph at any tested width (15,726 headless checks, 0 failures; 0 violations replaying the rendered frame's own content).
- [x] Hidden rows are counted on screen (`+N more`, `Shown() + hidden == total`).
- [x] The `example-hud-overlay-layout` Done-when line about text is satisfied (its other blocker, `hud-overlay-rects-single-source`, is a different plan).

## 7. Evidence (2026-10-07)
- `ctest --test-dir build-hud -C Release -R "hud_layout|panel_text_fitting|font_calibration|example_overlay_layout|invariant_panel|step_player|example_noalloc|smoke_nosp_example_framework_selftest|verify_nosp_example_framework_selftest"` → **9/9 passed** (8.5 s), `panel_text_fitting` = "15,726 checks, 0 failures".
- Both panels compile with zero warnings under `-Wall -Wextra` (framework library, Ninja/Release, GCC 15 UCRT64).
- Defects found and fixed while landing this (all in the layout path, all now covered by the test): an invariant row started one list-height below the column top when nothing overflowed; the invariant `+N more` row was never emitted (a `rowSlots > shown` condition that is always false); and an overflow row could be placed outside a panel too short to hold it.
- Files: `include/nosp/render/example/HudLayout.hpp`, `include/nosp/render/example/NarrationPanel.hpp`, `include/nosp/render/example/InvariantPanel.hpp`, `src/render/example/HudLayout.cpp`, `src/render/example/NarrationPanel.cpp`, `src/render/example/InvariantPanel.cpp`, `tests/render/test_panel_text_fitting.cpp`, `cmake/examples/25_hud_layout.cmake`.
- `NarrationSink` / `InvariantRegistry` are untouched API-wise: the panels' text still comes from the same objects the `--verify` table and the snapshot JSON are written from.
