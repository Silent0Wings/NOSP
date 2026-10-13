# Implementation Plan: One source of truth for overlay geometry (draw what the collision test checks)

**Feature Name:** `hud-overlay-rects-single-source`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Opened:** 2026-10-07 from audit `audits/audit_20261007-123036_...` **W1 + B1**.

**Target Files:**
- `include/nosp/render/example/OverlayLayout.hpp`: add text rects; possibly an `OverlayId` enum per view.
- All 12 views in `src/examples/<category>/*Example.cpp`: draw from the returned rects.
- `tests/render/examples/test_example_overlay_layout.cpp`: text-in-box checks and a draw/declare agreement check.

**Architectural References:** `plan_example_hud_overlay_layout.md` Golden Rule 2 (testable without a GPU) and Stage 1, Item 2 ("every HUD overlay this view would draw").

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07)
- **Parallel copy:** no view draws from its `*OverlayRects` output. Each of the 12 calls the function only inside `OverlayRects()` and recomputes the geometry in `Draw`.
- **Drift already exists:** the E02 tour inset is declared at an 8-px-inset scene, y + 84 within it (= raw + 92), height 236 and clamped (`OverlayLayout.hpp:85-110`). It is drawn at the raw `sceneRect`, y + 84, height 236.25 and unclamped (`FibonacciOrbitExample.cpp:200-215`).
- **Text not checked:** `TrainingReplayOverlayRects` declares the "unavailable" box, but its text is wider than the box. In `training_replay_step2.png` the red line runs under the invariant column (x ≥ 940) and its second line shows through the panel. `example_overlay_layout` passes (1049 checks).

### 1.2 Scope
1. Each view computes its overlay set **once** per frame via its `*OverlayRects` into a fixed `std::array<NamedRect, N>` member, and every `Draw*` positions its overlay from that array, looked up by name or index. No second computation remains.
2. Every text line drawn in an overlay is declared as its own text rect (`TextRect` with `TextWidthUpperBound`). The test asserts each text rect is contained in its parent box, or in a free slot when it is free-standing.
3. Fix the E09 overflow: `FitText` or wrap to the box width.
4. Add an agreement check: a lint/test that fails if a view's `Draw` uses a numeric layout literal (`sceneRect.x +`, `L.topBand`, …) instead of the declared rects. A regex over `src/examples/**`; an allowlist needs a justification.

### 1.3 Non-Goals
- Panel text fitting inside the shell columns (`example-panel-text-fitting`).

## 2. Golden Rules
- The rectangles the test checks are the rectangles that are drawn.
- Text extents are part of the geometry.
- Zero per-frame allocation (fixed arrays).

## 3. Baseline
- `HudLayout`, `OnLayout`, `OverlayRects` and `OverlayLayout.hpp` exist.
- `example_overlay_layout` passes; the E02 and E04 collisions are fixed (viewed).

## 4. Staged Implementation
**Stage 1, Item 1:** Per view, an `enum class <View>Overlay : std::uint8_t` indexing the declared rects, plus an `std::array<NamedRect, k<View>OverlayMax>` member filled in `Draw` (or in `OnLayout` plus per-step state).
**Stage 2, Item 1:** Migrate the 12 views, one per change. E09 and E02 come first (known drift and overflow).
**Stage 2, Item 2:** Text rects for every overlay label; `FitText` wherever the bound exceeds the box.
**Stage 3, Item 1:** The test adds containment checks for text in box over the full resolution × step grid.
- **Seeded regression:** the unfitted E09 text must fail.

**Stage 3, Item 2:** Agreement lint with a seeded violation.
**Stage 3, Item 3:** Re-snapshot and **view** all 36 PNGs; record the result per example in `LAYOUT_REVIEW.md`.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| G | agreement lint | no geometry literal in view `Draw` code; a seeded violation is caught |
| U | text containment | 13 views × steps × resolutions: every text rect is inside its box or slot |
| G | E09 seeded overflow | caught |
| V | snapshots viewed | 36/36 reviewed; 0 visible overlaps recorded |
| N | `example_noalloc` | 0 allocations |

## 6. Acceptance Criteria
- Each view's overlay geometry is computed in exactly one place.
- The test covers text extents.
- E09's overflow is gone, as seen in the regenerated snapshot.
- All CTests are green.
