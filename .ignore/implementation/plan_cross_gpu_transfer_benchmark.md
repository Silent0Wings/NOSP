# Implementation Plan: Do the results transfer to other GPUs?

**Feature Name:** `cross-gpu-transfer-benchmark`
**Plan Status:** 🟡 Planned
> [!NOTE]
> Source: solutions supplied by the user on 2026-10-07 and recorded in `.ignore/open_questions.md` (A7). Facts marked *verified* were checked in this repository; everything else is the received method, not yet measured.

**Target Files:** `tools/bench/run_cross_gpu.ps1` (runner + metadata capture); `src/spatial/NOSPNeuralIndexDemo.cpp` (1 % / 0.1 % low frame-time statistics); `.ignore/benchmark_results/cross_gpu/<machine>.md`.

## 1. Problem & Scope
- Every number so far comes from one laptop iGPU (Intel Core Ultra 7 155U, driver 32.0.101.6881, 60 Hz 2880×1800).
- **Received procedure:**
  - run the identical executable, scene, resolution, window mode, vsync state and timing method on at least one discrete GPU (NVIDIA or AMD);
  - control the power mode, thermal warm-up and background load, and record the driver;
  - 5 measured passes;
  - report mean, median, 1 % / 0.1 % low, SD or CV, clocks, temperature and utilisation;
  - compare rankings, not ratios.
- **Gap in the current method:** 3 passes, no 1 % lows, no clocks.

## 2. Golden Rules
- Never present an Intel-normalised ratio as hardware-independent.
- A comparison holds only across identical settings; any difference in driver or settings is recorded and flagged.

## 3. Baseline
- The bench mode prints mean / p50 / p95 / max per phase.
- GPU per-pass times come from `gpu-timer-queries-demo`.

## 4. Staged Implementation
**Stage 1, Item 1:** the demo report adds 1 % low and 0.1 % low for Total Frame (the mean of the worst 1 % / 0.1 % frames; 0.1 % only when there are ≥ 1,000 frames) and the coefficient of variation.

**Stage 1, Item 2:** `run_cross_gpu.ps1`:
- captures CPU, GPU, driver, OS build, power plan, AC/battery state and display mode (`Get-CimInstance`, `powercfg`);
- runs a 30 s warm-up, then 5 passes per configuration;
- writes `<machine>.md` with the metadata and per-pass tables.

**Stage 2, Item 1:** the baseline machine (this laptop) on AC, in a fixed power mode.

**Stage 2, Item 2:** at least one discrete-GPU machine (user-provided).

**Stage 3, Item 1:** a comparison note: the ranking of configurations per machine, whether the qualitative conclusions hold, and the deviations.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| U | low-percentile stats | the 1 % low on a synthetic series equals the hand-computed value |
| E | per-machine report | metadata complete; 5 passes; mean / median / 1 % low / CV |
| G | comparison | only rankings and qualitative conclusions are compared; no cross-machine ratios claimed |

## 6. Acceptance Criteria
- At least two GPUs measured with the identical procedure, and a statement of which conclusions hold on both.

**Dependency:** a second machine with a discrete GPU (the user's call).

## 7. Plan Review (2026-10-10, planning pass; no code changed)
- Stage 1 is unblocked; stage 2 needs the second machine.
- **Validity corrections:** if the laptop's Total Frame is compositor-paced (`frame-plateau-diagnosis`), cross-GPU Total Frame rankings compare pacing, so the primary comparison is per-pass GPU time from `gpu-timer-queries-demo` (new dependency). Record and require equal `GetRenderWidth()/GetRenderHeight()` (DPI scaling changes the framebuffer at the same window size). Fix `--bench-frames ≥ 1,200` so 1 % low is 12 frames, not 1–2. Define 1 % low once (mean of the worst ⌈0.01·n⌉ frames, nearest-rank, consistent with the demo's `NearestRank`) and unit-test it on a recorded real frame series.
- Sub-tasks live in `todo_benchmarking.md`.
