# Implementation Plan: Split Temporal Stabilizer (reconciliation with existing code)

**Feature Name:** `split-temporal-stabilizer`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` (`split-temporal-stabilizer`, Difficulty: Medium, Effort: Low, line ~1573; entry still reads 🆕 and unchecked)
**Depends on:** `dynamic-partition-controller` (partially complete; its controller already exposes `SetStabilizer`, `DynamicPartitionController.hpp:331`)
**Target Files:**
- `include/nosp/neural/SplitStabilizer.hpp`, `src/neural/SplitStabilizer.cpp` (implemented)
- `tests/neural/test_split_stabilizer.cpp` (implemented; registered in `CMakeLists.txt` near line 3444)
- `include/nosp/neural/DynamicPartitionController.hpp`, `src/neural/DynamicPartitionController.cpp` (hook site, implemented)
- `include/nosp/render/TelemetryOverlayHUD.hpp`, `src/render/TelemetryOverlayHUD.cpp` (rebuild counter display: not found, see Section 3)
**Architectural References:**
- `.ignore/todo/goal_execution_tracker.md` Stage 5 (`split-temporal-stabilizer`, recorded as completed)
- `.ignore/implementation/plan_heuristic_cache_validity_audit.md` (reset and deferred-rebuild findings, both fixed)
- `.ignore/implementation/plan_runtime_inference_replay_runner.md` (the per-frame gating order, which includes the stabilizer)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The entry asks for hysteresis and smoothing so that predicted partitions do not flicker or thrash rebuilds as the camera moves. The code for this exists:

- `SplitStabilizer::Filter` (`src/neural/SplitStabilizer.cpp`) implements axis hysteresis (a candidate axis must lead for `consecutiveFrameThreshold = 3` frames and carry `confidence >= minConfidenceMargin = 0.15`), an EMA on the offset (`offsetEmaAlpha = 0.25`), a deadband (`offsetDeadband = 0.02`), and a rebuild rate limiter (`maxRebuildsPerSec = 15`).
- Telemetry counts `totalFrames`, `rebuildCount`, `suppressedRebuildCount`, and `axisSwitches` (`StabilizerTelemetry`).
- A rate-limited change is kept pending and fires at the next allowed time, not dropped (the defect found by `heuristic-cache-validity-audit` and fixed; test `TestSuppressedRebuildIsDeferredNotDropped`).
- Other trackers mark this work complete (`goal_execution_tracker.md` Stage 5; `.agents/todo.md` has `[x]`). The backlog entry in `todo.md` does not.

So the open work is reconciliation: the entry's wording differs from the implementation in places, and two of its "Done when" conditions are not demonstrated in the repo.

### 1.2 Scope
1. Map each entry sub-task to the code that satisfies it, and record the gaps.
2. Close the gaps that are cheap and in scope (a test for the oscillating input, HUD exposure of rebuild counts, a documented margin definition).
3. Measure the two "Done when" conditions on the orbit replay, using the existing replay runner.

### 1.3 Non-Goals
- No change to `Filter`'s public signature (`SplitStabilizer.hpp`), unless Q2 chooses the margin-over-current definition.
- No change to the predictor or the controller's refit gate.
- No edits to todo checkboxes; the orchestrator updates the entry from this plan.

---

## 2. Architectural Principles & Golden Rules
- **Policy state is the stabilizer's, not the cache's.** `activeSplit_` and `lastRebuildTimeSec_` must reset on scene rebuild (`Reset()`), as the validity audit requires.
- **Zero heap allocation** in `Filter` (already true: the method is `noexcept` with fixed-size state).
- **Timing is measured offline**, never inside per-frame code (`AGENTS.md` profiling segregation).

---

## 3. Verified Baseline (entry sub-task by sub-task)

| Entry sub-task | Status in code | Evidence | Gap |
|---|---|---|---|
| `axis-hysteresis`: switch only if the new axis wins by margin `m` for `K` frames | Implemented as `K = consecutiveFrameThreshold` consecutive frames **and** an absolute `confidence >= minConfidenceMargin` on the proposal | `SplitStabilizer.cpp` step 1; test `TestAxisHysteresis` (3-frame lead, lock on X, switch on frame 3) | "Margin" is read as an absolute confidence floor, not a margin over the current axis's score. Q1 |
| `offset-smoothing`: EMA on `t`, snap updates below `ε_t` | Implemented: EMA, then the smoothed value is applied only if `|smoothed - active| >= offsetDeadband` | `SplitStabilizer.cpp` step 2; test `TestOffsetSmoothingAndDeadband` | None found. A suppressed update keeps the old offset (it does not snap to the target) |
| `rebuild-budget`: at most `R` rebuilds per second; count and expose to the HUD | Rate limiter implemented; counters in `StabilizerTelemetry` | `SplitStabilizer.cpp` step 3; test `TestRebuildRateLimiting` | **HUD exposure not found:** `TelemetryOverlayHUD.hpp` has no rebuild field (grep for "rebuild" returns nothing). Q2 |
| `stabilizer-tests`: a synthetic oscillating prediction produces at most one switch per `K` frames | No test with an oscillating input was found (grep for "oscillat" in `tests/neural/test_split_stabilizer.cpp` returns nothing). The axis test uses a steady lead, not an alternating one | `tests/neural/test_split_stabilizer.cpp` | **Gap.** Stage 1, Item 2 adds it |
| `Done when`: rebuilds/s reported during an orbit replay; stabilizer cost < 2% of expected cost (offline) | Replay runner exists (`runtime-inference-replay-runner`, closed 2026-10-16) and reports cache and rebuild behaviour, but no stabilizer cost figure was found in `.ignore/benchmark_results/` | `.ignore/benchmark_results/runtime_replay_bunny.md` cites the gating order only | **Gap.** Stage 3 measures it |

---

## 4. Staged Implementation Breakdown

### Stage 1: Reconcile the Contract
- [ ] **Stage 1, Item 1:** Record the margin definition chosen in Q1 as a comment in `SplitStabilizerConfig` (`SplitStabilizer.hpp`). No behaviour change for the absolute-floor option.
- [ ] **Stage 1, Item 2:** Add `TestOscillatingPredictionSwitchesAtMostOncePerWindow` to `tests/neural/test_split_stabilizer.cpp`. Input: the raw axis alternates 0, 1, 0, 1 for 60 frames with confidence 0.9. Assert: `axisSwitches <= 60 / consecutiveFrameThreshold` and no switch fires on a frame where the alternation resets the candidate counter.
- [ ] **Stage 1, Item 3:** Add a test that `Reset()` clears `activeSplit_`, `lastRebuildTimeSec_` and `pendingRebuild_` (a held split must not carry over a scene change). This is the regression the validity audit named.

### Stage 2: Expose Telemetry
- [ ] **Stage 2, Item 4:** Add `rebuildsPerSec`, `suppressedPerSec` and `axisSwitches` fields to the telemetry struct the HUD consumes (`TelemetryMetrics`, which `ViewerSharedContext` carries in `ViewerPresets.hpp`, or the HUD's own struct, whichever the HUD actually reads). Populate them from `StabilizerTelemetry` each frame from `DynamicPartitionController`'s stabilizer hook. No heap allocation in the per-frame update.
- [ ] **Stage 2, Item 5:** Show the three values in the telemetry HUD. Compile-time checks only (no run) until Stage 3.

### Stage 3: Measure the Done-When Conditions
- [ ] **Stage 3, Item 6:** Run the orbit replay through `nosp_runtime_replay` (the replay runner from `plan_runtime_inference_replay_runner.md`) with the stabilizer enabled. Record rebuilds per second and suppressed rebuilds per second in a result file under `.ignore/benchmark_results/`.
- [ ] **Stage 3, Item 7:** Measure stabilizer cost offline: time `SplitStabilizer::Filter` over the recorded per-frame raw splits (a benchmark loop outside the replay), and divide by the mean cost of a refit from the same replay. Pass if the ratio is below 2%.
- [ ] **Stage 3, Item 8:** Record the two numbers and their run conditions (machine, GPU, build type). Use `HARDWARE_ENVIRONMENT_WARNING.md` for the hardware check before any timing run.

---

## 5. Definite Acceptance Criteria
1. `test_split_stabilizer` passes with the two new tests (Stage 1, Items 2 and 3) and the existing ones unchanged.
2. The margin definition is written in the header and matches the implementation.
3. Rebuilds per second and the suppressed count are visible in the HUD, and the HUD update allocates nothing.
4. An orbit replay result file exists with rebuilds per second reported.
5. The stabilizer's cost is below 2% of the mean refit cost, measured offline and recorded with its conditions. If it is not, the plan records the measured value and reopens the entry rather than changing the threshold.

---

## 6. Open Questions

- **Q1 Axis margin.** (a) Keep the absolute confidence floor (current behaviour); (b) require the candidate's score to exceed the active axis's score by `m` for `K` frames (changes the meaning of `minConfidenceMargin`, needs the per-axis scores in the input); (c) keep (a) and rename the field to `minConfidence` to match what it does.
- **Q2 Where the HUD counters live.** (a) add fields to `TelemetryMetrics` (carried by `ViewerSharedContext`, `ViewerPresets.hpp`); (b) add a separate `StabilizerHudSample` struct; (c) defer HUD exposure and report only through the replay file.
- **Q3 Done-when denominator.** "Expected cost" is undefined in the entry. This plan uses the mean refit cost from the same replay. Confirm, or name another reference.
- **Q4 Entry status.** The code and two trackers say complete, the backlog entry says 🆕. Should the owner close the entry after Stage 3, or should this plan be the only item left open?

---

## 7. Execution Status
- Stage 1: not started.
- Stage 2: not started.
- Stage 3: not started (blocked on Q3 for the denominator).
