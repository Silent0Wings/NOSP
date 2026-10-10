# Implementation Plan: Diagnose the ~18 ms Total Frame plateau

**Feature Name:** `frame-plateau-diagnosis`
**Plan Status:** 🟡 Planned
> [!NOTE]
> Source: solutions supplied by the user on 2026-10-07 and recorded in `.ignore/open_questions.md` (P3, A2, A3). Facts marked *verified* were checked in this repository; everything else is the received method, not yet measured.

**Target Files:** `src/spatial/NOSPNeuralIndexDemo.cpp` (new bench flags); `.ignore/benchmark_results/frame_plateau_diagnosis.md`.

**Architectural References:** `.ignore/architectural_solution.md` §3.4.

## 1. Problem & Scope
- At 10k, caps of 500 / 1,000 / 2,000 all give a Total Frame of 17.8–19.3 ms. The timed CPU phases sum to 3–4 ms and Present to under 1 ms, so about 14 ms is unattributed.
- **Verified 2026-10-07:** the display is **60 Hz** (16.7 ms per refresh), the demo uses `SetTargetFPS(0)` and never sets `FLAG_VSYNC_HINT`.
- **Received ranked hypotheses:**
  1. GPU work in untimed passes;
  2. DWM or vsync pacing on present;
  3. driver queue depth moving the wait into another call;
  4. untimed CPU draw calls.
- **Scope:** the five received tests, each a flag on the existing bench mode, plus one report.

## 2. Golden Rules
- **One variable per run:** each test changes a single factor against the same baseline command.
- **No conclusion without a recorded number:** every hypothesis is marked confirmed / rejected / inconclusive with the evidence row.

## 3. Baseline
- Bench mode and its phases exist.
- `gpu-timer-queries-demo` provides the per-pass GPU times.

## 4. Staged Implementation
**Stage 1, Item 1:** flags:
- `--swap-interval 0|1`, which calls `glfwSwapInterval` after `InitWindow`. **Verified:** raylib already requests 0 when `FLAG_VSYNC_HINT` is unset (`external/raylib/src/platforms/rcore_desktop_glfw.c:1740`), so `1` is the contrast run; the driver's own vsync override (Intel Graphics Command Center) is recorded, because it can force vsync regardless;
- `--fullscreen on`, which uses raylib `ToggleFullscreen` at the same 1280×720;
- `--phase-finish on`, which adds `glFinish` at the end of each CPU phase (a diagnostic build path, labelled);
- `--frame-histogram PATH`, which writes per-frame Total Frame values to a CSV;
- `--gpu-load N`, which draws a dummy full-screen quad N times into an off-screen target (GPU-frequency-scaling test).

**Stage 2, Item 1, the tests in order:**
1. GPU per-pass sum, from the timer queries; a sum of 14 ms or more confirms hypothesis 1.
2. `--phase-finish on`; phases summing to about 18 ms means the work was hidden behind the queue (hypothesis 3).
3. 500 instances with `--swap-interval 1` against the default (0), plus the driver override setting; if the default runs also cluster at 16.7 ms, something other than the app is pacing (hypothesis 2).
4. `--fullscreen on`, to rule the compositor in or out.
5. Histogram: clusters at 16.7 / 33.3 ms mean vsync or pacing; a smooth spread means GPU cost.
6. **1k frames (A3, absorbed):** 1k with `--gpu-load` 0 / 2 / 4 and GPU clocks logged. If 1k gets faster and steadier as the load rises, the cause is GPU frequency scaling. The screen-coverage hypothesis is ruled out by construction: instance scale is 0.5–1.5 regardless of count (`src/benchmark/SceneGenerator.cpp:84-85`), and 10k draws twice the bunnies.

**Stage 3, Item 1:** the report: a table of hypothesis → test → number → verdict.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| N | flags | bad values → exit 3 |
| D | pixels | each new flag except fullscreen leaves frame 40 byte-identical |
| E | report | 5 tests × 3 repeats; a verdict per hypothesis with numbers |

## 6. Acceptance Criteria
- The source of the 18 ms floor is identified with evidence, or narrowed to named remaining candidates with the measurement that would separate them.

## 7. Plan Review (2026-10-10, planning pass; no code changed)
- Depends on `gpu-timer-queries-demo` and must read the GPU frame period, not the per-pass sum.
- **Inference corrections:** a smooth histogram does not imply GPU cost (CPU-bound work is also smooth); the histogram discriminates pacing vs not pacing only, so log the CPU-phase sum per frame beside Total Frame and look for a constant gap ≈ 16.7 − CPU sum. Test 6 (frequency scaling) is invalid without an actual GPU clock reading; decide the clock source first and mark the hypothesis "inconclusive by construction" if none exists. `--gpu-load N` is synthetic work: diagnostic only, labelled, never a benchmark row. `ToggleFullscreen` may be borderless on Windows 11; log `IsWindowFullscreen()` and rely on the histogram.
- Sub-tasks live in `todo_benchmarking.md`.
