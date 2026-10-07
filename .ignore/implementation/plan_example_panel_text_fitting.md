# Implementation Plan: Narration and invariant panels never cut text mid-glyph

**Feature Name:** `example-panel-text-fitting`
**Plan Status:** 🟡 Planned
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
**Stage 1, Item 1:** `struct PanelLine { std::string_view text; Rect rect; };` plus pure `std::size_t LayoutNarrationLines(const NarrationSink&, Rect area, std::span<PanelLine>, std::span<char> scratch, std::size_t& hiddenOut)`. The invariants get the same, with wrapping.
**Stage 2, Item 1:** `Draw` uses the layout output only.
**Stage 2, Item 2:** Word-wrap helper `WrapText(text, size, maxWidth, maxLines, out)`, built on the bound.
**Stage 3, Item 1:** Tests over column widths {260, 332.8, 440} × font sizes {12, 13, 14}, using the real narration and invariant content of all 12 examples at 3 steps each (from the models, headless):
- every fitted line ≤ width by the bound;
- `...` present iff the line was shortened;
- wrapped details ≤ 2 lines + ellipsis;
- `hidden + shown == total`.

**Stage 3, Item 2:** Re-snapshot and view; the strings seen cut in §1.1 now end with `...` or wrap.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| U | fitting grid | 3 widths × 3 sizes × 12 examples × 3 steps: no line over width; ellipsis iff truncated |
| U | wrap | details ≤ 2 lines; the word boundary is respected |
| G | overflow | `+N more` with N == hidden rows |
| N | `example_noalloc` | 0 allocations over 300 frames |
| V | snapshots viewed | no mid-glyph cut in 36/36 |

## 6. Acceptance Criteria
- No panel text is cut mid-glyph at any tested width.
- Hidden rows are counted on screen.
- The `example-hud-overlay-layout` Done-when line about text is satisfied.
