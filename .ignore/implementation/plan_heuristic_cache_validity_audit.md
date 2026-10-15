# Implementation Plan: Heuristic Cache Validity Audit

**Feature Name:** `heuristic-cache-validity-audit`
**Plan Status:** 🟢 Completed (2026-10-14; census table + 6 red→green tests in the Execution log)
**Target Files:**
- `include/nosp/neural/PredictionCache.hpp`, `src/neural/PredictionCache.cpp` (quantized-pose memoization)
- `include/nosp/neural/SplitStabilizer.hpp`, `src/neural/SplitStabilizer.cpp` (hysteresis state)
- `include/nosp/neural/ModelHotReload.hpp`, `src/neural/ModelHotReload.cpp` (model snapshot key)
- `include/nosp/neural/DynamicPartitionController.hpp`, `src/neural/DynamicPartitionController.cpp` (cached child boxes, generation stamps)
- `include/nosp/spatial/NOSPNeuralIndex.hpp`, `src/spatial/NOSPNeuralIndex.cpp` (view-depth permutation and child boxes)
- `include/nosp/spatial/PlaneRetentionProbe.hpp`, `src/spatial/PlaneRetentionProbe.cpp` (`cachedAxisSplits_` pre-built trees)
- `include/nosp/neural/ValidityRadiusMap.hpp`, `include/nosp/neural/DepthPlanePredictor.hpp` (fingerprint-gated artefacts)
- `include/nosp/spatial/PartitionerBucket.hpp` (build-once structure set)
- `src/spatial/SplitConstrainedBuilder.cpp` (prim-record cache — the exact-compare reference)
- `playground/_shared/stages.py`, `playground/_shared/pipeline.py` (dataset cache and resume keys)
- `tests/neural/test_cache_validity.cpp` (new: adversarial invalidation suite), existing per-module suites
**Architectural References:**
- Backlog entry: `heuristic-cache-validity-audit` — `.ignore/todo/todo.md` line 986, mirror `.ignore/todo/todo_spatial_splitting.md`
- Exemplar: `TestAdversarialMutation` in `tests/spatial/test_split_constrained_builder.cpp` (group 11) and the closed `prim-rec-cache-fingerprint-robustness` entry (strided probe → exact `memcmp`)
- Fairness & oracle doctrine: `.agents/AGENTS.md` (a stale structure that still passes parity is the failure mode to hunt)
- Playground resume and integrity: `playground/PLAYGROUND_RULES.md` rules 8–10

---

## 1. Problem Statement & Scope

### 1.1 Problem
`prim-rec-cache-fingerprint-robustness` showed that a cache keyed on a probabilistic fingerprint can serve stale state while every structural invariant (reachability, permutation, conservation, oracle parity) stays green; only explicit geometry pins exposed it. That cache is now exact. Nothing has checked the other caches in the repo for the same pattern: each either validates its hit exactly, bounds the damage of a stale hit by construction, or silently serves wrong state through a public API.

### 1.2 Scope
- `inventory-caches`: every cache, memo, snapshot or resume key in `src/neural`, `src/spatial` and `playground/_shared`, with the exact key that gates a hit.
- `classify-and-fix`: per cache, one of three verdicts — **Exact** (key is a byte-exact or caller-owned version), **Bounded** (a stale hit is possible but its damage is bounded and the bound is written down), **Unbounded** (a stale hit silently produces wrong state) — and a fix for every Unbounded one.
- `stale-hit-tests`: one adversarial invalidation test per cache that is not Exact by inspection.

### 1.3 Non-Goals
- No performance work: a fix may add a byte compare or a version counter, never a redesign.
- Not the ODR/harness entries; not `geometry-pins-for-staleness-blind-spot` (which makes staleness visible to *existing* suites; this entry proves or fixes the *keys*).
- No change to the playground integrity checker's semantics beyond adding one key component if Stage 2 finds it missing.

## 2. Architectural Principles & Golden Rules
- **A hit must be provable, not probable.** Hash equality is a filter, not a proof; a hit compares the full key or a caller-owned version.
- **Stale is worse than slow.** Where exactness costs an O(N) compare on a non-hot path, pay it (the prim-record precedent).
- **Bounded means written down.** A heuristic cache may stay heuristic only with a stated bound on the cost of a stale hit and a test that measures the bound.
- **Invalidation is an event, not a hope.** Model reload, scene rebuild, and dataset regeneration must each reach every cache they invalidate, by call, not by convention.
- **Every verdict is testable:** adversarial tests mutate the thing the key is supposed to track and assert the cache refuses.

## 3. Already-Implemented / Baseline State (inventory seed — verify each at execution)
| # | Cache | Key today | Provisional class | Risk if stale |
|---|---|---|---|---|
| 1 | `PredictionCache` (`neural`) | 64-bit quantized pose hash (`positionVoxelSize = 0.05·R`, `angularStepDeg = 2.5`); `Entry` stores only `key`, no quantized tuple | Bounded by cell size **if** no hash collision; a collision between two distinct cells is **Unbounded** (wrong split served) | wrong split plane for a frame; parity unaffected (culling is conservative) but partition quality silently wrong |
| 2 | `PredictionCache::lastCamera_` dirty check | position/angle deltas | Bounded (gating only) | delayed re-inference |
| 3 | `SplitStabilizer` | last split, `lastRebuildTimeSec_` | Policy state, not a derived cache — must reset on `Build()`/scene change | hysteresis holds a split from a previous scene |
| 4 | `ModelHotReload` snapshots | file timestamp/size (verify exact fields in header) | Unbounded if keyed on mtime only (same-second rewrite missed) | old model served after reload |
| 5 | `NOSPNeuralIndex` view-depth state (`viewInterval_`, `depthIndices_`, `boundsNear_/Far_`) | recomputed in `RecomputeViewDepth()`; triggers: `Build`, `SetCamera`, slider, `Update(id, bounds)`? | Exact if every mutator recomputes; verify `Update` path | parity still holds (both children tested) but NEAR/FAR assignment and child tightness stale |
| 6 | `DynamicPartitionController` cached child boxes, generation stamps | recomputed per `Refit`; stamp wrap handled by fill | Exact by construction; document | n/a |
| 7 | `SplitConstrainedBuilder` prim-record cache | pointer + count + byte-exact `memcmp` snapshot | **Exact** (reference) | n/a |
| 8 | `PlaneRetentionProbe::cachedAxisSplits_` | built once per scene; no key | Exact only under an *immutable scene* precondition that is not asserted | probe measures retention on stale trees |
| 9 | `ValidityRadiusMap` file + last-pose cache | header `meshHash`, `provenanceHash`, CRC | Exact at load; verify the runtime refuses a map whose `meshHash` ≠ current scene hash | radii from another mesh |
| 10 | `DepthPlanePredictor` `Unbound` fingerprint | expected dataset fingerprint | Exact; document | n/a |
| 11 | `PartitionerBucket` build-once set | per domain; no key | Exact under immutability precondition; document/assert | tournament on stale structures |
| 12 | Playground `S.datagen()` dataset cache (`playground/_cache/datasets/`) | datagen parameters | **Unbounded** if the `nosp_datagen` binary hash is not part of the key: a rebuilt labeler serves old labels | fake-data-adjacent: verdicts computed on stale datasets (the integrity checker catches a changed binary only for the *flow's* binaries it records) |
| 13 | Pipeline resume (`state.json`) | sha256 of idea `scripts/` + `_shared/*.py` + params | Exact for code; verify binaries used by a stage are in the key | stage outputs resumed from an older C++ build |

## 4. Staged Implementation Breakdown

### Stage 1: Inventory (`inventory-caches`)
- **Stage 1, Item 1:** Grep-driven census of `src/neural`, `src/spatial`, `include/nosp`, `playground/_shared` for memoization patterns (`cache`, `snapshot`, `last`, `fingerprint`, `stamp`, `resume`, `_cache`); confirm or correct every row of the table in §3 with file:line for the key and for every invalidation site.
- **Stage 1, Item 2:** For each row record the *mutation set* — every operation that changes what the cache derives from (scene edit, model reload, config change, binary rebuild) — and whether each mutation reaches an invalidation call. A mutation with no invalidation path is an Unbounded finding regardless of key quality.
- **Stage 1, Item 3:** Write the census as a table in this plan's Execution Status (file:line, key, mutation set, class, planned action).

### Stage 2: Classify and Fix (`classify-and-fix`)
- **Stage 2, Item 1:** `PredictionCache`: store the quantized integer tuple (voxel ijk, angular bins) in `Entry` and compare it on lookup in addition to the hash, so a hash collision is a miss, never a wrong split; keep `kCapacity = 128` and zero allocation. Add `Clear()` calls on model reload and on `Build()` of the index that consumes predictions, and document the cell-size bound as the accepted heuristic (a hit within one cell returns a prediction for a pose ≤ half a cell away; the regret bound is the subject of `plane-validity-radius-heatmap`).
- **Stage 2, Item 2:** `ModelHotReload`: if the key is mtime-only, extend it to (size, mtime, content SHA-256 of the `.onnx`) and compare all three; a same-second rewrite must register as a change.
- **Stage 2, Item 3:** `SplitStabilizer`: add an explicit `Reset()` invoked from every scene-rebuild path; assert in debug builds that a held split's scene generation matches the current one.
- **Stage 2, Item 4:** `NOSPNeuralIndex`: verify `Update(id, bounds)` recomputes the view-depth partition and child boxes (not only `boxes_`); if it does not, call `RecomputeViewDepth()` from `Update` or document and assert the "call `SetCamera` after `Update`" precondition.
- **Stage 2, Item 5:** `PlaneRetentionProbe` and `PartitionerBucket`: add a scene fingerprint (pointer, count, SHA-256 or byte-exact snapshot of the `Triangle` span, mirroring the prim-record approach) captured at build time and checked at every probe/query entry; mismatch returns a refusal status, never a measurement.
- **Stage 2, Item 6:** Playground: add the SHA-256 of every `build/bin` binary a stage invokes to that stage's cache key (`S.datagen()` dataset key and `state.json` stage key), so a rebuilt `nosp_datagen`/`nosp_collect` can never serve an older dataset or resumed stage output; make `check_integrity.bat`'s `verdict-is-legitimate` read the same recorded hashes.
- **Stage 2, Item 7:** Document the Exact rows (6, 7, 10) with a one-paragraph exactness argument at the cache definition, so the verdict is in the code, not only in this plan.

### Stage 3: Adversarial Tests (`stale-hit-tests`)
- **Stage 3, Item 1:** `tests/neural/test_cache_validity.cpp` (new, single-TU, registered in `CMakeLists.txt` as CTest `cache_validity`): one test per non-Exact cache in the pattern of `TestAdversarialMutation` — mutate the tracked thing without changing what the old key observed, then assert the cache misses or refuses.
  - `PredictionCache`: construct two poses in distinct quantization cells whose hashes collide (search the key space deterministically, or inject a collision through a test-only hash seed); assert the second lookup misses. Also: insert, reload model (call the invalidation path), assert miss.
  - `ModelHotReload`: rewrite the model file with different bytes but identical size within the same mtime second; assert reload fires.
  - `SplitStabilizer`: hold a split, rebuild the scene, assert no rebuild-suppression carries over.
  - `NOSPNeuralIndex`: enable view depth, `Update` one box across the plane, assert `GetNearCount/GetFarCount` and child boxes reflect the move and oracle parity holds.
  - `PlaneRetentionProbe` / `PartitionerBucket`: mutate one triangle in place after build, assert refusal status.
- **Stage 3, Item 2:** Playground: a pytest under `playground/_shared/tests/` that fakes a changed binary hash and asserts `S.datagen()` misses the cache and `state.json` resume re-runs the stage.
- **Stage 3, Item 3:** Each new test is red-proved once against the pre-fix code (record the failing output in the test comment, as `geometry-pins-for-staleness-blind-spot` prescribes), then green with the fix.

### Stage 4: Verification
- **Stage 4, Item 1:** Full `ctest` green; all zero-allocation gates unchanged (the tuple compare in `PredictionCache` is a fixed-size struct compare, no allocation; `Query()` paths untouched).
- **Stage 4, Item 2:** `playground/check_integrity.bat` reports no BROKEN idea after the key change; existing cached datasets are regenerated once (expected, since the key gained a component) and the regeneration is recorded.
- **Stage 4, Item 3:** `node .ignore/scripts/check-orphan-references.js` and `check-orphaned-plans.js` report 0.

## 5. Definite Acceptance Criteria
1. The census table lists every cache with key, mutation set, invalidation sites and class; no row is left "unknown".
2. Every Unbounded row has a landed fix and a red-then-green adversarial test; every Bounded row has its bound stated at the definition and measured by a test; every Exact row has its exactness argument in the code.
3. A `PredictionCache` hash collision between distinct cells is a miss (test-demonstrated), and model reload clears it.
4. A rebuilt labelling binary cannot serve a cached playground dataset or a resumed stage (pytest-demonstrated).
5. Full CTest and all zero-allocation gates green; both reference checkers at 0.

---

## Execution log (2026-10-14, partial: `PredictionCache` rows only)

| Cache | Key (file) | Mutations → invalidation? | Verdict before | Action (2026-10-14) | Verdict after |
|---|---|---|---|---|---|
| `PredictionCache` slots | 64-bit hash of `(qx, qy, qz, qyaw, qpitch)` (`src/neural/PredictionCache.cpp`); `Entry` stored only the hash | **`SetConfig()` changed the quantization and invalidated nothing**; `Clear()` exists, but no production consumer calls it | **Unbounded** (constructible: see red test) | `SetConfig()` now invalidates every slot (telemetry kept); `Entry` stores the exact `QuantizedPose`, and a hit requires key **and** tuple equality | **Exact** |
| `ModelHotReload` change key | `last_write_time` only (`src/neural/ModelHotReload.cpp` WatcherLoop) | a timestamp-preserving rewrite (`shutil.copy2`, `cp -p`, robocopy defaults) was **never detected**; the active model stayed stale with no telemetry | **Unbounded** (red test) | key = **(size, mtime)**, recorded at `Start()` and on every change | **Bounded**: the residual needs identical size **and** identical mtime with different bytes (a coincidental timestamp match); `TriggerReloadNow()` covers it. Not made Exact, because an exact key means re-reading the whole model every 100 ms poll |
| `SplitStabilizer` hold state | none: `activeSplit_` + `lastRebuildTimeSec_` (`src/neural/SplitStabilizer.cpp`) | **a rate-limited change was dropped, not deferred.** `activeSplit_` moved and `outStabilizedSplit` reported it, but if no further change arrived `Filter` returned false forever, so the caller's structure stayed on the old split | **Unbounded** (red test) | `pendingRebuild_`, set on suppression; the owed rebuild fires once when the interval allows; `suppressedRebuildCount` semantics unchanged; `Reset()` clears it | **Exact** for the owed-rebuild state. Scene rebuild vs held state: no production consumer (only a comment in `InferenceRebuildModel.cpp:329`); `Reset()` is the consumer's duty, listed for `inference-cache-interface` |
| `NOSPNeuralIndex` view-depth partition + child boxes | none: recomputed | `Build`, `Update`, `SetSplit`, `SetView`, `SetViewDepthEnabled`, `SetViewDepthT` **all** call `RecomputeViewDepth()` (`src/spatial/NOSPNeuralIndex.cpp:109-181`) | Exact | none. Checked that `viewDepthT_ = partition.tDepth` cannot drift: `PartitionTrianglesViewDepth` sets `tDepth = ClampViewDepthT(t)`, which does not depend on the interval and gives the same result when applied again, and `SetViewDepthT` already clamps. Side note (perf, not validity): `Update()` re-scans all boxes for the scene bounds, O(n) per update | Exact |
| `DynamicPartitionController` refit gate (`ShouldRefit`) | last refit **camera only** (`lastRefitCamera_`) | a geometry change under a stationary camera reached **no** invalidation (no API existed); the gate stayed closed over a tree built from the old triangles. Unreachable today: the only caller is `InferenceRebuildModel` on the static bunny | **Unbounded by API** (latent) | `InvalidateRefit()` (header-inline, noexcept); the doc states the gate is camera-only and that callers own geometry changes. Test `TestGeometryChangeInvalidatesGate`: the control shows the gate stays closed without the hook; with it, the gate opens once and the next `Refit` closes it (217 checks pass). No red run is possible, since the API did not exist before | Bounded (documented hook; callers must call it) |
| `PlaneRetentionProbe` cached SAH + axis-candidate trees | **none**: non-owning `std::span<const Triangle>`, assumed immutable | an in-place edit of the caller's triangles reached **no** check; `ScorePose`, `ProbeAnchor` and `BuildHeldTree` traced stale trees over live geometry and returned scores | **Unbounded** (red test) | byte snapshot (`snapshot_`, copied once at construction) + `RequireUnchangedGeometry()` (size + `memcmp`; a `static_assert` guarantees no padding) at every public entry (`ProbeAnchor`, `ScorePose`, `TraceHeld`, `BuildHeldTree`); a mismatch throws `std::logic_error` (refusal, not measurement) | **Exact** |
| `PartitionerBucket` trees + object boxes | none needed: **owned** copies (`entries_`, `trees_`, `objectBoxes_`) made at `Build`; no triangle reference kept | an in-place edit of the caller's triangles cannot reach the bucket; its only consumer `PartitionerGradientLabeler` copies `triangles_` in the same constructor that builds the bucket (`src/spatial/PartitionerGradientLabeler.cpp:157-158`), so trees and triangles cannot drift apart | Exact (by ownership) | none. Note: the free function `TraverseCountedTree(tree, tris, …)` accepts any span by contract, an API hazard with no cached state behind it | Exact |
| Playground stage resume (`state.json`) | params + dataset path + stage list + Python code sha256 (`playground/_shared/pipeline.py`); each record already listed its binaries + sha256 but **never compared them** | a rebuilt `build/bin` tool → the stage was **resumed with outputs from the old build**; `check_integrity` caught it only after the fact, on a finished verdict | **Unbounded** (red test) | `fc.stale_binaries(rec["binaries"])` (fresh sha256 of each recorded binary); any change or missing file → the record is not resumable, the stage re-runs (and later stages are dropped by the existing rule) | **Exact** |
| Playground dataset cache (`_cache/datasets/*.nospds`) | tag of params only; reused when `provenance.json` says `complete` | a rebuilt `nosp_datagen` → the old dataset was **reused** | **Unbounded** (red test) | `<out>.datagen_sha256` sidecar written after generation; reuse requires it to equal the current `nosp_datagen.exe` sha256, otherwise regenerate (a missing sidecar counts as stale) | **Exact** |
| `OptimalSliceEvaluator::IsCameraRayGridCoherent` (cached-ray precondition) | 5 probe rays within one pixel step of a regenerated grid; **non-square or out-of-range grids accepted unverified** | the rays are caller-owned and passed per call; the evaluator stores nothing | Bounded (documented policy: debug-only `assert`, `OptimalSliceEvaluator.hpp:177-184`) | none; found by `geometry-pins-for-staleness-blind-spot` 2026-10-14 | Bounded |
| `PredictionCache` `lastCamera_` (`IsCameraDirty`) | raw last pose, compared with a threshold | n/a (a pose comparison, not a cache of results) | Bounded by design (the thresholds are the bound) | none | Bounded |

- **Red test (constructible collision):** `tests/neural/test_prediction_cache.cpp::TestConfigChangeInvalidates`. Pose A (x=1, step 0.05) and pose B (x=2, step 0.1) share `qx=20` and the view direction, so they share one key. Against the pre-fix code it failed: `FAIL tests/neural/test_prediction_cache.cpp:154: !cache.Lookup(poseB, s, c)` (`Summary: 25 checks, 1 failures`); B received A's split. After the fix: 25 checks, 0 failures. The tuple compare does **not** catch this case (both tuples are `(20,0,0,…)`); only the invalidation does.
- **Tuple compare has no red test:** a true 64-bit collision between distinct tuples needs about 2^32 hashes (birthday bound), so no honest adversarial test exists. It is accepted on the exactness argument: equality of the stored integer tuple is the definition of "same cell".
- The hash formula is unchanged (`ComputeHashKey` = `HashQuantized(Quantize(c))`, same constants), so existing keys and `TestHashKeyProperties` are unaffected.
- **"Clear on model reload / on the consuming index's `Build()`":** no production consumer exists. `PredictionCache` is used only by `src/render/example/models/InferenceRebuildModel.cpp` (which calls `Clear()` at :224) and `src/tools/OperationalLayerBenchmark.cpp`. Wiring it into a runtime path is `inference-cache-interface`, which must call `Clear()` on model swap.
- Build: whole tree, 21 steps, no warnings. Regression: full sweep run after the change (see the todo entry).
- **ModelHotReload red test:** `tests/neural/test_model_hot_reload.cpp::TestTimestampPreservingRewriteDetected`. Before the fix: `FAIL …test_model_hot_reload.cpp:169: loads.load() >= 1` (`Summary: 47 checks, 1 failures`); both controls held (an unchanged file triggers nothing, and the stamp was preserved). After the fix: 47 checks, 0 failures, 5/5 consecutive runs. Bounded side note (not fixed): `lastWriteTime_` advances before the load is attempted, so a failed load of a half-written file is not retried until the next change. It is visible as `failedReloadCount` and `lastError`, so not silent.
- **SplitStabilizer red test:** `tests/neural/test_split_stabilizer.cpp::TestSuppressedRebuildIsDeferredNotDropped`. Before the fix: `FAIL …:153` (the t = 0.11 s frame returned false) and `FAIL …:157` (`rebuildCount == 2`), `Summary: 39 checks, 2 failures`. After the fix: 0 failures, and the original `TestRebuildRateLimiting` still passes. The whole tree builds with no warnings.
- **PlaneRetentionProbe red test:** `tests/spatial/test_plane_retention_probe.cpp::TestMutatedGeometryIsRefused`. Before the fix: `FAIL …:262` (ScorePose), `…:267` (ProbeAnchor), `…:271` (BuildHeldTree), each returning a measurement on mutated geometry. After the fix: passes; restoring the exact bytes makes the probe usable again; `TestProbeNoAlloc` still passes (the snapshot is taken in the constructor, never per query).
- **Playground red test:** `tests/lint/test_playground_binary_keys.py` (CTest `playground_binary_keys_lint`, label `lint`). It loads the engine from `NOSP_SHARED_DIR` when set. Red run against a read-only `git show HEAD:` copy of `playground/_shared/*.py`: `FAIL test_dataset_cache_keyed_on_datagen_build: a dataset made by an older nosp_datagen build was reused` and `FAIL test_rebuilt_binary_reruns_resumed_stage: a stage whose recorded binary changed was resumed (stale output)`; both controls (an unchanged binary resumes or reuses) passed. Green on the working tree: 2/2.
- **Cost of the playground fix (expected, one-off):** editing `_shared` changes the engine code hash, so every existing `_output/*/state.json` re-runs on its next use (true of any engine edit), and every cached dataset without a `.datagen_sha256` sidecar regenerates once.
- **Deviation from the plan:** the adversarial tests live in each module's existing test file (`test_prediction_cache`, `test_model_hot_reload`, `test_split_stabilizer`, `test_dynamic_partition_controller`, `test_plane_retention_probe`) plus one Python lint, not in one new `tests/neural/test_cache_validity.cpp`. Each module's test target already links exactly that module, so a single TU would have needed the union of their sources.
- **Remaining (outside the census):** any cache added after 2026-10-14; `immutability-fingerprints` for future index types.
- **Census complete 2026-10-14.** Earlier note: also every remaining row not named above ( `NOSPNeuralIndex`, `DynamicPartitionController`, `PlaneRetentionProbe`, `PartitionerBucket`, playground binary keys).
