# Implementation Plan: Heuristic Cache Validity Audit

**Feature Name:** `heuristic-cache-validity-audit`
**Plan Status:** 🟡 Planned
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
