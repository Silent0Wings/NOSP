# Implementation Plan: Inference Cache Layer (precompute model answers into a pose-keyed lookup)

**Feature Name:** `inference-cache-precompute`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, section K (entries `inference-cache-interface`, `batch-inference-precompute`, `cache-heatmap-store`, `offline-bake-tool`, `cache-vs-live-parity-gate`, `cache-interpolation-and-hysteresis`); mirrored in `.ignore/todo/todo_models_ml.md` and `.ignore/todo/todo_spatial_splitting.md`
**Depends on:** `dynamic-partition-controller` (partial), `prediction-cache`, `onnxruntime-runtime-bridge`, `orbit-rig` (existing), `cached-partition-buckets` and `plane-validity-radius-heatmap` (planned heat-map / cache items this builds on), `runtime-inference-replay-runner`
**Target Files:**
- `include/nosp/neural/InferenceCache.hpp`, `src/neural/InferenceCache.cpp` (new: `InferenceCache` seam, no-op cache, pose-keyed store)
- `src/neural/DynamicPartitionController.cpp` (lookup-first refit; live predictor only on a miss outside the band)
- `include/nosp/neural/OnnxRuntimeBridge.hpp`, `src/neural/OnnxRuntimeBridge.cpp` (batched input variant of `RunInference`)
- `src/tools/InferenceCacheBakeMain.cpp` (new: offline bake CLI)
- `tests/neural/test_inference_cache.cpp`, `tests/neural/test_inference_cache_parity.cpp` (new)
- `CMakeLists.txt`

**Architectural References:** the existing `SplitPredictor` seam (`DynamicPartitionController.hpp:68-80`) and `ModelSource` enum (`:88-92`), both unchanged. `tools/training/export_predictions.py` (fingerprint rule `train_dataset_sha256`).

---

## 1. Context

The directive (user, 2026-10-08): keep the whole existing system as is. Per-query inference adds latency on every refit, and the gain it buys is small and view-dependent, so amortise the cost. Train the models as already planned, run them over a dense pose grid at startup (or offline), store the answers in a heat-map-style lookup, and let runtime do only a table lookup. Live inference is kept only as a fallback for poses outside the cached band.

The motivation is qualitative. No numeric benefit is claimed in this plan.

### 1.1 Current state (verified)
- `DynamicPartitionController::Refit` makes one `[1, dim]` ONNX call per refit (`src/neural/DynamicPartitionController.cpp:143-288`). `ShouldRefit` gates it on fixed thresholds (0.25 position, 3° rotation, `.hpp:142-143`).
- There is no batched predict and no precompute path in C++. `tools/training/export_predictions.py` is the only bulk predictor, and it is offline, PyTorch-based, and writes held-out CSVs.
- `PredictionCache` (128 slots, quantised pose key) is used only by `InferenceRebuildModel`, and it is never filled from a prediction.

### 1.2 Decisions (user, 2026-10-08)
| Question | Decision |
|---|---|
| Relation to heat-map items | **Build on** `cached-partition-buckets` and `plane-validity-radius-heatmap`. Do not duplicate their retention matrix, region map or `.nospvrm` / `.nospbkt` formats. |
| Scope | **Startup batch precompute** into a lookup table. The offline bake is a secondary entry. |
| Motivation | Qualitative only. No repo-measured figure is cited. |

---

## 2. Design

### 2.1 Interface
`InferenceCache` sits in front of `SplitPredictor`:

- `Lookup(pose) -> SplitPrediction` returns a hit, a miss, or out-of-band. Out-of-band means the radius was clamped.
- `Populate(predictor, poseSet)` fills the store by calling the batched predictor once per grid pose.
- Counters: hits, misses, out-of-band.

`DynamicPartitionController::Refit` consults the cache first. It calls `predictor->Predict` only on a miss outside the band. The existing sanitisation (`:199-226`) is applied to populated values too, so cached and live answers pass the same rules.

### 2.2 Batched predictor
- Dynamic-batch input variant of `OnnxRuntimeBridge::RunInference`. The export already uses a dynamic batch dimension (`tools/training/train_model1.py`).
- Pose grid: `OrbitRig` poses (relaxed-Fibonacci × `RadiusMode::Shells`), encoded by `PoseTensorEncoder`.

**Open confirmation (blocks Stage 1 Item 2):** input width. The Model 1 ONNX takes 7 raw features with the Fourier lift inside the graph. The C++ encoder feeds 12 or 28 features. Populate must not feed the wrong width. Settle this first, with a contract test.

### 2.3 Store and heat map
- Keyed by pose (orbit direction × radius band), as a cube-map LUT in the same spirit as `cached-partition-buckets`.
- File header carries the dataset and model fingerprint. A stale fingerprint is refused, as `export_predictions.py` already does with `train_dataset_sha256`.
- Heat map per cell: best split, margin, retention. Rendered per model.

### 2.4 Offline bake
`nosp_inference_cache_bake` runs the same populate path and writes the store, so it can ship with the asset. A baked file must match an in-process populate bit-for-bit.

---

## 3. Stages

**Stage 1 (runtime seam, no store yet)**
- Item 1: `inference-cache-interface`: seam + no-op cache. The no-op path must be bit-equal to today's refit.
- Item 2: `batch-inference-precompute`: after the input-width question is settled.

**Stage 2 (store, parity, bake)**
- Item 1: `cache-heatmap-store` (depends on `cached-partition-buckets` and `plane-validity-radius-heatmap` landing their formats).
- Item 2: `offline-bake-tool`.
- Item 3: `cache-vs-live-parity-gate`.

`cache-interpolation-and-hysteresis` is an open question, decided by the parity gate, and has no stage yet.

---

## 4. Test Plan (HTP)

| Code | Test |
|---|---|
| G | No-op cache == baseline refit; batched == per-pose `Predict` on the same poses; sanitisation shared; fingerprint mismatch refused |
| U | Hit / miss / out-of-band counters; clamp counted as out-of-band; cube-map cell indexing; grid order; empty batch refused |
| N | Input-width mismatch refused with the contract error; unbound cache and unbound predictor both refused |
| D | Populate is thread-invariant; store is byte-identical across runs |
| I | Populated cache matches live inference on cached poses |
| V | Smoke: `nosp_inference_cache_bake --smoke` |
| E | Startup populate timing; heat-map artifact per model; parity report |

---

## 5. Verification

1. Stage 1 Item 1: build with the no-op cache and run `test_dynamic_partition_controller` unchanged. It must pass with no edits to its expectations.
2. Stage 1 Item 2: `test_inference_cache` batched-vs-per-pose parity, plus the input-width contract test.
3. Stage 2: `test_inference_cache_parity`. The gate is recorded as PASS, FAIL with numbers, or NOT APPLICABLE when no model is loaded. Lookup must be zero-allocation.
4. Startup populate time recorded for each grid size.
5. Docs-only check for this plan: `node .ignore/scripts/todo-entries.mjs open --file todo.md --top --stats`.
