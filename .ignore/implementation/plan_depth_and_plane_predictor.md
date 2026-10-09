# Implementation Plan: Depth-and-Plane Predictor (per-view split depth + split planes)

**Feature Name:** `depth-and-plane-predictor`
**Playground folder:** `playground/08_depth_and_plane_predictor/`
**Plan Status:** 🟡 In Progress — **Stage 1 complete; Stage 2 Items 1–3 complete. G1 is NOT decided:** the earlier "FAILED" result was measured with D ≥ 2 child planes replayed on the wrong sibling, and is withdrawn (audit `audits/audit_20261009-152922_Depth_And_Plane_Predictor_Idea_08.md`, B1; fixed 2026-10-09). A `full` run is pending. Items 4–7 (training, ONNX export, runtime predictor, eval CLI) are not implemented.
**Frozen contract:** `.ignore/implementation/depthplane_frozen_contract.md` (authoritative for every interface below).
**Type:** an alternative research approach. A new model ("Model 3") that, for each camera view, predicts **how deep to apply view-optimized splitting** (optionally per side) **and the split plane at every node of that budget**. It sits alongside Model 1 (root plane only) and Model 2 (memorized LUT); it does not replace them.
**Target Files:**
- `include/nosp/spatial/DepthPlaneLabeler.hpp`, `src/spatial/DepthPlaneLabeler.cpp` (new: label = argmin over budgets of tree cost + plane penalty)
- `include/nosp/spatial/DepthPlaneDatasetFile.hpp`, `src/spatial/DepthPlaneDatasetFile.cpp` (new: `.nospdp` format)
- `tools/training/nosp_depthplane_schema.py` (new reader), `tools/training/nosp_train/model3_depth_plane.py` (new model + losses), `tools/training/train_model3.py` (new CLI), `tools/training/configs/model3_depth_plane.yaml`
- `tools/training/export_model3_onnx.py` (new; stamps provenance via `onnx_provenance.py`)
- `include/nosp/neural/DepthPlanePredictor.hpp`, `src/neural/DepthPlanePredictor.cpp` (new runtime decoder: ONNX → forced multi-level build)
- `src/spatial/SplitConstrainedBuilder.cpp` (+ `BuildWithSplitTree`: forced planes at several levels, SAH below)
- Tests: `tests/spatial/test_depth_plane_labeler.cpp`, `tests/neural/test_depth_plane_predictor.cpp`, `tools/training/tests/test_model3_depth_plane.py`

**Architectural References:**
- `.ignore/architectural_solution.md` §3.3 (Dual Model Exploration: Model 1 = 7-D pose → axis logits + offset; Model 2 = LUT). **Frozen contracts are untouched**: Model 3 has its own ONNX file and tensor names (§Stage 1, Item 4) and keeps the same 7-D normalized pose input as Model 1 for parity.
- §3.1 (ground-truth metric), §3.2 (plane definition, centroid classification), §3.4 (fair comparison).
- `.ignore/design_intent.md` §1.2 (non-unique optima → near-tie-aware losses) and panel ④ (one pose → split interface).
- Related backlog: `recursive-node-wise-predictor` (V2: one *shared* node model applied recursively; this plan is the *one-shot* alternative, and the two are compared on equal footing); `hierarchical-collector-integration`, `multi-level-mixed-family-labels`, `asymmetric-split-depth-experiment` (supplies the label space and the go/no-go).

---

## 1. Problem Statement & Scope

### 1.1 Problem
Every model so far predicts **one root plane**, with SAH below it. Measured on the bunny (fixed builder):
- the root-only ceiling is small: 0.69 % at the bootstrap distance, 1.25 % pooled over 6 distances (`radius_sweep/RADIUS_SWEEP_REPORT.md`);
- `design_intent.md` §1.3 notes that SAH recursion "washes out" the root's identity.

If view-dependence matters, it may live in **how deep** to apply view-optimized splitting and **which planes** to use at each level, and the best depth itself may differ per view (close-up views cover more of the screen and may justify more levels). The user proposed testing a model that predicts **both the optimal split depth and the optimal split planes per view**. Whether it helps is unknown and is decided only by the gates below.

### 1.2 Scope
1. **Labels (per view):** for every depth budget D ∈ {0, 1, 2, 3}, or per-side (dNear, dFar) ∈ {0..3}² if `asymmetric-split-depth-experiment` finds asymmetry useful, compute the greedy view-optimal plane tree with `HierarchicalLabeler`, build the full tree (labelled planes forced level by level, SAH below), and score C on the view's rays.
   - The label is `D* = argmin_D [ C(D)/C_SAH + λ · planeCount(D) ]`, plus the planes of that tree; λ ≥ 0 prices runtime rebuild cost.
   - **λ is not guessed:** the labeler stores C(D) for every D, so λ is a training/eval-time parameter swept over {0, 0.0005, 0.001, 0.002, 0.005}.
2. **Dataset `.nospdp`** (one record per view): pose; C_SAH; C(D) for every budget; plane count per budget; for the max budget, the full node table (≤ 7 nodes: axis, t, node cost vector index, a validity flag, and a 153-entry cost vector per labelled node so near-tie-aware losses are possible); provenance sidecar (mesh SHA, distance mode, budgets, λ grid).
3. **Model 3** (PyTorch → ONNX):
   - input: the same 7-D normalized pose as Model 1 (distance-preserving normalization; see `multi-distance-orbit-sampling`);
   - trunk: the Model 1 ResMLP with Fourier lift (shared code);
   - heads:
     - `depth_logits [B, K]` (K = 4 symmetric or 16 per-side budgets);
     - `node_axis_logits [B, 7, 3]`;
     - `node_offset [B, 7]` (sigmoid into [0.1, 0.9]);
     - `node_present [B, 7]`, implied by depth, and output for runtime convenience.
   - Node order: preorder of a full depth-3 binary tree, the same as `HierarchicalLabel::nodes`.
4. **Losses:**
   - expected-cost on the depth head, `Σ_D softmax(depth_logits)_D · C(D)/C_SAH`, which handles near-ties without a hard label;
   - per-node cost-aware axis/offset loss, masked to the nodes that exist under the labelled D*;
   - optional hard-CE auxiliary;
   - all weights come from a config and are swept, not hand-fixed.
5. **Runtime:** `DepthPlanePredictor` decodes the ONNX outputs and calls `BuildWithSplitTree` (forced planes at each present node, SAH below). It plugs into `DynamicPartitionController` as another `SplitPredictor` source with its own slot. The controller gains a tree-producing path; the root-only path stays bit-identical.
6. **Evaluation (the only valid proof):** on held-out views, per distance shell and pooled, report mean C/C_SAH for:
   - (a) Model 3;
   - (b) the oracle D* tree;
   - (c) the best fixed depth with oracle planes;
   - (d) the best fixed depth with the best constant planes;
   - (e) Model 1 root-only;
   - (f) SAH;
   - (g) random budget.
   It also reports inference + rebuild time per view, and the end-to-end frame-path cost via `runtime-inference-replay-runner` (vs SAH on the same rays and camera paths).

### 1.3 Non-Goals
- No change to the Model 1 / Model 2 contracts or files.
- No oriented/free planes at inner nodes in v1 (axis family per node). Add families per node after `multi-level-mixed-family-labels` lands, as a separate config, never a silent switch.
- Not the recursive shared-weights model (`recursive-node-wise-predictor`); that is compared against, not merged.

## 2. Architectural Principles & Golden Rules
1. **Audit before training:** a `nosp_headroom_audit`-style pre-check on `.nospdp` compares the oracle (D*, planes) against the best fixed depth (oracle planes) and the best fixed (depth, planes). If the per-view depth choice gains < the 1 % threshold over the best fixed depth on every shell, the depth head is pointless and the report says so before any training.
2. **One scorer, near-first child order:** the same profiler and kernel as the labeler; the forced-SAH-root parity precondition must hold.
3. **Fingerprint chain:** dataset → run manifest → ONNX metadata → predictions → eval report, with exit 4 on a mismatch (reuse `dataset-fingerprint-chain`).
4. **Zero allocation in the runtime decode + build path** after warm-up (preallocated output tensors, arena-backed `BuildWithSplitTree`); the existing controller budget of ≤ 2 copy-out allocations is documented, not hidden.
5. **RAII ONNX session** through the existing `OnnxRuntimeBridge`; `nosp::neural` namespace for the predictor, `nosp::spatial` for the labeler/builder.
6. **Oracle parity:** every tree produced from predictions returns the same closest hits as brute force; predictions change cost, never correctness.
7. **No claim beyond what was measured:** results are stated per mesh, per distance shell, per λ.

## 3. Already-Implemented / Baseline State
- `HierarchicalLabeler` (depth 1–3, greedy, per-viewpoint footprint budget), `HierarchicalDatasetExporter` / `NOSPHIE` v1 (C++ only; the Python reader is open: `hierarchical-dataset-python-reader`).
- `SplitConstrainedBuilder::BuildWithSplit` (root only); the child-slot contract is fixed and tested.
- Model 1 trunk / Fourier lift / composite losses (`tools/training/nosp_train/model1_architecture.py`, `losses.py`); `onnx_provenance.py`; `nosp_eval` with baseline rows; `nosp_headroom_audit`.
- `DynamicPartitionController` with `SplitPredictor` slots (Model1, Model2), `OnnxSplitPredictor`, `Model2LUTPredictor`.
- Prerequisite data: `multi-distance-orbit-sampling` (open), `hierarchical-collector-integration` (open).

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
- **Stage 1, Item 1:** ✅ DONE. `DepthBudget` is folded into `DepthPlaneLabel` (`costByBudget[4]` + `planesByBudget[4]` + `bestBudgetByLambda[5]`); `LabelNode` became `DepthPlaneNode` with a fixed 153-entry `std::array` cost vector. Symmetric mode only (K = 4): the per-side alternative was dropped because idea 07 (`asymmetric-split-depth-experiment`), its only evidence, is a stub whose `run_flow.py` FABRICATES its numbers (`near_advantage = np.where(...)` is a hand-written constant, not a measurement). Claiming asymmetry from that would violate plan §1.3/§5. `budgetMode` is in the header so per-side can land later without a format break.
- **Stage 1, Item 2:** ✅ DONE. `DepthPlaneLabeler::{LabelViewpoint, LabelViewpointWithCachedRays, BestBudget, RecomputeBestBudgets, PlanesForBudget}` in `include/nosp/spatial/DepthPlaneLabeler.hpp` + `src/spatial/DepthPlaneLabeler.cpp`.
- **Stage 1, Item 3:** ✅ DONE. `.nospdp` v1 in `include/nosp/spatial/DepthPlaneDatasetFile.hpp` + `src/spatial/DepthPlaneDatasetFile.cpp`: 64-byte header, 628-byte node record, 4468-byte record, CRC32, strict read validation, provenance sidecar with `"complete": true` last. Python mirror: `tools/training/nosp_depthplane_schema.py` (asserts the same sizes).
- **Stage 1, Item 4:** 🔴 NOT IMPLEMENTED. ONNX contract frozen in the contract doc §4 (`camera_pose [B,7]` → `depth_logits [B,4]`, `node_axis_logits [B,7,3]`, `node_offset [B,7]`, `node_present [B,7]`); no exporter exists yet.
- **Stage 1, Item 5:** ✅ DONE. `SplitConstrainedBuilder::BuildWithSplitTree` + `PlaneNode` (node-local `{axis, t, present}`, so a label replays at runtime without world-space bounds). The `EmitSubtree` SAH cascade was extracted into a lambda so a degenerate FORCED node falls back to SAH **in place** (keeping the subtree) instead of being demoted to a leaf — the root-only path's single-leaf fallback is unchanged and still pinned by `BuildWithSplit`'s own tests. `BuildConfig` gained `minTriangleRatio` so the builder rejects the same skewed planes the labeler rejected.

### Stage 2: Core Algorithm & Implementation
- **Stage 2, Item 1:** ✅ DONE. One greedy pass at `maxBudget` (via the existing `HierarchicalLabeler` machinery, with `minDepth = maxDepth = maxBudget` so the FOOTPRINT CLAMP cannot pre-decide the very choice the model is meant to learn), then the tree is remapped from the labeler's DFS-preorder into the FULL-BINARY-TREE slot table (node `s` → children `2s+1`, `2s+2`), which is what makes budget `D`'s forced set the prefix `{0 .. 2^D-2}`. Then **K independent builds and K measurements** — mandatory, not an optimization: a depth-3 tree with a forced prefix does not cost the same as a tree whose levels above `D` are untouched pure SAH.
- **Stage 2, Item 2:** ✅ DONE (as `nosp_depthplane_datagen`, not `--emit-depthplane` on the flat collector: the depth label's record type, threads and file format are distinct enough that bolting it onto the `.nospds` writer would have meant two formats in one tool). `std::thread` pool + view-ordered emission so the output is byte-identical regardless of thread count; provenance sidecar; `--mesh`/`--views`/`--rays`/`--seed`/`--radius-scales`/`--max-budget`/`--threads`.
- **Stage 2, Item 3:** ✅ DONE. `nosp_headroom_audit --depthplane` (`src/spatial/DepthPlaneAudit.cpp`), writing `.md` **and** `.json`, per shell and pooled, for every λ in the grid; exit 5 = NOTHING TO LEARN. **Result: pending a `full` run.** The first G1 numbers are withdrawn (B1 slot-side bug). The λ > 0 baseline (B2) and the shell-grouping tolerance were also fixed. The quick smoke run after the fixes is not a verdict: best fixed D = 3 at 0.936 × SAH; per-view gain ≤ 0.66 %.
- **Stage 2, Item 4:** 🔴 NOT IMPLEMENTED (`train_model3.py`, `model3_depth_plane.py`, configs).
- **Stage 2, Item 5:** 🔴 NOT IMPLEMENTED (`export_model3_onnx.py`).
- **Stage 2, Item 6:** 🔴 NOT IMPLEMENTED (`DepthPlanePredictor`).
- **Stage 2, Item 7:** 🔴 NOT IMPLEMENTED (`nosp_eval --depthplane`).

### Stage 3: Verification, Parity & Benchmarking
- **Stage 3, Item 1:** 🟡 PARTIAL. `tests/spatial/test_depth_plane_labeler.cpp` exists and PASSES (**3696 checks, 0 failures** after the 2026-10-09 B1 fix, registered as CTest `depth_plane_labeler`). New rows: replay (D = 2 children own exactly the triangles the labeler measured — this row fails 244 checks against the old mapping); prefix on 64 real bunny labels; argmin on 64 real bunny labels; bit-exact D = 1; audit λ consistency. It covers `budget_prefix_property`, `label_argmin_with_lambda`, `depth0_equals_sah`, `depth1_equals_root_only`, `build_with_split_tree_contract` (4 sub-cases incl. the R7 every-triangle-once sweep over all four budgets) and a bit-exact `dataset_roundtrip` including +infinity and CRC-corruption refusal. `tests/neural/test_depth_plane_predictor.cpp` and `tools/training/tests/test_model3_depth_plane.py` do not exist (their subjects are unimplemented).
  - Regression evidence for the builder change: `nosp_builder_tests` PASS 466 checks, `nosp_hierarchical_label_tests` PASS 4455 checks, `nosp_evaluator_tests` PASS 575 checks — including "forced-sah-root parity: 24/24 (+n) and 24/24 (-n) poses reproduce SAH exactly".
- **Stage 3, Items 2–4:** 🔴 NOT IMPLEMENTED (no predictor to guard, no predicted trees to check parity for, no replay runner).

#### Heightened Test Protocol
| HTP | Test | Exact assertion |
|---|---|---|
| U | `budget_prefix_property` | the tree of budget D is a preorder prefix of budget D+1's tree for every D (symmetric mode), on 16 bunny views × 3 shells |
| U | `label_argmin_with_lambda` | for λ in the grid, D* = argmin(C(D)/C_SAH + λ·planes(D)), checked against a brute recomputation on every record of a 64-view fixture |
| G | `depth0_equals_sah` / `depth1_equals_root_only` | budget 0 cost == C_SAH exactly; budget 1 cost == the `OptimalSliceEvaluator` root-only best cost exactly (same rays) |
| U | `build_with_split_tree_contract` | forced planes appear at their preorder nodes with near-first slot order; absent nodes fall back to SAH; equals `BuildWithSplit` when only the root is present |
| N | `contract_validation` | missing ONNX output, wrong shapes, `node_present` inconsistent with depth → load refused with the tensor named |
| N | `unbound_model_refused` | an ONNX without `nosp.dataset_sha256` → runtime refuses (exit / error), never a fallback |
| G | `audit_before_training` | `train_model3.py` refuses to start when the `.nospdp` audit verdict is NOTHING TO LEARN for every λ, unless `--force-train` is given and recorded in the manifest |
| G | `oracle_parity_predicted_trees` | closest hits identical to brute force for 64 predicted trees |
| U (py) | `heads_and_masks` | output shapes; offsets in [0.1, 0.9]; loss terms ignore absent nodes (gradient 0 on masked nodes) |
| U (py) | `expected_cost_depth_loss` | equals the analytic Σ p_D·C(D) on a hand-built batch |
| D | `deterministic_training_and_export` | same seed → identical metrics (tolerance 1e-6) and an identical ONNX graph hash |
| I | `full_chain_depthplane` | bunny 3 shells × 32 views → `.nospdp` → audit → train 1 epoch → export → eval: provenance MATCH, all rows (a)–(g) present |
| E | `depth_plane_eval/REPORT.md` | full run: ≥ 6 shells × ≥ 1,000 directions × 3 seeds × 3 splits × λ grid, per-shell and pooled tables, and runtime replay numbers |

## 5. Definite Acceptance Criteria
- Every HTP row passes; `pipeline_e2e` passes on the closing commit.
- **Go/no-go gate 1 (before training):** the `.nospdp` audit shows the per-view depth choice gaining ≥ 1 % mean C/C_SAH over the best fixed depth (oracle planes) on ≥ 2 distance shells for some λ in the grid. Otherwise the negative result is recorded and training does not start.
- **Success criterion (after training, held-out views, 3 seeds, mean ± std):** Model 3 beats (i) SAH, (ii) the best fixed (depth, planes), and (iii) Model 1 root-only, each by ≥ 0.5 % mean C/C_SAH on the pooled shells, and in the runtime replay its per-frame cost including inference + rebuild time is below SAH's on the scripted paths.
- Inference < 0.1 ms on CPU (M3 gate); decode + `BuildWithSplitTree` latency reported (no gate until measured).
- If any criterion fails, the report records it with numbers. A negative result is a valid outcome of this entry.
