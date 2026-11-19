# Implementation Plan: Shell-owned HUD layout so example overlays never collide with shell panels

**Feature Name:** `example-hud-overlay-layout`
**Plan Status:** 🟡 In progress — still open on 2026-11-09 (`example-hud-overlay-layout` is `[ ]` and marked `[needs human supervision]` in `.ignore/todo/todo.md`). Reopened 2026-10-07 by `followup-backlog-tick-correction` (tick re-derived `[ ]`: the Done-when "no text cut mid-glyph, snapshots reviewed" is unmet — `hud-overlay-rects-single-source` is still open and the snapshot review is 7/36; `example-panel-text-fitting` closed later 2026-10-07 — see the todo.md Result)
**Opened:** 2026-10-07. Residual from the audit remediation: text overlaps remain in E02 and E04 after the 2026-10-07 two-column panel layout.

**Target Files:**
- `include/nosp/render/example/HudLayout.hpp`, `src/render/example/HudLayout.cpp` (new, Raylib-free): the pure layout computation and the rectangle checks.
- `include/nosp/render/example/StepModel.hpp`: `IStepView::OnLayout(const HudLayout&)`.
- `src/render/example/ExampleShell.cpp`: compute the layout once per resize or TAB toggle, draw the shell bands from it, and pass it to the view.
- All 12 example views in `src/examples/<category>/*Example.cpp`, plus `src/render/example/FrameworkSelftestExample.cpp`: place overlays in layout slots instead of hardcoded pixels.
- `tests/render/test_hud_layout.cpp` (new): layout and collision checks.
- `tests/render/examples/test_*_overlay_layout.cpp`, or one parameterised test: the per-example overlay rectangles.
- `.ignore/benchmark_results/example_snapshots/**`: regenerated.

**Architectural References:**
- `.ignore/architectural_solution.md` §3.5 (Raylib rendering & submission pipeline).
- `plan_example_step_player_framework.md` §1.2 items 2–5 (panels and shell).

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07 from the regenerated snapshots and source)
`ExampleShell::DrawShellHud` (`ExampleShell.cpp:240-310`) reserves these regions, with every value computed inline:

| Region | Rect |
|---|---|
| pipeline strip | `{8, 6, W-16, 26}`; the function line is drawn just below it (≈ y 34–50) |
| status line | y 62, font 16 |
| red-invariant banner | y 84, font 16 |
| narration column | `{8, 106, colW, H-132}`, with `colW = clamp(0.26·W, 260, 440)` |
| invariant column | `{W-8-colW, 106, colW, 0.55·(H-132)}` |
| key hint | y `H-38` |
| snapshot footer | y `H-20` |

The example views do not know any of this. They draw overlays at hardcoded pixel positions, 65 `DrawText` calls across 12 view files. Observed collisions:

- **E02** (`FibonacciOrbitExample.cpp`):
  - the "unavailable: multi-distance-orbit-sampling" box `{12, 34, 330, 22}` with its text at (18, 38) is drawn on top of the shell's function line;
  - the level readout at `(W-470, 100)` runs under the invariant column, which starts at y 106 at x ≥ W-8-colW.

  Seen in `e02_fibonacci_orbit_step33.png`.
- **E04** (`CandidateSweepExample.cpp`):
  - the guard-rejection banner at (16, 108), font 18, sits under the narration column;
  - the "unavailable: split-family-registry" panel at the bottom left is covered by the narration column and the key hint.

  Seen in `candidate_sweep_step1377.png`.
- **All examples:** long narration and invariant detail lines are cut mid-glyph by the scissor rectangle ("bit-identica…"), so values are lost rather than wrapped or ellipsised.

Only E02 and E04 were inspected for collisions. The other 10 examples have not been checked; Stage 3 does that by measurement.

### 1.2 Scope
1. A pure `HudLayout` computed by the shell. It holds the reserved rectangles plus named **free slots** for the views: `sceneRect`, `topBand` (between the status line and the columns), `bottomCentre`, `bottomRight`, `rightBelowInvariants`.
2. `IStepView::OnLayout` delivers the layout. The views place every overlay inside a slot and **declare** their overlay rectangles through a pure per-view function, so a test can check them without a window.
3. A text-fitting helper that ellipsises a line to a width (`FitText`), and detail lines that wrap to a second line in the panels.
4. Collision tests across a resolution × panel-visibility grid.

### 1.3 Non-Goals
- Restyling the panels or changing their content.
- The n/a status (`invariant-not-applicable-status`).
- The legacy demos, which use no shell.

## 2. Architectural Principles & Golden Rules
1. **The shell owns the layout.** Views never use a literal screen coordinate for HUD text; only the 3D scene and slot-relative offsets are allowed.
2. **Testable without a GPU:** the layout and the overlay rectangles are pure functions of `(W, H, panelsHidden, model state)`.
3. **No information loss:** text that does not fit is ellipsised (with `…` visible) or wrapped, never cut mid-glyph.
4. **Zero per-frame allocation:** the layout is recomputed only on resize or TAB, and `FitText` writes into a caller-owned fixed buffer.
5. **Namespace:** `nosp::render::example`.

## 3. Already-Implemented / Baseline State
- Two-column layout, scissor clipping and TAB-to-hide in `ExampleShell.cpp:270-295`, added 2026-10-07.
- `IStepView` (`StepModel.hpp:114-140`) has `Draw`, `OnResize`, `OnSnapshot` and a GPU-release hook, but no layout channel.
- The snapshot set in `.ignore/benchmark_results/example_snapshots/`, 3 per example, regenerated on 2026-10-07.
- Raylib `MeasureText` needs the default font, which needs a window. A headless test therefore needs a calibrated width bound (Stage 1, Item 3).

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
**Stage 1, Item 1:** `HudLayout.hpp`
```cpp
namespace nosp::render::example {
struct Rect { float x = 0, y = 0, w = 0, h = 0; };
[[nodiscard]] bool Intersects(const Rect& a, const Rect& b) noexcept;   // open intervals: shared edges do not count
[[nodiscard]] bool Contains(const Rect& outer, const Rect& inner) noexcept;

struct HudLayout {
    float width = 0, height = 0; bool panelsHidden = false;
    // reserved by the shell
    Rect pipelineStrip, functionLine, statusLine, redBanner, narration, invariants, keyHint, footer;
    // free slots for the view
    Rect sceneRect, topBand, bottomCentre, bottomRight, rightBelowInvariants;
    [[nodiscard]] std::span<const Rect> Reserved() const noexcept;      // the 8 reserved rects
};
[[nodiscard]] HudLayout ComputeHudLayout(float width, float height, bool panelsHidden) noexcept;

struct NamedRect { std::string_view name; Rect rect; };
}
```
**Stage 1, Item 2:** `IStepView` additions.
```cpp
virtual void OnLayout(const HudLayout& layout) { (void)layout; }
/// Every HUD overlay this view would draw for the current model state, in screen pixels.
/// Pure: no Raylib call. The default (empty) is only valid for views that draw no HUD text.
virtual std::size_t OverlayRects(const IStepModel& model, const HudLayout& layout,
                                 std::span<NamedRect> out) const { (void)model; (void)layout; (void)out; return 0; }
```
**Stage 1, Item 3:** Text measurement bound. A calibration test labelled `smoke` opens a hidden 64×64 window, measures `MeasureText` of every printable ASCII character at font sizes 11–18, and writes the per-size maximum advance to `tests/render/data/default_font_advance.json`. `HudLayout.cpp` embeds these values as `constexpr` (`TextWidthUpperBound(text, size)`), and the calibration test fails if the font ever measures wider than the frozen bound.

**Stage 1, Item 4:** `FitText(std::string_view text, int fontSize, float maxWidth, std::span<char> out) -> std::string_view`, which ellipsises with `...` using the bound.

### Stage 2: Core Algorithm & Implementation
**Stage 2, Item 1:** `ComputeHudLayout` reproduces today's shell numbers exactly (see the table in §1.1), so there is no visual change for the shell itself. The free slots are derived from them:
- `topBand = {8, 106 - 22, W - 16, 20}`, valid only when no red banner is showing; otherwise the view draws nothing there;
- `sceneRect` = the area between the columns, from y 106 to `H - 44`;
- `bottomRight` = below the invariant column;
- `bottomCentre` = the bottom of `sceneRect`.

When `panelsHidden`, the columns collapse to zero width and `sceneRect` widens.

**Stage 2, Item 2:** `DrawShellHud` draws from the layout instead of inline numbers, and calls `view.OnLayout` on resize and TAB.

**Stage 2, Item 3: Migrate each view.** Every hardcoded HUD coordinate becomes slot-relative, and every overlay has an `OverlayRects` entry. First fixes:
- E02: the unavailable box moves to `topBand`, and the level readout to `bottomCentre`.
- E04: the guard banner moves to `topBand`, and the unavailable panel to `bottomCentre` above the cost curve, or into `rightBelowInvariants` if it fits.
- E04's cost curve keeps `bottomRight`.

**Stage 2, Item 4:** The narration and invariant panels ellipsise any line wider than the column and wrap invariant details to at most 2 lines. A row's height grows with its wrapped lines, and rows that overflow the column are counted as "+N more" instead of being clipped silently.

### Stage 3: Verification, Parity & Benchmarking
**Stage 3, Item 1: `test_hud_layout.cpp`.** Over W ∈ {960, 1280, 1600, 1920, 2560} × H ∈ {540, 720, 900, 1080, 1440} × panelsHidden ∈ {false, true}:
- all reserved rects lie inside the screen;
- reserved rects are pairwise non-intersecting, except where a rect is defined to sit inside another;
- every free slot lies inside the screen and does not intersect any reserved rect;
- at W=1280, H=720 with panels shown, the values equal today's literals (`colW = 332.8`, narration `{8, 106, 332.8, 588}`, …). This pins "no visual change for the shell".

**Stage 3, Item 2: Per-example overlay test.** For each of the 12 examples plus the self-test, take the model at levels × steps {0, mid, last} and the same resolution grid, and call `OverlayRects`. Assert that every overlay rect:
- lies inside `sceneRect ∪` free slots;
- intersects no reserved rect;
- does not intersect another overlay rect, unless both are declared as one group.

Text rects use `TextWidthUpperBound`.
- **Seeded regression:** E02's old box `{12, 34, 330, 22}` must fail the test against `functionLine`.

**Stage 3, Item 3: Width-bound calibration** (`smoke` label) passes.

**Stage 3, Item 4: Snapshot regeneration and review.** Regenerate all 3 × 12 snapshots and compare each PNG against its predecessor. Write `.ignore/benchmark_results/example_snapshots/LAYOUT_REVIEW.md` listing, per example:
- the overlays moved;
- any overlap still visible in the images;
- the command used.

The images are viewed for this review, not inferred from the code.

**Stage 3, Item 5: Regression.** All `verify_*`, `smoke_*` and `example_noalloc` tests pass, with 0 allocations over 300 frames including TAB toggles.

## 5. HTP Test Matrix
| Cat | Test | Exact assertion |
|---|---|---|
| U | `hud_layout` grid | 50 resolutions × 2 visibility states: no reserved/slot intersection, all inside the screen; the 1280×720 literals match |
| G | `example_overlay_layout` | 13 views × steps × resolutions: 0 overlay–reserved and 0 overlay–overlay intersections; the seeded old E02 box is caught |
| U | `FitText` | strings of 0, 1, exactly-fitting and 3× over-width; output ≤ maxWidth by the bound; `...` present iff truncated |
| V | font calibration (`smoke`) | the measured max advance ≤ the frozen bound at sizes 11–18 |
| D | snapshots | byte-identical across two runs after regeneration |
| N | `example_noalloc` | 0 allocations over 300 frames with TAB toggles |
| E | `LAYOUT_REVIEW.md` + regenerated snapshots |

## 6. Risks
1. **The text bound is conservative.** If it is too wide, slots may reject text that would fit. Measure the bound first, and pin it by calibration.
2. **Small resolutions** (960×540) may not have room for every overlay. In that case the view must drop the lowest-priority overlay and say so (`"+1 overlay hidden (window too small)"`); it must not overlap.
3. **Raylib draw order:** the shell HUD is drawn after the view. Keep that order, so that any overlap that slips past the test is at least visibly covered rather than covering shell text.

## 7. Verification Commands
```bash
export PATH="/c/msys64/ucrt64/bin:$PATH"
cmake --build build                                                   # exit 0
ctest --test-dir build -C Release -j 8                                # all pass
ctest --test-dir build -C Release -R "hud_layout|overlay_layout|font_calibration" --output-on-failure
grep -nE "DrawText\([^,]+, *[0-9]+ *, *[0-9]+" src/examples/*/*.cpp   # expect no literal screen coordinates
```

## 8. Definite Acceptance Criteria
- 0 overlay/reserved and 0 overlay/overlay intersections across the full grid, for all 13 views.
- No literal HUD screen coordinates remain in `src/examples/**`.
- No text is cut mid-glyph: it is ellipsised or wrapped instead.
- The regenerated snapshots show no overlap, as recorded in `LAYOUT_REVIEW.md`.
- All CTests are green.
