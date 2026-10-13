# Implementation Plan: E12 backend table, bars that do not paint over their numbers

**Feature Name:** `e12-backend-table-column-layout`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Opened:** 2026-10-07 from audit `audits/audit_20261007-123036_...` **B4**.

**Target Files:**
- `src/examples/benchmark/CompareBackendsExample.cpp:168-189`.
- `include/nosp/render/example/OverlayLayout.hpp` (`CompareBackendsOverlayRects`).
- `tests/render/examples/test_example_overlay_layout.cpp`.

**Architectural References:** `plan_example_hud_overlay_layout.md` Golden Rule 3; `plan_hud_overlay_rects_single_source.md` (text rects).

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07, `compare_backends_step25.png`; introduced in this change set, absent at HEAD)
- Each row is one formatted text line (`:179`).
- The memory bar is drawn at `left + 200` (`:184`) and the latency bar at `left + 300` (`:189`), both fixed offsets.
- The "mismatches" digits fall inside the first bar's span, so the `0`s are painted over.

### 1.2 Scope
1. Draw the table as columns: per column, compute an x position and width from `TextWidthUpperBound` of the header and the widest cell. Draw each cell separately, with the bars in their own columns after the numeric ones.
2. Declare every cell and bar rect in `CompareBackendsOverlayRects`; the test asserts no cell intersects another cell or bar.

### 1.3 Non-Goals
- The table's content.

## 2. Golden Rules
- No overlay element overlaps another within the same overlay.
- Columns are derived from text width, not literals.

## 3. Baseline
- `verify_nosp_ex_compare_backends` green (60 steps / 600 checks).
- The overlay test checks only the outer table rect.

## 4. Staged Implementation
**Stage 1, Item 1:** `struct TableColumn { std::string_view header; float x, w; };`, computed once per layout.
**Stage 2, Item 1:** Per-cell drawing; bars placed in the "memory" and "mean query" columns.
**Stage 3, Item 1:** Intra-overlay test: cells and bars are pairwise non-intersecting at 5 widths × 4 backends × 3 steps.
- **Seeded regression:** the old `left + 200` bar must fail.

**Stage 3, Item 2:** Re-snapshot E12 and view it; the digits are readable.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| U | intra-overlay | 0 cell/bar intersections over the grid |
| G | seeded old layout | caught |
| V | snapshot viewed | digits visible |
| I | `verify_nosp_ex_compare_backends` | unchanged counts |

## 6. Acceptance Criteria
- No bar covers a number at any tested width.
- The test covers cells.
- E12 verify is unchanged.
