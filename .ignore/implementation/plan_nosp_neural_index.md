# Implementation Plan: NOSP Neural Index (adapter, harness registration, inner indices)

**Feature Name:** `nosp-neural-index`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` (`nosp-neural-index`, Difficulty: Hard, Effort: Medium, line ~1592; entry still reads 🆕 and unchecked)
**Depends on:**
- `split-temporal-stabilizer` (implemented; see `plan_split_temporal_stabilizer.md`)
- `baseline-static-partitioner` ([x], closed; provides `SpatialIndex` and the oracle)
- `partition-target-clarification` (in `spec-contract-reconciliation`; decides what the predicted split partitions)
- Related open entry `neural-index-real-predictor` (plan `.ignore/implementation/plan_neural_index_real_predictor.md`): owns the injected `SplitPredictor` and the `DominantAxisIndex` rename. This plan does not duplicate it (Section 6, Q1).

**Target Files:**
- `include/nosp/spatial/NOSPNeuralIndex.hpp`, `src/spatial/NOSPNeuralIndex.cpp` (implemented; extended here)
- `include/nosp/benchmark/ComparisonHarness.hpp`, `src/benchmark/BenchmarkMain.cpp` (registration; the harness comment at line ~28 still says the class is future work)
- `tests/spatial/test_nosp_neural_index.cpp` (implemented; extended)
- `src/spatial/NOSPNeuralIndexDemo.cpp` (demo; no change expected)

**Architectural References:**
- `.ignore/architectural_solution.md` §3.4 (named as the fifth backend; read at implementation time)
- `.ignore/implementation/plan_baseline_static_partitioner.md` (oracle parity and zero-allocation `Query()` contract)
- `.agents/AGENTS.md` profiling segregation (inference, repartition and query timed separately)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The entry's goal is to make NOSP benchmarkable like every other backend. Its own Targeted Goals say the gap is that "the comparison harness lists `NOSPNeuralIndex`, but no task builds it". The code has changed since the entry was written:

- **`NOSPNeuralIndex` exists** (`include/nosp/spatial/NOSPNeuralIndex.hpp`, ~390 lines in the `.cpp`). It implements `SpatialIndex` and `IViewDependent` (`SetView(const Camera3D&)`, `SetSplit(const SpatialSplit&)`), so the `view-hook-interface` sub-task is already satisfied by the interface.
- **It has an optional view-depth mode** (`SetViewDepthEnabled`, `SetViewDepthT`) with the set-parity invariant documented in the header.
- **It has a test file** (`tests/spatial/test_nosp_neural_index.cpp`, registered at `CMakeLists.txt` line ~3694).
- **It is not registered in the harness.** `ComparisonHarness.hpp` (around line 28) names the default backends as BruteForce, UniformGrid, Octree, BVH and PCAOrientedIndex; `BenchmarkMain.cpp` does not list `NOSPNeuralIndex`. A grep for `SetView` in the harness returns nothing, so the harness never calls the view hook.
- **It has no network.** `SetView` sets the split axis to the dominant component of the view direction at `offset = 0.5` (`NOSPNeuralIndex.cpp`, `SetView`). This is the finding `F8`, which the owner has already scheduled under `neural-index-real-predictor`.

### 1.2 Scope
1. Make the existing class honour the entry's behaviour list: two groups per predicted plane, each with an inner index, group-level frustum rejection, and a camera hook the harness calls before `Query`.
2. Register it in the comparison harness, with the dominant-axis heuristic as its split source until `neural-index-real-predictor` lands.
3. Prove oracle parity for every camera of an orbit replay, and zero allocations in `Query()`.
4. Report inference, repartition and query time separately.

### 1.3 Non-Goals
- No model loading and no `SplitPredictor` injection (owned by `neural-index-real-predictor`).
- No change to the view-depth mode's behaviour or its set-parity invariant.
- No edit to todo checkboxes or other plans.

---

## 2. Architectural Principles & Golden Rules
- **Set-exact parity.** `Query()` returns the same id SET as `BruteForceIndex` for the same frustum (the `SpatialIndex` contract). Group rejection may only skip ids the oracle also rejects.
- **Zero allocation in `Query()`.** Scratch is sized in `Build()` (already true for `stamps_`, `indicesLeft_`, `indicesRight_`, `depthIndices_`). An inner index must meet the same rule, through the `QueryScratch` overload if it has one (`SpatialIndex.hpp`).
- **Repartition is not query.** `RecomputeSubVolumes()` and `RecomputeViewDepth()` may allocate nothing new, but they run outside `Query()`.

---

## 3. Verified Baseline

| Entry behaviour | Current state | Evidence |
|---|---|---|
| Instances split into two (or `2^D`) groups by the predicted plane | Two groups (`indicesLeft_`, `indicesRight_`), split by `SpatialSplit`. The view-depth mode adds a NEAR/FAR partition with its own child boxes (`boundsNear_`, `boundsFar_`). `2^D` is not implemented | `NOSPNeuralIndex.hpp` members; `RecomputeSubVolumes` |
| Each group holds an inner index (BVH by default) | **Not implemented.** A group is a list of object ids plus one AABB; `Query` tests the group box, then each object's box with `Frustum::Intersects` | `NOSPNeuralIndex.cpp`, `Query` (lines ~286 onward) |
| `Query`: test group AABB, skip culled groups, query inner index for the rest | Group AABB test and skip implemented; the inner query is the per-object loop | `Query` |
| Camera passed through `SetView` | Implemented; the harness does not call it | `NOSPNeuralIndex.cpp:109`; no call site in `ComparisonHarness` |
| Adapter registered in the harness | Not registered | `ComparisonHarness.hpp` (default list); `BenchmarkMain.cpp` |
| Group repartition on split change, reserved buffer, incremental inner rebuild | Reserved buffers yes (`reserve` in `Build`); rebuild is a full `RecomputeSubVolumes()` that rewrites both id lists. No inner rebuild exists | `NOSPNeuralIndex.cpp` `Build` and `RecomputeSubVolumes` |
| Inference, repartition and query timed separately | Not instrumented in this class. `DynamicPartitionController` and the replay runner time their own parts | `DynamicPartitionController.hpp` telemetry (`frameTelemetry_`) |
| Oracle parity for every camera of the orbit replay | Parity tests exist for the static scene (`test_nosp_neural_index.cpp`); a replay-camera parity test was not found | grep for `Replay` in the test file returns nothing |
| Demo | Uses the bunny instances (`neural-index-demo-bunny-instances` is marked [x]). An older finding (F8) still says 500 random boxes; the demo header now says the synthetic boxes were retired | `NOSPNeuralIndexDemo.cpp:1-4` |

**Conclusion:** the entry's sub-tasks `view-hook-interface` and the registration half of `parity-test` are the only ones close to done. `group-repartition` and `inference-cost-accounting` are open. The inner index is a design decision (Q2) rather than a bug.

---

## 4. Staged Implementation Breakdown

### Stage 1: Contract Reconciliation
- [ ] **Stage 1, Item 1:** Update the `ComparisonHarness.hpp` default-backend comment and `BenchmarkMain.cpp:18-19` (both say the class is absent). Comment-only change.
- [ ] **Stage 1, Item 2:** Decide the inner-index type and the `2^D` question (Q2, Q3). Record the decision in the header comment of `NOSPNeuralIndex.hpp`.
- [ ] **Stage 1, Item 3:** Add the harness call contract: if a backend implements `IViewDependent`, the harness calls `SetView(camera)` before each `Query` of a replay pose. Specify it in `ComparisonHarness.hpp` (no implementation yet).

### Stage 2: Adapter Behaviour
- [ ] **Stage 2, Item 4 (`group-repartition`):** On a split change, rebuild the two id lists into the buffers reserved in `Build`, and skip the rebuild when the split is unchanged (compare axis and offset exactly; the stabilizer already limits rebuild frequency). Add a counter for rebuilds.
- [ ] **Stage 2, Item 5 (inner index):** Implement the choice from Stage 1, Item 2. If a BVH is chosen: build one `BVHIndex` per group in `Build` and rebuild it on repartition, using the scratch overload so `Query` allocates nothing. If a flat list is kept: document that the inner index is the object loop and mark the entry's "BVH by default" wording as superseded.
- [ ] **Stage 2, Item 6 (`inference-cost-accounting`):** Expose three timers as plain fields: `lastRepartitionMs`, `lastQueryMs`, and the inference time reported by the caller through `SetView`'s companion call (Q4). Keep timers out of `Query()`'s hot loop: time the call from outside.

### Stage 3: Harness Registration & Verification
- [ ] **Stage 3, Item 7 (`parity-test`):** Extend `tests/spatial/test_nosp_neural_index.cpp` with an orbit-replay case: a fixed bunny-instance scene and a deterministic sequence of cameras; for each camera, assert `QuerySorted` equals `BruteForceIndex`'s sorted output. Must hold for `viewDepthEnabled` both off and on.
- [ ] **Stage 3, Item 8:** Zero-allocation check for `Query()` inside `NoAllocTestHarness`, with the inner-index scratch prepared once.
- [ ] **Stage 3, Item 9:** Register the adapter in the harness (`RegisterDefaultBackends` or the `AddBackend` path), so `BenchmarkMain` reports it next to the baselines. The split source is the dominant-axis heuristic until `neural-index-real-predictor` replaces it; the report labels it as such.
- [ ] **Stage 3, Item 10:** Confirm the adapter's `Name()` string states that the split is the dominant-axis heuristic, not a learned predictor, so no report presents it as NOSP Model output.

---

## 5. Definite Acceptance Criteria
1. The adapter is registered in the comparison harness and appears in the benchmark output.
2. `test_nosp_neural_index` passes the orbit-replay parity case for every camera, with view-depth off and on.
3. `Query()` allocates nothing after one warm-up call (`NoAllocTestHarness`).
4. Inference, repartition and query times are reported as separate fields, and none is included in another.
5. `Name()` and the harness comment both state that no learned model is involved until `neural-index-real-predictor` lands.
6. A repartition is skipped when the split is unchanged (counter visible in the test).

---

## 6. Open Questions

- **Q1 Overlap with `neural-index-real-predictor`.** This plan makes the class an honest, registered adapter. The predictor injection and the DominantAxisIndex rename stay in that plan. Confirm that this plan lands first (harness shows the adapter with the heuristic) or second (harness waits for the injected predictor).
- **Q2 Inner index.** (a) `BVHIndex` per group (matches the entry's "BVH by default"; more memory and rebuild cost); (b) flat object loop (current; no rebuild cost; the entry's wording changes); (c) `UniformGridIndex` per group.
- **Q3 `2^D` groups.** The entry allows `2^D`. The class has two sub-volumes plus an optional NEAR/FAR pair from view-depth mode, which is a second partition axis. Options: (a) two groups only, `2^D` deferred; (b) allow D >= 2 with one split per dimension, which needs a `SpatialSplit` array in the interface.
- **Q4 Source of the inference time.** `SetView` and `SetSplit` take no timing. Options: (a) the caller times the predictor and passes `inferenceMs` through a new setter; (b) the replay runner records it outside the class (no interface change); (c) report only repartition and query.
- **Q5 Replay cameras.** The entry says "orbit replay". Confirm whether the source is `OrbitRig` poses, a recorded `PoseSerializer` file, or the replay runner's own sequence. The parity test needs a fixed, committed sequence.
- **Q6 Stale demo finding.** `F8` in `todo.md` still says the demo uses 500 random boxes; the demo header says they were retired. Confirm the finding is closed before citing it.

---

## 7. Execution Status
- Stage 1: not started.
- Stage 2: not started.
- Stage 3: not started.
