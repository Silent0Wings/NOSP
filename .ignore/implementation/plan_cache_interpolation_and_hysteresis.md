# Implementation Plan: Cache Interpolation and Hysteresis (nearest-cell versus blended lookup, boundary rule)

**Feature Name:** `cache-interpolation-and-hysteresis`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` (`cache-interpolation-and-hysteresis`, Difficulty: Low, Effort: Low, line ~3804). Entry is an open question, not a feature. Section K of the backlog, under the inference-cache items.
**Depends on:**
- `inference-cache-interface` (open, line ~3757; plan `.ignore/implementation/plan_inference_cache_precompute.md`). `include/nosp/neural/InferenceCache.hpp` does **not** exist yet, so the seam this plan decides between does not exist either.
- `pose-delta-hysteresis` (open sub-task of `interactive-app-shell`, line ~1621; the rule is hand-picked and calibrated by `plane-validity-radius-heatmap`, plan `.ignore/implementation/plan_plane_validity_radius_heatmap.md`).
- `cache-vs-live-parity-gate` (open, line ~3800): the measurement the entry's Done-when names.

**Target Files (only if the decision adds code; otherwise the decision is recorded in the entry and this plan closes):**
- `include/nosp/neural/InferenceCache.hpp`, `src/neural/InferenceCache.cpp` (from `inference-cache-interface`; this plan adds a lookup mode)
- `include/nosp/neural/PredictionCache.hpp`, `src/neural/PredictionCache.cpp` (existing exact-cell cache; its lookup is the nearest-cell baseline)
- `tests/neural/test_prediction_cache.cpp` (extended with the seam-wrap and boundary cases)
- `tests/neural/test_inference_cache_parity.cpp` (from `inference-cache-precompute`; the measurement harness)

**Architectural References:**
- `.ignore/implementation/plan_cached_partition_buckets.md` (its boundary-hysteresis rule: flip after `K = 3` frames or `m = 1` cell inside the new region; the entry says not to invent a second rule)
- `.ignore/implementation/plan_plane_validity_radius_heatmap.md` (measures how far a held plane stays valid, the input to any boundary rule)
- `.ignore/implementation/plan_split_temporal_stabilizer.md` (axis and offset smoothing already exists; this entry must not duplicate it)

---

## 1. Problem Statement & Scope

### 1.1 Problem
A camera pose maps to a predicted split. The cache stores answers keyed by a pose cell. Two questions follow:
1. **Lookup.** Use the cell that contains the pose (nearest-cell), or blend the answers of neighbouring cells?
2. **Boundary.** When the camera crosses a cell edge, does the partition flip at once, or only after the camera is clearly inside the new cell? The entry says the boundary rule must reuse `pose-delta-hysteresis`, not a new rule.

The entry's Done-when is "the choice is decided by measurement on the parity gate and recorded." This plan defines the measurement and the options. It does not pick a winner before the measurement.

### 1.2 Scope
- Define the two lookup modes and the boundary rule precisely enough to measure.
- Define the measurement on the parity gate and its pass/fail columns.
- Record the decision in the entry (outside this plan's edits).

### 1.3 Non-Goals
- No change to the public `PredictionCache` API.
- No new hysteresis constant that is not already in the codebase (the entry forbids it).
- No edit to todo checkboxes or other plans.

---

## 2. Architectural Principles & Golden Rules
- **Measure before choosing.** Both lookup modes ship behind one flag only after the parity gate reports numbers.
- **Zero allocation in lookup.** Blending must use fixed-size neighbour storage; no `std::vector` in `Lookup`.
- **One hysteresis rule.** The boundary rule is the pose-delta rule, applied to the anchor the rule was calibrated for.

---

## 3. Verified Baseline

### 3.1 The existing lookup is already nearest-cell, and exact
`PredictionCache::Quantize` (`src/neural/PredictionCache.cpp:56`):
- Position is rounded to a voxel of `positionVoxelSize * sceneRadius` (default `0.05 * R`) with `llround`.
- Direction is turned into yaw and pitch in degrees and rounded to `angularStepDeg` (default `2.5`).
- The key is the 5-tuple `(qx, qy, qz, qyaw, qpitch)`.

`Lookup` (`PredictionCache.cpp:86`) probes up to 4 slots and hits only when the stored 5-tuple equals the query's. So today's lookup is **nearest-cell by rounding, with no neighbour blending**. A pose 1% of a voxel past an edge misses the cell it is next to, and gets no answer from it. Its only neighbour-related behaviour is the miss.

### 3.2 Defects that bear on the decision (verified by reading)
1. **Yaw seam.** `yawDeg = atan2(dz, dx)` lies in `(-180, 180]`, and the key does not wrap. Two poses with the same direction on either side of ±180° get cells about 144 bins apart (`360 / 2.5`), so they never share an answer. Any blending or nearest-cell scheme must wrap yaw.
2. **Pitch near ±90°.** `yaw` is undefined at the poles (`dx ≈ dz ≈ 0`), so the yaw bin jitters. The cache has no guard.
3. **Eviction on probe exhaustion.** `Insert` overwrites slot `baseIdx` when four probes are all occupied by other keys, so an entry can be evicted by an unrelated pose. This is a bounded cache, not an LRU; the ambiguity doc's "ring / LRU" wording does not match the code.

### 3.3 Three different "pose-delta" rules in the code
| Where | Position threshold | Angle threshold | Anchor (reference camera) |
|---|---|---|---|
| `PredictionCache::IsCameraDirty` (defaults, `PredictionCache.hpp`) | `0.05 * R` | `2.5°` | `lastCamera_`, set by `UpdateLastCamera` |
| `DynamicPartitionController::ShouldRefit` (`DynamicPartitionController.hpp:182-183`, `.cpp:188`) | `maxPositionDeltaR = 0.25 * R` | `maxDirectionAngleDeg = 15°` | `lastRefitCamera_`, set only on a refit that produced a tree |
| `plan_inference_cache_precompute.md` §1.1 (stated) | `0.25` | `3°` | (not stated; the stated values do not match the code) |

The entry's rule (`0.05R` / `2.5°`) is the `PredictionCache` default. The anchors differ in a way that matters for hysteresis:
- A **held anchor** (`ShouldRefit`, and `OperationalLayerBenchmark` which calls `UpdateLastCamera` only when inference fires) lets slow drift accumulate until the threshold is crossed. That is hysteresis.
- A **per-frame anchor** (`InferenceRebuildModel`, which appears to call `UpdateLastCamera` at the end of every frame, `src/render/example/models/InferenceRebuildModel.cpp:453`) only measures frame-to-frame motion. A camera that drifts 0.001R per frame never triggers a refit. That is a threshold, not hysteresis.

### 3.4 Blending is not defined for the answer type
`SplitPrediction` / `SpatialSplit` is `(axis, offset)`. Two neighbours can disagree on axis. A blend of offsets is meaningful only when the axes agree. There is no existing blend function in the codebase (grep for interpolation in the cache and controller sources returns none).

### 3.5 Boundary behaviour already specified elsewhere
`plan_cached_partition_buckets.md` (its boundary-hysteresis item, around line 70) specifies: flip only after `K = 3` consecutive frames inside the new region **or** at least `m = 1` lookup cell inside it, reusing `SplitStabilizerConfig`. That is a region-level rule. It is the candidate for "boundary behaviour" if the owner accepts it as the pose-delta rule's cell form.

---

## 4. Staged Implementation Breakdown

### Stage 1: Define the Two Modes and the Measurement
- [ ] **Stage 1, Item 1:** Write the two lookup definitions in a plan-local table (no code yet):
  - **A. Nearest-cell (current).** Answer = the stored answer of the cell containing the pose. Miss = no answer; the controller falls back to live inference (once `inference-cache-interface` exists).
  - **B. Blended.** For an axis-consistent neighbourhood (all occupied neighbours agree on axis), the offset is the weighted mean of the neighbour offsets, weights from the pose's fractional position in its cell (multilinear over the 2^5 corners, yaw wrapped). If neighbours disagree on axis, return the nearest cell's answer (A). Missing neighbours are skipped; if all are missing, miss.
- [ ] **Stage 1, Item 2:** Fix the boundary rule for the measurement. Two candidates, both existing rules:
  - **R1.** `pose-delta-hysteresis` as calibrated: `0.05R` / `2.5°`, anchored on the last **inference** pose (the `OperationalLayerBenchmark` convention). A cell change re-partitions only when the pose-delta rule fires.
  - **R2.** `plan_cached_partition_buckets.md` boundary rule: `K = 3` frames or `m = 1` cell.
- [ ] **Stage 1, Item 3:** Freeze the parity-gate columns (from the entry's `cache-vs-live-parity-gate`): answer agreement (axis match rate, offset error `|Δt|` against a live predictor on held-out poses), cost retention `ρ` against the existing 0.90 / 0.97 gates, lookup time (ns, offline), allocations in `Lookup` (must be zero), and flip count per 100 frames on an orbit replay. If no model is loaded, the gate reports NOT APPLICABLE, not pass.

### Stage 2: Implement Behind a Mode Flag (only if Stage 1 is accepted)
- [ ] **Stage 2, Item 4:** Add the seam-wrap fix to `Quantize`: wrap `qyaw` modulo `round(360 / angStep)`. Pure, no behaviour change for poses away from the seam. Add a test with poses at `179.9°` and `-179.9°`.
- [ ] **Stage 2, Item 5:** Add `LookupMode { NearestCell, BlendNeighbours }` to the seam from `inference-cache-interface`. `NearestCell` is the current `PredictionCache::Lookup` unchanged. `BlendNeighbours` reads up to 32 neighbour slots into a fixed `std::array`, checks axis agreement, and blends offsets. No allocation.
- [ ] **Stage 2, Item 6:** Implement the boundary rule chosen in Stage 1, Item 2 as a small state object: anchor pose, last accepted cell, frames-inside counter. Keep it per-controller, reset on scene change (the validity audit's rule for held state).

### Stage 3: Measure, Record, Close
- [ ] **Stage 3, Item 7:** Run the parity gate for mode A and mode B, each with R1 and with R2 (four configurations) on the same held-out poses and orbit replay. Record the table in `.ignore/benchmark_results/` with machine and build details (`HARDWARE_ENVIRONMENT_WARNING.md` applies).
- [ ] **Stage 3, Item 8:** Choose the lowest-cost configuration that keeps agreement and `ρ` at the gate, and record the choice and the numbers in the entry's Done-when. If no model is loaded, record "not decided: no model" and leave the entry open.

---

## 5. Definite Acceptance Criteria
1. The two lookup modes and the boundary rule are defined precisely enough that the test can be written from this plan alone (Stage 1, Items 1–2).
2. The yaw-seam test passes: poses on either side of ±180° share a cell after the wrap fix (Stage 2, Item 4), and the old behaviour is recorded as the baseline.
3. `Lookup` in both modes allocates nothing (checked with `NoAllocTestHarness`).
4. The parity-gate table exists for four configurations, or the entry says NOT APPLICABLE with the reason.
5. The entry's open question is answered by that table, or left open with an explicit reason.

---

## 6. Open Questions

- **Q1 Anchor for the boundary rule.** Held inference pose (R1 as calibrated) versus last refit pose (`ShouldRefit`'s anchor) versus per-frame (not hysteresis; rejected in §3.3 unless the owner wants a rate limit only).
- **Q2 Which threshold is "the" pose-delta rule.** The entry and `PredictionCache` say 0.05R / 2.5°; `ShouldRefit` says 0.25R / 15°. This plan uses 0.05R / 2.5° for the measurement and records the other as a separate defect to reconcile. Owner decides whether `ShouldRefit` moves to the same rule.
- **Q3 Blend across axis disagreement.** Fallback to nearest (as written) versus miss (forces live inference). Miss is safer for quality and costs more inference.
- **Q4 Yaw wrap in other caches.** `InferenceRebuildModel` and `OperationalLayerBenchmark` use the same `PredictionCache` key, so the seam fix applies to them too. Confirm that changing keys does not change their recorded baselines.
- **Q5 Boundary rule R2 region.** R2 is defined for region buckets (`cached-partition-buckets`), not for pose cells. Is a "cell" here a `PredictionCache` cell (`positionVoxelSize`) or a lookup bucket? This plan assumes the `PredictionCache` cell.
- **Q6 Eviction semantics.** The current probe-and-overwrite policy is not LRU. Does the entry want LRU (the ambiguity doc's wording), or is the current policy acceptable and documented?

---

## 7. Execution Status
- Stage 1: not started (blocked on `inference-cache-interface` for any code, and on a loaded model for the parity gate).
- Stage 2: not started.
- Stage 3: not started.
