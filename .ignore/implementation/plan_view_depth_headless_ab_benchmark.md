# Implementation Plan: Headless A/B benchmark, is view-depth a net loss?

**Feature Name:** `view-depth-headless-ab-benchmark`
**Plan Status:** 🟡 Planned
> [!NOTE]
> Source: solutions supplied by the user on 2026-10-07 and recorded in `.ignore/open_questions.md` (A4). Facts marked *verified* were checked in this repository; everything else is the received method, not yet measured.

**Target Files:** `tools/bench/view_depth_ab.cpp` (new executable `nosp_view_depth_ab`, no window); `tools/bench/view_depth_ab_analyze.py`; `CMakeLists.txt`; `.ignore/benchmark_results/view_depth_ab.md`.

**Architectural References:** `.ignore/architectural_solution.md` §3.4; `NOSPNeuralIndex` API (`SetView(const Camera3D&)`, `Query(const Frustum&, std::vector<std::size_t>&) const`, `SetViewDepthEnabled(bool)`).

## 1. Problem & Scope
- Windowed runs give Index Query + Set View of 0.77 ms (view-depth off) vs 0.88 ms (on) at 10k. The off configuration rests on 2 repeats, and the spreads are large. Is the difference real?
- **Verified fact that bounds the question:** the index's visible set always equals the oracle's (exact parity). View-depth therefore cannot reduce the candidates reaching rendering in this demo, and any extra cost is pure overhead.
- **Scope:** a headless, CPU-only A/B harness and its statistics.

## 2. Golden Rules
- Same seeded poses for both modes.
- Warm-up first.
- Alternate A/B/A/B to cancel drift.
- Compare medians.
- Decide the practical threshold before looking at the results: **0.05 ms or 5 %, whichever is larger**.

## 3. Baseline
- `BuildBunnyInstanceScene` and `LoadBunnyInstanceMesh` are window-free (`src/spatial/NeuralIndexDemoScene.hpp`).
- `OrbitRig::Generate` gives poses.

## 4. Staged Implementation
**Stage 1, Item 1:** the harness:
- the 10k scene (and 1k);
- 512 seeded poses;
- warm-up of 3 full passes;
- then R = 30 repeats, alternating the mode on each repeat;
- each repeat times one batch of `SetView + Query` over all poses with `steady_clock`, and records per-call times;
- the thread is pinned (`SetThreadAffinityMask` on Windows), and the power plan is recorded;
- output: a CSV of (repeat, mode, per-call ms).

**Stage 2, Item 1:** analysis (Python):
- per-repeat medians;
- Mann–Whitney U;
- a bootstrap 95 % CI on the difference of medians (10,000 resamples, percentile);
- the verdict compares the CI to 0 and to the threshold.

**Stage 2, Item 2:** also split the time into `SetView` and `Query` (both are timed), so the report says where the cost moves.

**Stage 3, Item 1:** a CTest smoke (`--repeats 2 --poses 16`) that exits 0 and writes a valid CSV.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| U | parity | both modes return identical sorted visible sets on every pose (exact oracle parity holds) |
| D | determinism | the same seed gives the same poses and the same visible counts |
| N | no window | the binary links without raylib's windowing (no `InitWindow` call) |
| E | report | medians, MWU p, bootstrap CI, threshold verdict, split by SetView / Query, machine + power plan |

## 6. Acceptance Criteria
- A4 is answered as "real loss", "real gain" or "indistinguishable at the threshold", with a CI, at 1k and 10k.

## 7. Plan Review (2026-10-10, planning pass; no code changed)
- **Already in the tree (unticked, unverified):** `tools/bench/view_depth_ab.cpp`, `tools/bench/view_depth_ab_analyze.py`, target `nosp_view_depth_ab` (`CMakeLists.txt:429-450`); flags `--instances/--poses/--repeats/--warmup/--seed/--out`; in-harness parity (exit 3) and determinism (exit 4); `PinThreadAffinity` (first affinity bit) and `powercfg` capture; threshold `max(0.05 ms, 5 %)`, MWU, percentile bootstrap, CI-vs-threshold verdict. **Missing:** the CTest smoke, `.ignore/benchmark_results/view_depth_ab.md`, and any evidence line.
- **Verify, don't assume:** MWU/bootstrap unit of analysis = per-repeat medians (check the `analyze_metric` call site, `view_depth_ab_analyze.py:252`); A4's verdict is on the SetView + Query total only (the split is descriptive); the first timed call after each `SetViewDepthEnabled` toggle (`view_depth_ab.cpp:637,716,813`) may carry a rebuild cost; pinning to bit 0 lands on logical core 0 (interrupt-serviced), so prefer a non-zero P-core and record it.
- Sub-tasks live in `todo_benchmarking.md`.
