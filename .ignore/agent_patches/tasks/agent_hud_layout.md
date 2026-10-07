# Directive: example-hud-overlay-layout

You are a senior C++20 / Raylib engineer. Repository: `C:\Users\silent\Github\NOSP-`
(Windows, PowerShell 5.1, MSYS2 UCRT64 g++ at `C:/msys64/ucrt64/bin/c++.exe`,
CMake generator Ninja).

## Your goal
Implement the plan `.ignore/implementation/plan_example_hud_overlay_layout.md` end
to end: a shell-owned pure `HudLayout` with named free slots, delivered to views
via `IStepView::OnLayout`, so no example overlay ever collides with a shell panel;
plus collision tests, text ellipsis/wrap, and snapshot regeneration.

## Important coordination note (read before starting)
Another agent (`agent_invariant_na`) has just finished editing
`src/render/example/ExampleShell.cpp` (tri-state `CheckResult`) and regenerating
`.ignore/benchmark_results/example_snapshots/` with a new `"status"` field. Build
ON TOP of those on-disk changes — do not revert them. Your snapshot regeneration
is the second pass, after their `"status"` field and your layout both exist.

## Read these first, in order
1. `.ignore/implementation/plan_example_hud_overlay_layout.md` — authoritative
   spec (region table §1.1, staged breakdown §4, HTP matrix §5, acceptance §8).
2. `.agents/AGENTS.md` and `.agents/execute_prompt.md` — repo rules. Do NOT run
   execute_prompt.md Step 4 check-off on files outside your ownership list.
3. `src/render/example/ExampleShell.cpp` (`DrawShellHud`), `include/nosp/render/
   example/StepModel.hpp` (`IStepView`), and one view e.g.
   `src/examples/camera_rig/FibonacciOrbitExample.cpp`.

## Hard constraints
- NEVER run a mutating git command. `git status` / `git diff` only.
- All comments, docs and test assertions in English.
- Production C++ only in `include/nosp/` and `src/`, namespace `nosp::render::example`.
- The layout and overlay rects are pure functions of `(W, H, panelsHidden, state)`
  — testable without a GPU. Zero per-frame allocation: recompute layout only on
  resize/TAB; `FitText` writes into a caller-owned buffer.
- Build ONLY in `build-j/`: `cmake -B build-j -S . -DNOSP_BUILD_BENCHMARKS=OFF`.
- Do not delegate, and do not edit files outside your ownership list.

## Exclusive file ownership (create/edit ONLY these)
- include/nosp/render/example/HudLayout.hpp + src/render/example/HudLayout.cpp (new)
- include/nosp/render/example/StepModel.hpp (add `IStepView::OnLayout` / `OverlayRects`)
- src/render/example/ExampleShell.cpp
- All 12 views: src/examples/*/*Example.cpp (plus src/render/example/
  FrameworkSelftestExample.cpp for its view, if it draws HUD text)
- tests/render/test_hud_layout.cpp (new) and tests/render/examples/
  test_*_overlay_layout.cpp (new, or one parameterised test)
- cmake/examples/10_example_framework.cmake or a new auto-included fragment
  `cmake/examples/25_hud_layout.cmake` (register HudLayout.cpp + your new tests)
- .ignore/benchmark_results/example_snapshots/** (regenerate)

Do NOT edit SceneDraw*, any *Demo.cpp, InvariantPanel.*, StepPlayer.cpp,
src/render/example/models/*, CMakeLists.txt, cmake/NospExamples.cmake, or scripts/*.

## What to implement (plan §4, in order)
- Stage 1: `Rect`/`Intersects`/`Contains`, `HudLayout` + `ComputeHudLayout`,
  `IStepView::OnLayout` + `OverlayRects`, the font-advance calibration JSON, and
  `FitText`.
- Stage 2: `ComputeHudLayout` reproduces today's shell numbers exactly; `DrawShellHud`
  draws from the layout and calls `OnLayout` on resize/TAB; migrate every hardcoded
  HUD coordinate in all 12 views to slots (E02 box → `topBand`, level readout →
  `bottomCentre`; E04 banner → `topBand`, unavailable panel → `bottomCentre` or
  `rightBelowInvariants`); ellipsise/wrap long lines.
- Stage 3: the resolution × visibility grid collision tests, per-example
  `OverlayRects` tests (seeded old E02 box must fail), font-bound calibration,
  snapshot regeneration + `LAYOUT_REVIEW.md`.

## Verification you must perform and report
1. `cmake -B build-j -S . -DNOSP_BUILD_BENCHMARKS=OFF` configures cleanly.
2. Your targets build with zero new warnings.
3. `ctest --test-dir build-j -R "hud_layout|overlay_layout|font_calibration" --output-on-failure` all pass.
4. `grep -nE "DrawText\([^,]+, *[0-9]+ *, *[0-9]+" src/examples/*/*.cpp` returns no output (no literal HUD coordinates).
5. Regenerated snapshots show no overlap; write `LAYOUT_REVIEW.md` (view the images).
6. `ctest --test-dir build-j -R "verify_|smoke_|example_noalloc" --output-on-failure` still green.

## Reporting
Finish with a summary beginning with `AGENT RESULT: agent_hud_layout`, then for
each verification step the command and observed result, plus the per-example list
of moved overlays. Name any blocker honestly with the exact error.
