# NOSP Master Goal Execution Tracker (`goal_execution_tracker.md`)
> Autonomous Execution Dashboard for the 15 Modular Engine Tasks
> Operating Rules: [.agents/AGENTS.md](file:///c:/Users/silent/Github/NOSP-/.agents/AGENTS.md) | Protocols: [.agents/execute_prompt.md](file:///c:/Users/silent/Github/NOSP-/.agents/execute_prompt.md)

---

## Executive Progress Dashboard

| Stage | Task ID | Domain | Status | Tests | Parity / Alloc |
|---|---|---|:---:|:---:|:---:|
| **Stage 1** | `benchmark-scenario-suite` | Benchmark | 🟢 Completed | 6,863 checks | Passed |
| **Stage 2** | `metrics-telemetry-collector` | Benchmark | 🟢 Completed | 22 checks | Zero-Alloc |
| **Stage 3** | `renderdoc-capture-validation` | Benchmark | 🟡 Reopened 2026-11-04: hook code only, no capture exists | 9 checks | Safe Fallback |
| **Stage 4** | `performance-acceptance-gate` | Benchmark | 🟢 Completed | 19 checks | Parity Gate |
| **Stage 5** | `split-temporal-stabilizer` | Neural Runtime | 🟢 Completed | 31 checks | Zero-Alloc |
| **Stage 6** | `prediction-cache` | Neural Runtime | 🟢 Completed | 23 checks | Zero-Alloc |
| **Stage 7** | `model-hot-reload` | Neural Runtime | 🟢 Completed | 7 checks | Atomic Swap |
| **Stage 8** | `viewpoint-coverage-radar` | Render HUD | 🟢 Completed | 94 checks | Passed |
| **Stage 9** | `raylib-instanced-renderer` | Render Engine | 🟢 Completed | 220 checks | Zero-Alloc |
| **Stage 10** | `interactive-viewer-templates` | Render Presets | 🟢 Completed | 15 checks | Presets Ready |
| **Stage 11** | `nosp-neural-index` | Spatial Index | 🟡 Parity only: **no network inside** | 1,014 checks | 100% Oracle Parity (dominant-axis heuristic; see `neural-index-real-predictor`) |
| **Stage 12** | `tinybvh-backend` | Spatial Index | 🟢 Completed | 806 checks | 100% Oracle Parity |
| **Stage 13** | `model1-generalizer-trainer` | ML Training | 🟡 **Loss Validated claim NOT reproduced on corrected labels (re-measured 2026-10-09)** | 4 tests | **0.95 → 0.82-0.85 ceiling on `bunny_dataset_5000.nospds`, confirmed by kNN** |
| **Stage 14** | `offline-headroom-evaluator` | Headroom Eval | 🔴 **M2 FAIL (re-measured 2026-10-09, unconfounded)** | 29 checks | **η −3.88±1.78 / −2.84±0.56 vs 0.85 (3 seeds, multi-distance bunny)** |
| **Stage 15** | `ablation-study-matrix` | ML Ablations | 🟢 Completed | 3 tests | Matrix Generated |

**Total Progress:** 15 / 15 Stages Completed (100.0%)

> **⚠ 2026-10-06 — "15/15 stages" is NOT "the goal is done."** These are *implementation* stages, not the project's *milestone gates*. Against `todo.md`'s M0–M4: **M0 ✓, M1 🔴 REOPENED, M2 🔴 FAIL — unattributable (evaluated 2026-10-06, mean η −3.3088 interleaved / −0.2889 cap-holdout vs the 0.85 gate), M3 ✗ not started, M4 ✗ not started.** Several stage rows were previously marked green before the backing code existed — see the audit note on Stage 14. Treat this table as build status only.

> **⚠ 2026-10-06 (implementation session), measurement correction:**
> - **Every forced-root cost label measured before today was biased** (`forced-root-child-order-bias`: the forced root put the upper side in the kernel's near slot; SAH's own partition forced through the builder measured +20.14 % over SAH). This is fixed and pinned by a regression test.
> - **What the fix invalidates:** the M2 reports (Stage 14), the Model 1 training results (Stage 13 "Loss Validated" was validated against biased labels) and the ablation matrix (Stage 15) all rest on those labels.
> - **New canonical M1 dataset:** `bunny_dataset_5000.nospds`, real bunny, SHA-verified, fixed builder (CRC `0x07DC831A`).
> - **Headroom audit on it:** **NOTHING TO LEARN** for the axis-root family. The oracle beats SAH by 0.686 %; the best constant cell (Y, t=0.44) is 1.00013 × SAH.
> - **Milestones now:** M1 is re-satisfiable on the bunny (pending the `pipeline_e2e` closing check). M2 is **not testable for the axis family on the bunny** at the 1 % threshold; the next step is the split-family audit (`split-family-registry` → `family-comparison-report`).


> **⚠ 2026-10-09 (later) — Stage 13's "Loss Validated" claim confirmed invalid on corrected labels; the 0.9507 historical number is resolved, not a mystery.** Diagnosing the M2 FAIL above (`model1-multidistance-accuracy-collapse`) led to re-running Stage 13's own exact config/seeds on the current `bunny_dataset_5000.nospds`: **0.81 ± 0.016 axis accuracy, not 0.9507 ± 0.0025.** Traced to source: the 20+ runs that produced 0.9507 (e.g. `.ignore/training_runs/model1_generalizer_20261002-211128/`) all trained on `m1_dataset_5000.nospds` — a different, pre-bias-fix file whose 2026-10-02 content no longer exists in verifiable form — exactly the labels this tracker already flagged as invalidated on 2026-10-06 ("the Model 1 training results [were] validated against biased labels") but never confirmed by re-running. **This is that confirmation.** Ruled out as the cause (tested directly, not assumed): loss kind (`hard_ce`/`multi_task`/`expected_cost` all land at 0.81-0.82), Fourier band count, and early stopping (forcing 100 epochs finds no epoch above 0.85; train accuracy reaches 1.0000). A zero-trained-parameter kNN-in-direction-space baseline independently lands at the same 0.80-0.84 — the ceiling is a property of the corrected labels (near-tie fraction 96.6%-99.0% in every run: `bestAxis` is close to arbitrary on most views), not a fixable training bug. Full detail: `.ignore/implementation/plan_model1_multidistance_accuracy_collapse.md` §8.
>
> **⚠ 2026-10-09 — M2 re-measured, unconfounded, FAIL stands (and is now attributable).** `m2-rerun-on-bunny` executed in full on the real bunny with every 2026-10-06 confounder removed: real geometry, bound checkpoints (`fingerprint: MATCH` on every report), baseline rows, and — new this session — a genuine **multi-distance** camera dataset (`bunny_dataset_multidist.nospds`: 6 shells × 1,000 views = 6,000 records, via the new `OrbitRig` Shells mode and `nosp_datagen --radius-scales`), because the single-radius bunny dataset's own headroom audit said NOTHING TO LEARN (0.69 %) while a 2026-10-08 radius sweep showed multi-distance sampling unlocks 1.25 % headroom. Full detail: `.ignore/benchmark_results/m2_gate_bunny_summary.md`.
> - **Headroom audit on the multi-distance dataset: LEARNABLE** (oracle beats SAH by 1.231 %, best-constant by 1.246 %; `--group-by-radius` reproduces the ad-hoc sweep's pooled numbers exactly).
> - **Model 1 (3 seeds × {interleaved, cap_holdout}) FAILS both the training gates and the M2 η gate on every one of 6 runs.** Axis accuracy collapsed to 0.35–0.69 (gate > 0.90; ~0.95 on the single-radius dataset) the moment camera distance varies 20× across the dataset. Mean η: interleaved −3.88 ± 1.78, cap_holdout −2.84 ± 0.56 (population a, all held-out views; gate >= 0.85). **The trained model is worse than a fixed pose-independent split on 6/6 runs.**
> - **This is now an attributable, publishable negative result**, not an artifact of the measurement pipeline: the labels are provably learnable (headroom audit), the checkpoints are provably bound to the right dataset (fingerprint chain), and three seeds agree tightly (std << the gap to the gate). The leading hypothesis (not yet tested) is that `compute_norm_stats`'s single global position-normalization radius squashes the innermost camera shell (0.4×) to ~1/20th the feature scale of the outermost (8×) in the same 3 input dimensions the axis head reads — flagged as a risk in `plan_multi_distance_orbit_sampling.md` §6 before training, now confirmed by measurement.
> - **M2 verdict: 🔴 FAIL**, unconfounded. Closing this gate requires a feature/normalization fix for Model 1 (new work, not opened here) and a re-run against the same dataset and seeds.
> **⚠ 2026-10-06 (later), investigation:**
> - **M1 is reopened.** Its gate requires the Stanford Bunny, but every dataset ever collected came from `GenerateSyntheticScene` (`DatagenMain.cpp:223-224`: 600 triangles for the canonical v2 file, 64 for v1).
> - **The M2 FAIL cannot be attributed to the method.** It was measured on that synthetic scene, and with a checkpoint trained on the v1 file but graded on the v2 file (the run manifest recorded `dataset.exists: false`, so nothing caught it).
> - **No Stage 1–15 result has exercised a trained model at runtime.** `NeuralRuntimeDemo` uses a `StubPredictor`, `NOSPNeuralIndex` has no network, and `PredictionCache`/`SplitStabilizer`/`ShouldRefit` are wired into nothing.
> - **Remediation plan:** `todo.md` → *Real-Data Pipeline Runners & Architectural Remediation (2026-10-06 investigation)*, 19 entries, all with plans. Critical path: `orbit-repulsion-relaxation` → `bunny-ground-truth-dataset` → `dataset-fingerprint-chain` → `headroom-ceiling-precheck` → `m2-rerun-on-bunny`.

---

## Detailed Staged Breakdown

### Stage 1: `benchmark-scenario-suite`
- **Ownership:** `include/nosp/benchmark/Scenario.hpp`, `src/benchmark/Scenario.cpp`, `tests/benchmark/test_scenario.cpp`, `assets/benchmarks/scenario_manifest.json`
- [x] **Phase 1.1: Architecture & Data Structures**
  - [x] `ScenarioDefinition` struct (id, name, meshPath, instanceCount, distribution, trajectoryType, durationFrames)
  - [x] `TrajectoryType` enum (`EQUATORIAL_ORBIT`, `POLAR_CAP_HOLDOUT`, `FLY_THROUGH`, `HELICAL_SPIRAL`)
  - [x] Binary serialization record layout for camera poses with magic header
- [x] **Phase 1.2: Core Trajectory Generator & Serialization**
  - [x] Trajectory path evaluation math (smooth interpolation between waypoints)
  - [x] Binary trajectory save and load (`SaveTrajectoryBinary`, `LoadTrajectoryBinary`)
  - [x] Deterministic seeding for instance placement
- [x] **Phase 1.3: Scenario Manifest & Registry**
  - [x] Standard JSON manifest with baseline scenarios (`assets/benchmarks/scenario_manifest.json`)
  - [x] `ScenarioRegistry` parser and scenario instance instantiation
- [x] **Phase 1.4: Unit Tests & Verification**
  - [x] `test_scenario.cpp`: round-trip binary test, determinism test (same seed $\to$ byte-identical replay)
  - [x] Register test in CMakeLists.txt and verify via CTest

---

### Stage 2: `metrics-telemetry-collector`
- **Ownership:** `include/nosp/benchmark/MetricsCollector.hpp`, `src/benchmark/MetricsCollector.cpp`, `src/benchmark/BenchmarkMain.cpp`, `tests/benchmark/test_metrics_collector.cpp`
- [x] **Phase 2.1: Google Benchmark Headless Fixtures**
  - [x] Implement `src/benchmark/BenchmarkMain.cpp` targeting Google Benchmark
  - [x] `SpatialIndexBenchmarkFixture`: Parameterized over instances ($1\text{k}, 10\text{k}, 100\text{k}$)
  - [x] Isolated benchmarks for `Build()`, `Update()`, and `Query()`
- [x] **Phase 2.2: Memory & Traversal Counters Tracking**
  - [x] Node traversal and primitive intersection counters via `state.counters`
  - [x] Process working set memory measurement via Windows `GetProcessMemoryInfo`
- [x] **Phase 2.3: Tracy Profiler Zone Hooks**
  - [x] Decorate critical sections with `ZoneScopedN("Partition Query")`, `ZoneScopedN("Neural Inference")`
  - [x] Ensure macros compile to no-ops when Tracy is disabled
- [x] **Phase 2.4: Target Wiring & CTest Verification**
  - [x] Verify `nosp_benchmark` executable builds and runs headless with `--benchmark_format=json`
  - [x] Unit tests in `test_metrics_collector.cpp` validating stats collector math

---

### Stage 3: `renderdoc-capture-validation`
- **Ownership:** `include/nosp/benchmark/RenderDocHook.hpp`, `src/benchmark/RenderDocHook.cpp`, `tests/benchmark/test_renderdoc_hook.cpp`
- [x] **Phase 3.1: Dynamic RenderDoc API Loader**
  - [x] Dynamic library loading of `renderdoc.dll` without link-time dependency
  - [x] Function pointer resolution for `RENDERDOC_API_1_5_0`
  - [x] Graceful fallback when RenderDoc is not attached
- [x] **Phase 3.2: Hotkey & Programmatic Capture Trigger**
  - [x] `StartFrameCapture()` and `EndFrameCapture()` API
  - [x] In-game hotkey trigger (`F12`) inside interactive demos
- [x] **Phase 3.3: Capture Manifest & Storage**
  - [ ] Save `.rdc` files into `.ignore/benchmark_results/captures/` with scenario metadata (REOPENED 2026-11-04: no `.rdc` file exists)
  - [x] Export capture manifest JSON
- [x] **Phase 3.4: Headless Safety & Unit Tests**
  - [x] Unit test verifying non-crashing behavior when RenderDoc DLL is absent
  - [x] Verify clean initialization and shutdown lifecycle

---

### Stage 4: `performance-acceptance-gate`
- **Ownership:** `include/nosp/benchmark/AcceptanceGate.hpp`, `src/benchmark/AcceptanceGate.cpp`, `tests/benchmark/test_acceptance_gate.cpp`
- [x] **Phase 4.1: Acceptance Threshold Specification & Schema**
  - [x] `AcceptanceCriteria` struct (maxLatencyUs, minHeadroomPct, maxMemoryMB, requiredParityPct)
  - [x] Default values matching project specifications (P99 $< 0.1$ ms GPU / $< 0.5$ ms CPU, $\ge 20\%$ traversal reduction, $100\%$ parity)
- [x] **Phase 4.2: Automated Metric Verification**
  - [x] Parse benchmark JSON or in-memory results
  - [x] Verify zero heap allocations in steady-state replay
  - [x] Verify oracle parity across all evaluated view poses
- [x] **Phase 4.3: Verdict Exporter**
  - [x] Generate structured markdown summary with PASS/FAIL indicator
  - [x] Provide exit code 0 for pass, non-zero for failed criteria
- [x] **Phase 4.4: Unit Tests & Verification**
  - [x] Test simulated regressions to ensure gate fails appropriately
  - [x] Test nominal metrics to ensure clean pass

---

### Stage 5: `split-temporal-stabilizer`
- **Ownership:** `include/nosp/neural/SplitStabilizer.hpp`, `src/neural/SplitStabilizer.cpp`, `tests/neural/test_split_stabilizer.cpp`
- [x] **Phase 5.1: Mathematical Smoothing & Hysteresis Architecture**
  - [x] `SplitStabilizerConfig` (consecutiveFrameThreshold, minConfidenceMargin, offsetEmaAlpha, maxRebuildsPerSec)
  - [x] Axis stability state machine with confidence margin gate
- [x] **Phase 5.2: Offset EMA & Deadband Snapping**
  - [x] Continuous offset filtering: $t_{filtered} = \alpha t_{new} + (1 - \alpha) t_{old}$
  - [x] Deadband snapping: ignore $|t_{filtered} - t_{current}| < \epsilon$
- [x] **Phase 5.3: Rebuild Rate Limiting Budget**
  - [x] Token bucket or sliding window for maximum rebuilds per second
  - [x] Expose rebuild telemetry counters (`rebuildCount`, `suppressedRebuildCount`)
- [x] **Phase 5.4: Synthetic Oscillation Unit Tests**
  - [x] Test rapid alternating axis inputs $\to$ assert axis stays locked
  - [x] Test step response on offset $\to$ assert smooth exponential transition
  - [x] Zero heap allocations during `Filter()` update

---

### Stage 6: `prediction-cache`
- **Ownership:** `include/nosp/neural/PredictionCache.hpp`, `src/neural/PredictionCache.cpp`, `tests/neural/test_prediction_cache.cpp`
- [x] **Phase 6.1: Spherical & Pose Quantization Math**
  - [x] Discretize position vector by spatial voxel size ($\Delta d = 0.05R$)
  - [x] Discretize orientation angles into angular buckets ($\Delta \theta = 2.5^\circ$)
  - [x] 64-bit spatial hash key generation with minimal collision
- [x] **Phase 6.2: Pre-allocated Ring Buffer Cache**
  - [x] Fixed-capacity 128-slot circular open-addressing table
  - [x] Store quantized key, predicted split parameters, and confidence
  - [x] Zero heap allocations on query and insertion
- [x] **Phase 6.3: Cache Telemetry & Bypass Logic**
  - [x] Track `hits`, `misses`, `evictions`, and `bypassRate`
  - [x] Provide lookup function `TryGet(const Camera3D&, SpatialSplit&)`
- [x] **Phase 6.4: Unit Tests & Verification**
  - [x] Test static camera $\to$ 100% cache hit rate
  - [x] Test eviction and wrap-around behavior
  - [x] Verify zero allocations under allocation guard

---

### Stage 7: `model-hot-reload`
- **Ownership:** `include/nosp/neural/ModelHotReload.hpp`, `src/neural/ModelHotReload.cpp`, `tests/neural/test_model_hot_reload.cpp`
- [x] **Phase 7.1: Non-blocking File Watcher Thread**
  - [x] Background thread polling model file timestamps at fixed cadence (e.g. 500 ms)
  - [x] Detect file write completion (avoid reading partial writes)
- [x] **Phase 7.2: Asynchronous Background ORT Session Constructor**
  - [x] Create candidate `Ort::Session` on worker thread
  - [x] Verify input/output signatures and tensor dimensions
- [x] **Phase 7.3: Thread-Safe Atomic Swap at Frame Boundary**
  - [x] Safe pointer swap via `std::atomic<std::shared_ptr<OnnxRuntimeBridge>>`
  - [x] Retire old session after active frame completion
- [x] **Phase 7.4: Reload Verification & Stress Tests**
  - [x] Unit test simulating model file update $\to$ verify atomic swap
  - [x] Verify zero frame drops or stalls during swap

---

### Stage 8: `viewpoint-coverage-radar`
- **Ownership:** `include/nosp/render/ViewpointRadar.hpp`, `src/render/ViewpointRadar.cpp`, `tests/render/test_viewpoint_radar.cpp`
- [x] **Phase 8.1: Lambert Azimuthal Equal-Area Projection Math**
  - [x] Equal-area spherical projection formulas: $(x, y, z) \to (u, v)$ on unit disc
  - [x] Y-up polar axis handling consistent with frozen Raylib convention
- [x] **Phase 8.2: 2D Radar Disc & Viewpoint Density Drawing**
  - [x] Render circular radar background grid with range rings
  - [x] Scatter plot of all training viewpoints color-coded by best split axis
- [x] **Phase 8.3: Live Heading Cone & Out-of-Bounds Indicator**
  - [x] Render active camera position marker and frustum field-of-view blip
  - [x] Warning indicator when camera moves outside trained spherical hull
- [x] **Phase 8.4: Headless Safety & Raylib Unit Tests**
  - [x] Early-return on `!IsWindowReady()` for headless test safety
  - [x] Unit tests for coordinate projection math and boundary clamping

---

### Stage 9: `raylib-instanced-renderer`
- **Ownership:** `include/nosp/render/InstancedRenderer.hpp`, `src/render/InstancedRenderer.cpp`, `tests/render/test_instanced_renderer.cpp`
- [x] **Phase 9.1: Instancing Vertex Shader & GPU Attribute Binding**
  - [x] Embedded GLSL 330 core instancing vertex shader
  - [x] Set `shader.locs[SHADER_LOC_MATRIX_MODEL]` for instance transform stream
- [x] **Phase 9.2: Matrix Gather Buffer & Chunking Submitter**
  - [x] Contiguous pre-allocated `std::vector<Matrix>` buffer
  - [x] Gather visible instance transforms from visible IDs without allocation
  - [x] Chunking logic for instance counts exceeding batch limit (e.g. 8192)
- [x] **Phase 9.3: Zero-Allocation Submission Loop**
  - [x] Execute `DrawMeshInstanced()` with zero per-frame dynamic allocations
  - [x] CPU submission time instrumentation hook
- [x] **Phase 9.4: Instanced Mesh Verification & CTest**
  - [x] Unit test validating transform buffer packing
  - [x] Headless mock test ensuring clean initialization/shutdown

---

### Stage 10: `interactive-viewer-templates`
- **Ownership:** `include/nosp/render/ViewerPresets.hpp`, `src/render/ViewerPresets.cpp`, `tests/render/test_viewer_presets.cpp`
- [x] **Phase 10.1: Template Interface & Preset Registry**
  - [x] `IViewerPreset` interface (`Update()`, `Draw3D()`, `Draw2D()`, `HandleInput()`)
  - [x] Preset enum: `ORBIT_INSPECTION`, `SPATIAL_PARTITION`, `TELEMETRY_HUD`
- [x] **Phase 10.2: Preset Implementations**
  - [x] `OrbitInspectionPreset`: Mesh visualizer, split plane gizmo, camera pose readout
  - [x] `SpatialPartitionPreset`: Multi-backend switcher, wireframe bounding boxes, culling stats
  - [x] `TelemetryHUDPreset`: Detailed ring buffers, latency histograms, export trigger
- [x] **Phase 10.3: Keybinding Controller & Input Map**
  - [x] Unified hotkey controller (`SPACE`, `TAB`, `H`, `G`, `M`, `R`, `ESC`)
  - [x] Screen-space on-screen help overlay
- [x] **Phase 10.4: Dynamic Preset Switching Unit Tests**
  - [x] Test preset transitions without state corruption
  - [x] Headless safety check for all preset draw routines

---

### Stage 11: `nosp-neural-index`
- **Ownership:** `include/nosp/spatial/NOSPNeuralIndex.hpp`, `src/spatial/NOSPNeuralIndex.cpp`, `tests/spatial/test_nosp_neural_index.cpp`
- [x] **Phase 11.1: `SpatialIndex` & `IViewDependent` Architecture**
  - [x] Implement `SpatialIndex` interface (`Build`, `Update`, `Query`, `Name`, `MemoryUsage`)
  - [x] Implement `IViewDependent` interface (`SetView(const Camera3D& camera)`)
- [x] **Phase 11.2: Dual Sub-Volume Geometry Partitioning**
  - [x] Classify instances against active predicted split plane into Sub-Volume Left and Right
  - [x] Maintain pre-allocated inner sub-indices or sorted instance index lists
- [x] **Phase 11.3: Frustum Culling & Inner Dispatch**
  - [x] Test Sub-Volume AABBs against frustum
  - [x] Skip culled sub-volume completely; query remaining instances
  - [x] Zero heap allocations during `Query()`
- [x] **Phase 11.4: 100% Parity Assertion vs Brute Force Oracle**
  - [x] Test against `BruteForceIndex` over 1,000 random frustums
  - [x] Assert exact visible ID set match

---

### Stage 12: `tinybvh-backend`
- **Ownership:** `include/nosp/spatial/TinyBVHIndex.hpp`, `src/spatial/TinyBVHIndex.cpp`, `tests/spatial/test_tinybvh_index.cpp`
- [x] **Phase 12.1: Vendor / Integrate `tinybvh` Header Target**
  - [x] Vendor `tiny_bvh.h` in `external/tinybvh/`
  - [x] Expose CMake interface target `nosp::tinybvh` with `SYSTEM` includes
- [x] **Phase 12.2: Wrap `tinybvh` under `SpatialIndex`**
  - [x] `TinyBVHIndex` implementing `SpatialIndex`
  - [x] Build BVH from instance AABBs using binned SAH
- [x] **Phase 12.3: Zero-Alloc Frustum Query Traversal**
  - [x] Iterative stack traversal testing BVH node boxes against Frustum planes
  - [x] Populate `visibleIds` buffer without dynamic allocation
- [x] **Phase 12.4: Oracle Parity & Benchmark Registration**
  - [x] Verify 100% parity against `BruteForceIndex`
  - [x] Register in comparison harness backend registry

---

### Stage 13: `model1-generalizer-trainer`
- **Ownership:** `tools/training/train_model1.py`, `tools/training/nosp_train/loss.py`, `tools/training/tests/test_model1_trainer.py`
- [x] **Phase 13.1: Hybrid Multi-Task & Cost-Aware Loss Module**
  - [x] Stage 1 Warmup loss: $\mathcal{L}_{\text{warmup}} = \text{CrossEntropy}(\text{axis}) + \lambda \cdot \text{SmoothL1}(t)$
  - [x] Stage 2 Cost-Aware loss: $\mathcal{L}_{\text{cost}} = \sum_{k=1}^K p_k \cdot c_k$ over candidate grid
- [x] **Phase 13.2: Standalone PyTorch Training Script CLI**
  - [x] Arguments for dataset path, epochs, batch size, learning rate, warmup ratio
  - [x] PyTorch `DataLoader` with stratified train/validation split
- [x] **Phase 13.3: Optimization & Checkpoint Exporter**
  - [x] AdamW optimizer with Cosine Annealing learning rate schedule
  - [x] Export best weights to `.pt` and `.onnx` (`nosp_model1_general.onnx`)
- [x] **Phase 13.4: PyTest Suite & 5-Epoch Verification**
  - [x] Unit tests for loss function gradients and numerical stability
  - [x] Smoke test training loop running on synthetic/real dataset

---

### Stage 14: `offline-headroom-evaluator`
- **Ownership:** `include/nosp/spatial/HeadroomEvaluator.hpp`, `src/spatial/HeadroomEvaluator.cpp`, `tests/spatial/test_headroom_evaluator.cpp`, **`src/tools/HeadroomEvaluator.cpp` (`nosp_eval`, added 2026-10-06)**
- **⚠ Audit 2026-10-06:** every phase below was previously marked `[x]` while **no code behind them existed** — `src/tools/HeadroomEvaluator.cpp` and the `nosp_eval` target did not exist, no code converted a `.nospds` record into `GroundTruthViewRecord`, and both `HeadroomEvaluator` consumers (`tests/spatial/test_headroom_evaluator.cpp`, `src/spatial/HeadroomEvaluatorDemo.cpp`) fed it **synthetic** data (the demo's own header says "Synthetic Data Mode", seeded `mt19937(42)`). The boxes are re-verified below against code that now exists. **The M2 gate itself had never been run until 2026-10-06, and it FAILS — see Stage 14 Result.**
- [x] **Phase 14.1: Prediction Ingestion & Dataset Join** — verified 2026-10-06 against `src/tools/HeadroomEvaluator.cpp`
  - [x] Parse prediction records `(viewId, axis, offset)` from CSV — headerless, via `ParsePredictionsCsv`
  - [x] Join with ground truth dataset (`.nospds` or `.csv`) by `viewId` — `DatasetFile::Read` + `viewId` map; 500/500 and 750/750 matched, 0 unmatched
- [~] **Phase 14.2: Constrained BVH Rescorer (`nosp_eval`)** — **partially met; spec substituted**
  - [ ] Re-score each predicted split using `SplitConstrainedBuilder::BuildWithSplit` — **not done as specified.** `nosp_eval` looks the prediction up in the dataset's precomputed 153-slot cost vector (`LookupCandidateCost`). Exact, but the BVH is not rebuilt per prediction and continuous `t` is snapped to the 0.02 grid.
  - [~] Measure exact ray traversal cost `TraceRaySet` — measured **at dataset-generation time**, not by `nosp_eval`
- [x] **Phase 14.3: Efficiency Ratio $\eta$ & Statistical Aggregation** — verified 2026-10-06
  - [x] Compute $\eta = \frac{C_{\text{SAH}} - C_{\text{pred}}}{C_{\text{SAH}} - C_{\text{opt}}}$
  - [x] Compute mean, median, P10/P90, and count of regressed views ($C_{\text{pred}} > C_{\text{SAH}}$)
- [x] **Phase 14.4: Distribution Reporting & Test Suite**
  - [x] Output formatted report evaluating M2 exit gate ($\eta \ge 0.85$) — `.ignore/benchmark_results/m2_gate_interleaved.md`, `m2_gate_cap_holdout.md`
  - [x] Unit tests verifying evaluator metric calculations — `nosp_headroom_evaluator_tests` (synthetic fixtures; does not exercise the CLI)
- **Stage 14 Result: M2 = FAIL (2026-10-06).** Interleaved n=500: mean η **−3.3088**, 91.40% regressions. Cap-holdout n=750: mean η **−0.2889**, 84.67% regressions. Gate 0.85. Both populations (all views, headroom ≥ 1%) fail; headroom ≥ 1% has n=67 and n=1. Cross-checked by an independent Python reimplementation matching to 4 dp. **Cause: metric ill-conditioning, not model quality** — mean headroom 0.2799% / median 0.0000% on interleaved, 374/500 views have headroom ≤ 0 (η forced to 0 by the degenerate branch), min η −240.99. Model export itself is sound (offset MAE 0.0245/0.0171, axis accuracy 82.40%/93.87%). Full analysis: `.ignore/todo/todo.md` `offline-headroom-evaluator` Result block. **M2 is evaluated and failing — not passed. Re-scoping the metric is open work.**

---

### Stage 15: `ablation-study-matrix`
- **Ownership:** `tools/training/nosp_train/ablations.py`, `tools/training/run_ablations.py`, `tools/training/tests/test_ablations.py`
- [x] **Phase 15.1: Parametric Ablation Pipeline**
  - [x] Configuration manager for ablation experiments
  - [x] Automated execution runner across parameter variations
- [x] **Phase 15.2: Ablation Variations**
  - [x] Encoding: Fourier harmonics ($L=0, 2, 4, 6$) vs Raw MLP
  - [x] Loss: Hard classification vs Cost-Aware loss
  - [x] Dataset Size: Viewpoint sample count curve ($N = 256, 1024, 4096$)
- [x] **Phase 15.3: Publication Markdown Table Formatter**
  - [x] Export summary comparison matrix to `.ignore/benchmark_results/ablation_study.md`
  - [x] Confidence interval calculations
- [x] **Phase 15.4: Automated Test & Dry-Run Verification**
  - [x] Unit tests for ablation matrix parser and dry-run execution
  - [x] Validate end-to-end report generation

---

## Upcoming Work: Interactive Feature Example Demos (`build/examples/`)
- **Plan Reference:** [`.ignore/implementation/plan_feature_example_demos.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_feature_example_demos.md)
- **Status:** 🔵 In Progress — Stage 1 render demonstrators completed 2026-10-05 (radar, instanced renderer, viewer presets built to `build/examples/` and smoke-verified); Stage 2 spatial demonstrators pending (Adheres strictly to [`.agents/plan_prompt.md`](file:///c:/Users/silent/Github/NOSP-/.agents/plan_prompt.md) zero-mutation planning phase)

| Demo Binary Target | Source File | Feature Demonstrated | Status |
|---|---|---|:---:|
| `build/examples/nosp_viewpoint_radar_demo.exe` | `src/render/ViewpointRadarDemo.cpp` | Viewpoint Coverage Radar (2D Lambert HUD) | 🟢 Completed |
| `build/examples/nosp_instanced_renderer_demo.exe` | `src/render/InstancedRendererDemo.cpp` | Instanced Renderer (10k+ instances stress test) | 🟢 Completed |
| `build/examples/nosp_viewer_presets_demo.exe` | `src/render/ViewerPresetsDemo.cpp` | Interactive Viewer Presets switcher | 🟢 Completed |
| `build/examples/nosp_neural_index_demo.exe` | `src/spatial/NOSPNeuralIndexDemo.cpp` | NOSP Neural Index (View-conditioned culling) | 🟡 Planned |
| `build/examples/nosp_tinybvh_demo.exe` | `src/spatial/TinyBVHDemo.cpp` | TinyBVH Index baseline visualizer | 🟡 Planned |
| `build/examples/nosp_headroom_evaluator_demo.exe` | `src/spatial/HeadroomEvaluatorDemo.cpp` | Headroom Evaluator (Real-time efficiency curve) | 🟡 Planned |
