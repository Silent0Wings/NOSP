# Implementation Plan: Partitioner Gradient Phase 2 (predict the optimal algorithm + the recommended depth of that algorithm)

**Feature Name:** `partitioner-gradient-algorithm-depth`
**Playground folder:** `playground/13_partitioner_gradient_algorithm_depth/`
**Plan Status:** 🟡 Planned
**Type:** Phase 2 of `partitioner-gradient`, a separate entry linked to it ([plan_partitioner_gradient.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient.md)). Phase 1 labels **which algorithm** is cheapest per cell, with each algorithm at its default build depth. Phase 2 labels **which (algorithm, build depth) pair** is cheapest. Its second-stage model predicts both.
**Backlog entry:** `.ignore/todo/todo.md` → section J (entry `partitioner-gradient-algorithm-depth`); mirrored in `todo_models_ml.md` and `todo_spatial_splitting.md`.

**Depends on:**
- `partitioner-gradient` (hard): bucket, counted ray and frustum kernels, layouts, `.nospgrad` writer, tournament code, Model 4 trunk, `StructureSwitchController`. **Phase 2 starts only after Phase 1's Gate 1** and runs only on the variant(s) and workload(s) that survived it (the user's narrowed workload, if they have decided by then).
- `per-view-structure-selection` (exporters), `multi-distance-orbit-sampling` (depth levels = camera distance shells).
- Related, different question: `asymmetric-split-depth-experiment` / `depth-and-plane-predictor` choose plane levels of one SAH tree. Phase 2 chooses the **build depth of whole structures** from the bucket. Neither reuses the other's labels.

**Target Files:**
- `include/nosp/spatial/DepthLadder.hpp`, `src/spatial/DepthLadder.cpp` (new: per-entrant depth knob + ladder)
- `include/nosp/spatial/PartitionerBucket.hpp`, `src/spatial/PartitionerBucket.cpp` (extend: one slot per (entrant, depth rung))
- `src/spatial/PartitionerGradientLabeler.cpp`, `src/spatial/PartitionerGradientDatasetFile.cpp` (`.nospgrad` v2: pair slots + per-entrant optimal depth)
- `include/nosp/spatial/PairPruner.hpp`, `src/spatial/PairPruner.cpp` (new: choose which pairs to keep cached at runtime)
- `src/spatial/GradientTournament.cpp` (`--depth-audit`: Gate D)
- `tools/training/nosp_train/model5_algorithm_depth.py`, `tools/training/train_model5.py`, `tools/training/export_model5_onnx.py`, `tools/training/configs/model5_algorithm_depth.yaml` (new)
- `tools/training/nosp_gradient_schema.py` (v2 reader), `tools/training/plot_partitioner_gradient.py` (depth maps)
- `include/nosp/neural/StructureSwitchController.hpp`, `src/neural/StructureSwitchController.cpp` (pair decode)
- Tests: `tests/spatial/test_depth_ladder.cpp`, `tests/spatial/test_pair_pruner.cpp`, additions to `tests/spatial/test_partitioner_gradient_labeler.cpp` and `tests/neural/test_structure_switch_controller.cpp`, `tools/training/tests/test_model5_algorithm_depth.py`
- `CMakeLists.txt`

**Architectural References:** `architectural_solution.md` §3.1 (cost objective, ray grid), §3.3 (dual models; Model 1–4 contracts untouched; Model 5 gets its own file and tensor names on the frozen 7-D pose input), §3.4 (comparison suite, BruteForce oracle); `design_intent.md` §1.2 (non-unique optima → expected-cost loss), §1.3 (claims only at measured scope); `.agents/AGENTS.md`.

---

## 1. Problem Statement & Scope

### 1.1 Problem (user, 2026-10-06)
> "plan 2 is to collect the data with many spatial partitioning algorithm picks + optimal found depth, and the second stage model will predict both optimal algorithm + recommended depth of that algorithm."

Phase 1 holds each structure at one build setting, so a structure can lose a view only because its default depth is wrong for that view (e.g. close-up views may favor a deeper tree, far views a shallower one). Phase 2 labels the pair:
```
input  [camera position (3), orientation (4), depth level ℓ]
label  (x_0V, depth*)   e.g.  (x_04 octree, maxDepth 6)
```

### 1.1a Terminology: two different "depths" (user, 2026-10-06)
| Term in this plan | Meaning | Role |
|---|---|---|
| **camera distance level** `ℓ` (Phase 1 calls it "depth level") | distance between the camera and the object, from very close to very far (the distance shells) | **model input** |
| **split depth** `depth*` (also "build depth", "rung") | the max depth to which a spatial partitioning algorithm splits (e.g. BVH `maxDepth`, octree levels) | **captured during data collection** as the optimum per algorithm per cell → **model output** |

Model 5 contract, in the user's words:
```
[camera position (3), orientation (4), camera distance level]  →  [x_0V, optimal split depth of x_0V]
```
### 1.1b Confirmed contract (user, 2026-10-06)
Data collection loops every algorithm over its split-depth ladder (e.g. 0..10), finds each algorithm's best split depth, compares all algorithms at their best split depth, and stores the overall winner in the dataset row **as the label**. The model input does not contain split depth.
```
dataset row:  camera position (3) | orientation (4) | camera distance level  ||  x_0V | optimal split depth of x_0V
              └──────────────── model input ─────────────────────────────┘     └──────── label (model output) ───────┘
```
- Stage 1 (Model 4, parent plan): `[position, orientation, distance level] → [x_0V]` (each algorithm at its default split depth).
- Stage 2 (Model 5, this plan): `[position, orientation, distance level] → [x_0V, optimal split depth of x_0V]` (Stage 1, Item 4).
- Optional idea, not planned work: a candidate cost scorer (candidate algorithm + candidate split depth as inputs, argmin at runtime). It is opened only as a separate entry if Model 5 fails its gate.

### 1.2 Definition of "depth of an algorithm" (scoped decision, flagged for user confirmation)
Each entrant gets **one** depth knob and a fixed ladder of rungs. The knob is the build parameter that controls how deep the structure's hierarchy goes:

| Entrant | Depth knob | Ladder (rungs) |
|---|---|---|
| BVH variants (madmann91, tinybvh, BinnedSAH `FlatBVH`) | `maxDepth` (leaf size held at the `PartitionConfig` value) | {4, 6, 8, 10, 12, 16, 24, 32, 48} |
| Octree (orthotree) | max depth | {2, 3, 4, 5, 6, 7, 8} |
| k-d tree (indexicon) | max depth | {4, 6, 8, 10, 12, 16, 24} |
| R-tree MBR (indexicon) | tree height, via node fan-out (the only depth control it exposes) | fan-out {4, 8, 16, 32} → recorded effective height |
| PCA-oriented | max depth | {4, 6, 8, 10, 12, 16} |
| Uniform grid | subdivision level `d` → 2^d cells per axis | d ∈ {1..7} |
| BruteForce | none | {0} (one rung) |

- A backend that does not expose a knob is listed with one rung and the reason. It is never given a substitute knob.
- The **effective** depth (measured max leaf depth of the built tree) is recorded per rung next to the requested one. When two rungs build identical trees (saturation), they collapse to one slot, and the collapse is recorded.
- The ladders are the **sweep**. The rung values come from the backends' meaningful ranges on the bunny (4,968 triangles), and an `--ladder` override exists. If a rung at either end of a ladder wins on > 5% of cells, the ladder is extended at that end and the run repeated (boundary rule), so a winner is never cut off by an arbitrary range.

### 1.3 Scope
1. **Pair bucket:** every (entrant, rung) is a view-independent slot built once per domain, so the bucket grows from n to Σ rungs (~60 slots).
2. **Collection:** the Phase 1 labeler over pair slots (both workloads, unless the user has narrowed to one), stored as `.nospgrad` v2. Per cell it stores the counts of every pair, the pair winner, and **the optimal rung of every entrant** (`depth*_v = argmin_rung cost(v, rung)`), so "best depth for algorithm v at this view" is available even when v is not the overall winner.
3. **Gate D (before training): is per-view depth worth learning?** See Stage 2, Item 3.
4. **Pair pruning:** keeping ~60 structures in memory may be too costly. `PairPruner` selects a runtime subset of pairs by greedy coverage (a pair covers a cell if its cost ≤ oracle cost × (1 + 1%)). It reports the coverage curve against cached memory and suggests the knee, as `cached-partition-buckets` does for planes.
5. **Model 5** (second-stage model): predicts the algorithm and that algorithm's recommended depth.
6. **Runtime:** `StructureSwitchController` decodes a pair; the switch is still an index swap into the pruned pair bucket.
7. **Evaluation:** against Phase 1 Model 4 (algorithm at default depth), best fixed pair, per-algorithm best fixed depth, lookup baseline, oracle, random.

### 1.4 Non-Goals
- No continuous depth regression. Depth is chosen from the ladder, because every rung must be a prebuilt, cacheable structure.
- No second knob per entrant (e.g. leaf size and depth jointly). That can be a later entry if Gate D shows depth matters.
- No new variant or workload. Phase 2 inherits the Phase 1 survivors.

---

## 2. Architectural Principles & Golden Rules
1. **All Phase 1 rules hold.** One counting kernel per workload, `Frustum::Intersects` only, 100% BruteForce parity per pair slot, build once and choose per view, separability (now over pair slots), determinism, fingerprint chain.
2. **Default rung equals Phase 1.** For each entrant, the rung equal to its `PartitionConfig` default reproduces the Phase 1 slot bit-for-bit (counts and structure), so Phase 1 and Phase 2 numbers are directly comparable.
3. **Depth is measured, not assumed to matter.** Gate D can close Phase 2 with a negative result before training.
4. **Memory is part of the result.** Every gain is reported next to the cached memory needed to realize it (pruned subset).
5. **Zero allocation** in labeling per pose, `Update` and `Query`, as in Phase 1. Ladders and slot tables are fixed at build.
6. **Namespaces:** ladder, pruner, labeler, dataset in `nosp::spatial`; controller in `nosp::neural`.

---

## 3. Already-Implemented / Baseline State (verified 2026-10-06)
- Nothing of `partitioner-gradient` exists yet (planned). Phase 2 extends it and is blocked on it.
- Backend depth controls today: `PartitionConfig` / `PartitionConfigSchema` carries leaf size and max depth for the builders that accept them (`include/nosp/spatial/PartitionConfig.hpp`). Which third-party backends honor a depth limit must be confirmed per backend in Stage 2, Item 1. Any that cannot are recorded with one rung.
- `cached-partition-buckets` (planned) has the greedy coverage + knee selection pattern that `PairPruner` reuses in form (not code; separate inputs).

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures

**Stage 1, Item 1: `DepthLadder`**
```cpp
namespace nosp::spatial {
enum class DepthKnob : std::uint8_t { None, MaxDepth, FanOut, GridLevel };
struct DepthRung { std::uint16_t requested; std::uint16_t effectiveDepth; bool collapsedIntoPrevious; };
struct EntrantLadder {
    std::uint16_t entrantId; DepthKnob knob; std::string reason;     // reason when knob == None
    std::vector<DepthRung> rungs; std::uint16_t defaultRung;          // defaultRung == Phase 1 setting
};
[[nodiscard]] std::vector<EntrantLadder> DefaultLadders(const PartitionConfig&);
[[nodiscard]] PartitionConfig ApplyRung(const PartitionConfig&, const EntrantLadder&, std::uint16_t rung);
}
```

**Stage 1, Item 2: Pair slots in `PartitionerBucket`**
```cpp
struct PairSlot { std::uint16_t slot, entrantId, rung; };
static PartitionerBucket BuildPairs(std::span<const Triangle>, std::span<const std::uint32_t> callerIds,
                                    const PartitionConfig&, std::span<const EntrantLadder>);
[[nodiscard]] std::span<const PairSlot> Pairs() const noexcept;
```
The slot order is entrant id, then rung. Collapsed rungs get no slot.

**Stage 1, Item 3: `.nospgrad` v2.** Header adds the ladder table (entrant, knob, rungs, effective depths, collapses, default rung) and the pair-slot table. Per cell, the record adds `bestRungPerEntrant[n]` (u8), `pairWinner` (u16), `pairTieMask` (bitset over pair slots, packed), and `algoWinner` (the entrant of the pair winner). v1 files remain readable (one rung per entrant). The Python reader handles both, with `itemsize` asserts.

**Stage 1, Item 4: Model 5 ONNX contract.** File `assets/neural/nosp_model5_algo_depth_<variant>_<workload>.onnx`.
- Inputs: `camera_pose [B, 7]`, `depth_level [B, 1]` (same as Model 4).
- Outputs:
  - `algorithm_logits [B, C, n]`;
  - `rung_logits [B, C, n, R_max]`, the depth choice **conditional on each algorithm**, with rungs beyond an entrant's ladder masked to −inf in the graph;
  - `pair_expected_cost [B, C, n]`, optional and diagnostic.
- Decode: pair = argmax over v of `softmax(algorithm_logits)_v`, then rung = argmax of `rung_logits[v]`. A runtime switch decodes `(v, rung)` restricted to the pruned subset: if the decoded pair is not cached, it falls to the cached pair with the highest joint probability `p(v)·p(rung|v)`, and that event is counted.
- Metadata as Model 4 plus `nosp.ladder_table`, `nosp.pruned_pairs`.

**Stage 1, Item 5: `PairPruner`**
```cpp
struct PrunePoint { std::uint32_t k; float coverage; float meanRegret; std::size_t memoryBytes; };
struct PruneResult { std::vector<std::uint16_t> keptSlots; std::vector<PrunePoint> curve; std::uint32_t kneeK;
                     std::optional<std::uint32_t> fullCoverageK; };
[[nodiscard]] PruneResult PrunePairs(const GradientDatasetView&, float tolerance = 0.01f, std::uint32_t kMax = 64);
```
The pruner is fit on the training split only; held-out cells are never seen by it.

### Stage 2: Core Algorithm & Implementation

**Stage 2, Item 1: Ladders.** For each backend, confirm the knob by building the bunny at every rung and measuring the effective depth. Collapse identical builds. Record backends without a knob. Apply the boundary rule (§1.2) after the first full collection.

**Stage 2, Item 2: Collection.** Phase 1 labeler over the pair bucket. Cost is |pairs| / n times Phase 1's (≈ 60 / 11), so the canonical run uses the Phase 1 pose set, `--directions 256` for iteration and 1,024 for the evidence run, with wall time recorded. Both workloads unless the user has narrowed to one.

**Stage 2, Item 3: Gate D — depth audit (before training).** `nosp_partitioner_gradient --depth-audit DIR` reports, per workload, per depth level and pooled:
| row | meaning |
|---|---|
| (a) pair oracle | per cell, best (algorithm, rung) |
| (b) algorithm oracle at its per-algorithm best **fixed** rung | the best single rung per entrant over the whole dataset, then the per-cell algorithm argmin |
| (c) Phase 1 algorithm oracle at default rungs | |
| (d) best fixed pair | one (algorithm, rung) for everything |
| (e) per-algorithm depth spread | share of cells whose `bestRungPerEntrant[v]` ≠ v's best fixed rung, per entrant |

Rules, computed:
1. **Depth is worth learning** only if `1 − C(a)/C(b)` ≥ 1% on ≥ 2 depth levels. Otherwise the depth head is pointless: the report says so, Model 5 is not trained, and the result is recorded as "fixed per-algorithm best rungs suffice". That finding still improves Phase 1 for free, by replacing the default rungs with (b)'s rungs.
2. The Phase 1 → Phase 2 gain, `1 − C(a)/C(c)`, is reported whatever it is.

**Stage 2, Item 4: Pruning.** Coverage curve over k pairs, the knee and full-coverage k, memory per k; the runtime subset defaults to the knee, with `--pairs k` as an override. The report shows the oracle gain **of the pruned subset**, which is the realistic ceiling.

**Stage 2, Item 5: Model 5 training.** Same trunk as Model 4.
- Loss = per-cell expected cost over the joint distribution `Σ_v Σ_r p(v)·p(r|v)·cost(v,r)/cost_oracle`.
- Optional cross-entropy auxiliaries: on `algoWinner`, and on `bestRungPerEntrant[v]` for **every** v. Every algorithm's depth head therefore learns from every cell, not only from cells that algorithm wins.
- Seeds 1337 / 2024 / 7; splits `interleaved`, `cap_holdout`, `distance_holdout`. Refuses to start when Gate D says depth is not worth learning, unless `--force-train` (recorded).
- Ablations: without the `depth_level` input; algorithm head only at the per-algorithm best fixed rungs (= Phase 1 Model 4 retrained on (b)); full pairs vs pruned pairs.

**Stage 2, Item 6: Runtime.** `StructureSwitchController` pair mode: decode as in Stage 1, Item 4; hysteresis applies to the pair (a rung change counts as a switch); switch = index swap into the pruned pair bucket; telemetry adds `uncachedDecodes`. `GradientSwitchIndex` unchanged apart from slot count.

**Stage 2, Item 7: Evaluation (Gate 2 of Phase 2).** On held-out poses and the 5 scripted paths, 3 seeds, per level and pooled: realized cost / `C_globalBest` for Model 5, Phase 1 Model 4, Model 4 at (b)'s rungs, pair oracle (full and pruned), best fixed pair, lookup baseline over pairs, random. Also: algorithm top-1, rung top-1 given the correct algorithm, within-tie accuracy, switches per second, uncached decodes, cached memory, inference time.

### Stage 3: Verification, Parity & Benchmarking
CTest targets: `nosp_depth_ladder_tests`, `nosp_pair_pruner_tests`, plus additions to `nosp_partitioner_gradient_labeler_tests`, `nosp_gradient_tournament_tests` and `nosp_structure_switch_controller_tests`. Python: `test_model5_algorithm_depth.py`.

| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| G | `test_depth_ladder.cpp :: default_rung_equals_phase1` | for every entrant, the default-rung slot has bit-identical structure and counts to the Phase 1 slot on 48 bunny poses |
| U | `... :: knob_changes_effective_depth` | for each entrant with a knob, effective depth is non-decreasing over rungs; equal builds collapse and are recorded |
| N | `... :: no_knob_reported` | an entrant without a knob has exactly one rung and a non-empty reason |
| G | `test_partitioner_gradient_labeler.cpp :: pair_parity_all_slots` | every pair slot, both workloads: BruteForce parity 100% (6 levels × 16 directions) |
| U | `... :: best_rung_per_entrant` | `bestRungPerEntrant[v]` == argmin over v's rungs, checked by brute recomputation on a 64-pose fixture |
| G | `... :: separability_over_pairs` | exhaustive check of Phase 1, Item 3 rule on the pair bucket (fixture: 4 cells, 3 entrants × 2 rungs) |
| D | `... :: thread_invariant_v2` | 1 vs 8 threads → identical `.nospgrad` v2 bytes; v1 files still load |
| U | `test_gradient_tournament.cpp :: depth_audit_rules` | hand table: "worth learning" and "fixed rungs suffice" paths both produce the expected verdict and rows (a)–(e) |
| U | `test_pair_pruner.cpp :: greedy_fixture` | hand cover table → expected kept order, curve monotone, knee and full-coverage k |
| G | `... :: fit_on_train_only` | pruner input contains no held-out pose ids |
| U (py) | `test_model5_algorithm_depth.py :: shapes_masks_loss` | output shapes; rungs beyond a ladder never decoded; joint expected-cost loss equals the analytic value on a hand batch; every algorithm's rung head gets gradient from every cell when the auxiliary is on |
| G (py) | `... :: refuses_when_depth_not_worth_learning` | refuses unless `--force-train` (recorded) |
| D (py) | `... :: deterministic_training_and_export` | same seed → identical metrics (1e-6) and ONNX graph hash |
| U | `test_structure_switch_controller.cpp :: pair_decode_and_fallback` | decoded pair outside the pruned subset → highest joint-probability cached pair, `uncachedDecodes` incremented; rung-only change counts as a switch under hysteresis |
| U | `... :: pair_switch_no_alloc` | `NOSP_EXPECT_NO_ALLOC` around 10k `Update` calls in pair mode |
| V | `nosp_partitioner_gradient --smoke --pairs` (CTest) | 2 levels × 16 directions × 16² rays, 2 rungs per entrant, exit 0 |
| I | `bunny_algo_depth_chain` | 3 levels × 32 directions → v2 → depth audit → prune → train 1 epoch → export → replay; provenance MATCH |
| E | `.ignore/benchmark_results/partitioner_gradient/PHASE2_REPORT.md` | ladders with effective depths and collapses; depth maps per level (best rung of the winning algorithm, plus per-algorithm best-rung maps); Gate D table with verdict; pruning curve with memory; evaluation table (3 seeds × 3 splits); ablations; Phase 1 → Phase 2 gain |

---

## 5. Definite Acceptance Criteria
- Default rungs reproduce Phase 1 bit-for-bit; 100% BruteForce parity on every pair slot and both workloads; separability over pairs holds.
- `.nospgrad` v2 byte-identical across thread counts; v1 compatible; no allocation in labeling, `Update`, `Query`.
- Gate D verdict recorded with rows (a)–(e) per level and pooled. "Fixed per-algorithm best rungs suffice" is a valid closing outcome, with the improved fixed rungs handed back to Phase 1.
- If trained: on held-out poses, 3 seeds, Model 5 beats Phase 1 Model 4 **and** Model 4 at (b)'s rungs by ≥ 0.5% pooled realized cost, using the pruned subset at the knee, with memory stated. Otherwise the report says plainly that predicting depth adds nothing on the bunny. Jitter path ≤ 1 switch per cell. Inference < 0.1 ms on CPU.
- 0 warnings under MSVC `/W4 /WX`; all tests above pass; `pipeline_e2e` passes on the closing commit.

## 6. Risks & Mitigations
- **Memory of ~60 cached structures (× chunks in variant B).** Pruning to the knee, with memory reported per k. Variant B's memory is multiplied by its chunk count and printed next to every B number.
- **Depth effects may be monotone** (deeper always cheaper for rays, shallower for culling). Then the per-view choice collapses to one rung. Gate D's row (e) detects it and the result is reported.
- **Some third-party builders ignore depth limits.** They are recorded with one rung and a reason, never patched (`external/` is not modified).
- **Collection cost ≈ 5–6× Phase 1.** `--directions 256` for iteration; the evidence run records its wall time.

## 7. Verification Commands
```
cmake --build build --config Release --target nosp_partitioner_gradient nosp_depth_ladder_tests nosp_pair_pruner_tests nosp_partitioner_gradient_labeler_tests nosp_gradient_tournament_tests nosp_structure_switch_controller_tests
ctest --test-dir build -C Release -R "depth_ladder|pair_pruner|partitioner_gradient|gradient_tournament|structure_switch" --output-on-failure
build\bin\Release\nosp_partitioner_gradient.exe --pairs --variant <survivor> --workload <survivor|both> --out .ignore\benchmark_results\partitioner_gradient\phase2 --directions 1024 --rays 64
build\bin\Release\nosp_partitioner_gradient.exe --depth-audit .ignore\benchmark_results\partitioner_gradient\phase2
tools\training\.venv\Scripts\python tools\training\train_model5.py --config tools\training\configs\model5_algorithm_depth.yaml --dataset <phase2 .nospgrad>
tools\training\.venv\Scripts\python -m pytest tools/training/tests/test_model5_algorithm_depth.py -q
build\bin\Release\nosp_runtime_replay.exe --predictor gradient-pairs --model assets\neural\nosp_model5_algo_depth_<variant>_<workload>.onnx --path all
```
