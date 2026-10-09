# Implementation Plan: Recursive Node-Wise Predictor (Version 2 shared node model)

**Feature Name:** `recursive-node-wise-predictor`
**Plan Status:** 🔵 In Progress
**Playground:** `playground/09_recursive_node_wise_predictor/` (governed by `playground/PLAYGROUND_RULES.md`)
**Interface contract (frozen):** `playground/09_recursive_node_wise_predictor/CONTRACT.md`
**Backlog entry:** `.ignore/todo/todo.md` → `recursive-node-wise-predictor`
**Spec:** `.ignore/Spatial partitioning/view_conditioned_parameter_predictor.md` §4.2

**Target Files**

| Path | Status | Role |
|---|---|---|
| `include/nosp/neural/RecursivePredictor.hpp` | new | public contract + composite cost kernel |
| `src/neural/RecursivePredictor.cpp` | new | batched per-level ORT inference, unrolled graph |
| `tests/neural/test_recursive_predictor.cpp` | new | CTest `recursive_predictor` |
| `tools/bench/hier_datagen.cpp` | new | `nosp_hier_datagen` CLI → `NOSPHIE` v1 `.hier` trees |
| `tools/bench/recursive_eval.cpp` | new | `nosp_recursive_eval` CLI → per-view measured costs (JSON) |
| `tools/training/nosp_hier_schema.py` | new | numpy mirror of `NOSPHIE` v1 (backlog: `hierarchical-dataset-python-reader`) |
| `tools/training/nosp_hier_features.py` | new | node-feature schema (sub-task `node-feature-schema`) |
| `tools/training/nosp_train/models_recursive.py` | new | shared step model + per-level batched forward + ONNX export |
| `tools/training/train_recursive_predictor.py` | new | training entry point (seeds, held-out views) |
| `tools/training/eval_recursive_predictor.py` | new | gate evaluation and report |
| `tools/training/tests/test_hier_schema.py`, `test_models_recursive.py` | new | pytest coverage |
| `playground/09_recursive_node_wise_predictor/scripts/run_flow.py` | new | the flow (`Pipeline` declaration) |
| `CMakeLists.txt` | edit | register the two new CLIs and the new test target |

---

## 1. Problem Statement & Scope

### 1.1 Problem

`OptimalSliceEvaluator` and `HierarchicalLabeler` produce ground truth for a
**single root split** and for a **greedy top-down tree** respectively, and Model 1
learns only the former. Nothing in the repository learns the *tree*: there is no
model that takes a node's local geometry plus the camera and proposes that node's
split, no path from `NOSPHIE` trees into Python, and no way to compare a depth-2
learned tree against the single-split baseline under one cost measure.

### 1.2 Scope (three directive sub-tasks plus the entry's Done-when)

* `node-feature-schema`: local AABB, primitive count, centroid, covariance, PCA
  axis, projected screen size — one frozen feature order, mirrored in both
  languages (`CONTRACT.md` §3.3).
* `recurrent-hidden-state`: `h_child = f(h_parent, g_local, v_cam)` with the
  recursion **unrolled to a fixed max depth** so the ONNX graph is shape-static
  and deterministic.
* `batched-node-inference`: **one ORT `Run` per tree level** over the level's
  node batch, never one call per node.
* `depth-latency-budget`: total CPU inference for `D = 4` measured `< 0.2 ms`.
* Done-when: **depth-2 recursive cost strictly lower than the single-split root
  model on held-out views.**

### 1.3 Non-Goals

* `hierarchical-collector-integration` (thread-count-invariant `.hier` emission
  from the `BatchDataCollector` pool) stays a separate backlog entry; the new
  `nosp_hier_datagen` CLI is single-threaded and deterministic.
* World-space **oriented** splits are Idea 16's family; this entry's label space
  is the axis family the labeler already exports.
* No change to the frozen flat v2 record (`nosp_schema.py`, `kDatasetSchemaVersion = 2`)
  and no version bump of `kHierDatasetVersion = 1`: the 64/52/684 `NOSPHIE` layout
  is read as-is.
* No Raylib demo/HUD work.

---

## 2. Architectural Principles & Golden Rules

1. **One cost measure.** `C = ct * boxTests + ci * triTests` (`TraversalKernel.hpp`)
   is the only number any comparison in this flow may use. `RecursiveTreeCost`
   simulates it directly and must reproduce the shipped profiler on a forced root
   split to within 1e-4 — that parity test is non-negotiable.
2. **The model proposes, the deterministic tree does the rest.** The predictor
   emits `(axis, t)` per node; `BuildPredictedTree` enforces the structural
   guarantees (valid offsets, node-count ceiling, leaf fallback on a degenerate
   split) — it never generates topology.
3. **Batched, never per-node.** One forward pass per level is an *interface*
   property: the exported graph takes the whole level's batch and gathers
   `h_parent` internally.
4. **Static shapes for ONNX.** Unrolled to `levels`, fixed batch `N = 15` (`D = 4`),
   no dynamic axes; the C++ side validates names/shapes/dtypes and fails fast.
5. **Measured or absent.** Every number in a report comes from the tool that
   measured it in this repository. No extrapolation, no "expected" figures.
6. **Zero allocation on the inference path**, RAII for the ORT session, headless
   everywhere (`.agents/AGENTS.md` invariants 1 and 3).
7. **Reuse in place.** Shared engine code and `_shared` stages are used where they
   exist; nothing is copied into the idea folder.

---

## 3. Already-Implemented / Baseline State

* `HierarchicalLabeler` (`include/nosp/spatial/HierarchicalLabeler.hpp`): greedy
  top-down preorder label trees, `appliedDepth ∈ [1, 3]`, 153-candidate axis
  family, per-node `(axis, t, cost, sahCost, headroomPct, triCount, rayCount)`.
* `HierarchicalDatasetFile` (`NOSPHIE` v1): 64-byte header / 52-byte view /
  684-byte node records, CRC-protected, strict reader with actionable errors.
* `OptimalSliceEvaluator`: the frozen 153-entry root cost vector and the
  `ct * boxTests + ci * triTests` measure through `ViewpointMetricProfiler`.
* `MeshSplitter::ClassifyTriangles` / `ValidateSplit`, `SplitPlane::AxisAligned`:
  the classification and degeneracy rules every level must share.
* Python: `nosp_schema.py` (flat v2 mirror), `nosp_train` torch package
  (Model 1 trainer/exporter, ONNX contract tests), `tools/training/.venv`.
* Playground: `_shared/pipeline.py`, `_shared/stages.py`, `_shared/flow_common.py`;
  `09_recursive_node_wise_predictor/run_all.bat` already wired to `scripts/run_flow.py`
  and currently exits 3 via `stub_verdict.py`.
* **Missing today (this plan creates it):** any `.hier` producer CLI, any Python
  reader for `NOSPHIE`, any recursive model, any C++ recursive predictor, and any
  batch-inference latency measurement.

---

## 4. Staged Implementation Breakdown

### Stage 1 — Contracts, cost kernel and data path

* **Stage 1, Item 1:** `include/nosp/neural/RecursivePredictor.hpp` — `NodeSplit`,
  `PartitionTree`, `RecursiveTreeCost`, `BuildPredictedTree`, `NodeFeatures`
  (24), `CameraFeatures` (12), `RecursivePredictor` (`Load`, `StepLevel`,
  `Predict`, `MeasureLatency`), all exactly as `CONTRACT.md` §2.2 freezes them.
* **Stage 1, Item 2:** `src/neural/RecursivePredictor.cpp` — cost kernel by direct
  simulation over `HierarchicalLabeler::FilterRaysToBox` semantics + the frozen
  `ct`/`ci` weights; allocation-free scratch reserved on first use.
* **Stage 1, Item 3:** `tools/bench/hier_datagen.cpp` — `nosp_hier_datagen`
  (frozen CLI in `CONTRACT.md` §2.3) writing `NOSPHIE` v1 trees from the canonical
  bunny orbit, reusing `OrbitRig` so poses match `nosp_datagen`, plus the
  deterministic 3-view/8-node `--fixture` payload for the cross-language test.
* **Stage 1, Item 4:** parity test — `RecursiveTreeCost` on a single forced root
  split must match `ViewpointMetricProfiler::ProfileViewpoint(BuildWithSplit(...))`
  within 1e-4; determinism test — identical inputs, byte-identical `.hier`.

### Stage 2 — Python schema, features and the recursive model

* **Stage 2, Item 1:** `tools/training/nosp_hier_schema.py` — packed dtypes with
  64/52/684 `itemsize` asserts, `load_hier_dataset` in the C++ reader's exact
  validation order, actionable `ValueError`s (closes
  `hierarchical-dataset-python-reader`'s three sub-tasks).
* **Stage 2, Item 2:** `tools/training/nosp_hier_features.py` — triangle-subset
  reconstruction by centroid classification with a `triCount` assertion per node,
  the 24-float local feature vector and 12-float camera vector in the frozen order.
* **Stage 2, Item 3:** `tools/training/nosp_train/models_recursive.py` —
  `RecursiveNodeModel` (hidden 64, root embedding, axis/t/is_leaf heads),
  `BatchedRecursiveForward` (one gather + one MLP per level), `export_onnx`
  (opset 17, unrolled, static shapes, `metadata_props` per `CONTRACT.md` §4).
* **Stage 2, Item 4:** `tools/training/train_recursive_predictor.py` — held-out
  view split, supervised imitation of the labeler's `(axis, t, is_leaf)`, one
  `[recursive] run dir:` line per seed, `model.onnx` + `metrics.json` + `run.json`.
* **Stage 2, Item 5:** `tools/training/tests/` — `test_hier_schema.py`
  (itemsize asserts, corruption matrix, cross-language fixture round-trip incl.
  `+inf` leaf costs) and `test_models_recursive.py` (per-level batching equals a
  per-node loop; ONNX export contract; deterministic re-export).

### Stage 3 — C++ runtime, latency budget and the gate

* **Stage 3, Item 1:** `RecursivePredictor::Load/StepLevel/Predict` on
  `OnnxRuntimeBridge` with pre-created input/output `Ort::Value`s over persistent
  buffers (no allocation after warm-up) and a deterministic mock step when
  `NOSP_HAVE_ONNXRUNTIME` is false.
* **Stage 3, Item 2:** `MeasureLatency(levels = 4)` — sub-task
  `depth-latency-budget`; the suite asserts P99 `< 0.2 ms` and prints the measured
  value.
* **Stage 3, Item 3:** `tools/bench/recursive_eval.cpp` — `nosp_recursive_eval`
  loads a `.hier` view, the exported `model.onnx`, predicts a depth-`L` tree,
  measures `depth-2` and `depth-1` costs with `RecursiveTreeCost` over that view's
  ray grid, and prints one JSON object per view (fields frozen in `CONTRACT.md` §3.6).
* **Stage 3, Item 4:** `tools/training/eval_recursive_predictor.py` — aggregates
  the per-view JSON into `reports/recursive_gate_summary.md` with `meanRatio`,
  `viewsImproved`, `axisAccuracy_holdout`, `latencyP99_us_D4` and the
  `GATE: PASS|FAIL` line; exit 0/1 mirrors the gate.
* **Stage 3, Item 5:** `CMakeLists.txt` registration for `nosp_hier_datagen`,
  `nosp_recursive_eval` and CTest `recursive_predictor`.

### Stage 4 — The playground flow

* **Stage 4, Item 1:** `scripts/run_flow.py` — `Pipeline` with stages
  `datagen → hier_datagen → audit → train → eval → summary`, reuse of
  `S.datagen` / `S.headroom_audit` / `S.run_script`, one deciding stage, gate
  string frozen in `CONTRACT.md` §5, `--quick` = 6 views / 8 rays / 2 epochs.
* **Stage 4, Item 2:** `README.md` (idea, gate, how to run, latest full result)
  and the `run_all.bat` path already present.
* **Stage 4, Item 3:** full run, `verdict.json` written, result recorded in the
  README and the backlog entry.

### Stage 5 — Backlog & documentation sync

* **Stage 5, Item 1:** tick the four sub-tasks and the entry's Done-when state in
  `.ignore/todo/todo.md` and add the mirrored entry to
  `.ignore/todo/todo_spatial_splitting.md`; record the measured gate numbers.
* **Stage 5, Item 2:** update `playground/README.md`'s status row for
  `09_recursive_node_wise_predictor`.
* **Stage 5, Item 3:** close `hierarchical-dataset-python-reader` if its three
  sub-tasks are met by Stage 2, Item 1 (and note the new `nosp_hier_datagen`
  producer where the follow-up `hierarchical-collector-integration` is described).

---

## 5. Definite Acceptance Criteria

1. `cmake --preset release && cmake --build --preset release` is clean under
   `/W4 -WX`, and `ctest --test-dir build -C Release --output-on-failure` is green
   including the new `recursive_predictor` test.
2. `tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/` is
   green (baseline 121 passed / 3 skipped plus the new tests).
3. `RecursiveTreeCost` matches the shipped profiler within 1e-4 on a forced root
   split (the gate metric *is* the repository's metric).
4. `nosp_recursive_eval` performs **one ORT `Run` per level** and `MeasureLatency`
   reports a measured `D = 4` P99 below `0.2 ms` (or the plan records an honest
   negative result with the measured value).
5. `run_all.bat --quick` completes and writes
   `_output/09_recursive_node_wise_predictor/quick/verdict.json` with
   `"mode": "quick"`; a full run writes the `full/` verdict with
   `meanCostRatio_d2_d1`, `viewsImproved`, `viewsTotal`, `axisAccuracy_holdout`,
   `latencyP99_us_D4`.
6. The gate decision is the measured depth-2 vs depth-1 cost ratio on held-out
   views: PASS only when `mean ratio < 1.0`; a negative result is reported as
   FAIL, never re-worded.
7. The frozen contracts are untouched: `nosp_schema.py` byte-identical,
   `kHierDatasetVersion = 1`, 64/52/684 record layout unchanged.
8. Zero mutating git commands; all comments/assertions/docs in English.

---

## 6. Verification Checklist (executed at the end of every stage)

```
cmake --preset release
cmake --build --preset release
ctest --test-dir build -C Release --output-on-failure
tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/
playground\09_recursive_node_wise_predictor\run_all.bat --quick
```
