# Implementation Plan: Pipeline-Stage Examples (one interactive, delay-stepped, self-verifying example per pipeline piece)

**Feature Name:** `pipeline-stage-examples`
**Plan Status:** 🟡 Planned
**Depends on:** `example-step-player-framework` (StepPlayer, panels, ExampleShell, SceneDraw), `examples-category-folders` (`nosp_add_example`, manifest, dashboard)
**Absorbs (as examples in this catalogue, implemented under their own entries):** `collection-flow-viewer` (→ E06), `split-gallery-viewer` (→ E07), `runtime-inference-replay-runner --visual` (→ E10). This plan fixes their example identity, category and step model; their plans keep the analysis logic.
**Target Files (new, one source per example + a window-free model):**
- `src/examples/<category>/<Example>.cpp` (view + `main`) and `include/nosp/render/example/models/<Example>Model.hpp` / `src/render/example/models/<Example>Model.cpp` (window-free model)
- Tests: `tests/render/examples/test_<example>_model.cpp`
- `CMakeLists.txt` via `nosp_add_example(...)`

**Architectural References:**
- `.ignore/design_intent.md` §1 panels ① (pipeline: baseline vs ours → compare), ② (orbit camera rig; Fibonacci + relaxation per §2), ③ (view-dependent splits), ④ (Model 1 vs Model 2).
- `.ignore/architectural_solution.md` §2 (end-to-end architecture), §3.1–§3.5 (collector, splitting, models, comparison suite, rendering), §4 (inference execution flow).

---

## 1. Problem Statement & Scope

### 1.1 Problem
The user cannot see, interact with, or confirm how the pipeline actually works piece by piece:
- the camera moving over the Fibonacci positions;
- rays leaving the camera;
- candidate planes being tried and scored;
- the forced tree being built;
- a record being written;
- the audit, training, inference and rebuild steps.

Today's 16 demos each show a fragment, mostly free-running and unverified. The requirement (2026-10-06): *think of the pipeline, split it into sub-pieces, and make each sub-piece an example the user can watch iterate with a delay, interact with, and use to confirm the implementation's behaviour.*

### 1.2 Pipeline decomposition → example catalogue
Each example: step levels (coarse → fine), what each step shows, the interaction, and the **invariants that confirm behaviour live and under `--verify`**. Category = folder (see `examples-category-folders`).

| # | Example (target) | Category | Pipeline piece | Steps (levels) | What the user sees at each step | Live invariants (also `--verify`) |
|---|---|---|---|---|---|---|
| E01 | `nosp_ex_mesh_asset` | Data Collection | mesh load | per stage: read → parse → triangles → bounds → bounding sphere | file path, SHA-256 match badge, vertex/triangle counts, AABB box, bounding sphere drawn | SHA == `kBunnyAssetSha256`; 2,503 / 4,968; AABB == recomputed from triangles |
| E02 | `nosp_ex_fibonacci_orbit` | Camera & Rig | orbit sampling | (a) per pose: raw golden-angle points appear one at a time; (b) per relaxation iteration: points move, force arrows shown, min-spacing graph grows; (c) per pose: **the camera flies to each final pose in order with the delay** (tour), view through that camera in an inset; distance shells once `multi-distance-orbit-sampling` lands | index, azimuth/elevation, radius, nearest-neighbour angle, min/mean spacing so far | on sphere ± 1e-5·R; within elevation band; min spacing after relax ≥ raw; deterministic replay; ring-collinearity bound |
| E03 | `nosp_ex_camera_rays` | Camera & Rig | ray generation | per row / per ray of the M×M grid | camera basis (forward/right/up), frustum, rays emitted row by row, hit (green) / miss (grey), hit point markers | ray count = M²; every ray origin = camera; every direction inside the frustum; hit set == brute-force hits |
| E04 | `nosp_ex_candidate_sweep` | Spatial Indexing | candidate scoring for ONE pose | per candidate (153 axis, then 19 view-depth; families when `split-family-registry` lands) | the plane sliding through the bunny, triangles coloured by side, guard rejection flash for < 5 %, the cost curve growing point by point vs the SAH line, the current best marked | candidate count; +∞ ⇔ the guard fails; each recomputed cost == the dataset record's `costVector[k]` when `--dataset` is given; best == argmin |
| E05 | `nosp_ex_forced_build_and_traverse` | Spatial Indexing | forced-root build + traversal | (a) per build level: root plane, child boxes, near slot highlighted, SAH expansion level by level; (b) per traversal step of a chosen ray: box tests, near-first order, pruning by the closest hit | node count, slot contract, box/tri test counters | forced SAH-root partition reproduces SAH cost exactly; near child == lower side on the node axis; closest hit == brute force |
| E06 | `nosp_ex_collection_loop` (= `collection-flow-viewer`) | Data Collection | full per-pose collection | per pose across the orbit (sub-levels: rays → SAH baseline → candidates → record) | the record's fields filling in, appended to the output with a running CRC; replay mode reads a `.nospds` with a **parity badge** per pose | live record == collector record (memcmp); pose reconstruction ± 1e-6; running CRC == file CRC at the end |
| E07 | `nosp_ex_split_gallery` (= `split-gallery-viewer`) | Spatial Indexing | split families side by side | per pose; per family | small multiples per family, ranking bar, candidate scrubber, forward-slide panel | tile costs == registry; ranking sorted; quad vertices on the plane |
| E08 | `nosp_ex_headroom_audit` | Training & Evaluation | audit before training | per view (accumulating), per distance shell | per-view bars: oracle / best constant / random vs SAH; running means; the verdict line updating | final numbers == `nosp_headroom_audit` CSV for the same dataset (1e-9) |
| E09 | `nosp_ex_training_replay` | Training & Evaluation | training + export | per epoch (from the run's `metrics.csv`); per held-out view | loss/accuracy curves growing; predictions vs labels on the Lambert viewpoint radar; provenance MATCH badge (dataset → run → ONNX) | the curve == `metrics.csv`; the fingerprint chain == MATCH (refuses an unbound run with a red invariant) |
| E10 | `nosp_ex_inference_rebuild` (= `runtime-inference-replay-runner --visual`) | Neural Runtime | runtime loop | per frame of a scripted camera path (static, slow / fast orbit, jitter, revisit, teleport) | refit-gate decision, cache hit/miss, ONNX outputs (axis logits, offset, depth), stabilizer accept/reject, rebuild, cost vs SAH on the same rays | static path → 1 inference; cost_tree / cost_sah on identical rays; the gating order is fixed |
| E11 | `nosp_ex_instance_culling` | Spatial Indexing | runtime workload: frustum culling of bunny instances | per frame / per sub-volume test | the frustum, the sub-volume AABB tests, culled vs visible instances, counts | visible set == `BruteForceIndex` for every predictor |
| E12 | `nosp_ex_compare_backends` | Benchmark | final comparison | per scenario × backend | the same views / paths through every backend; cost and latency bars | identical view set across backends; parity |

Existing demos stay (moved into category folders) and gain `--delay-ms` stepping only where it fits their content. Example ids E01–E12 are the reading order of the pipeline; the dashboard sorts by it.

### 1.3 Non-Goals
- No new analysis algorithms here. The examples visualize and verify existing code paths, or the paths delivered by the absorbed entries.
- No synthetic data anywhere (bunny or an explicit `--mesh`).

## 2. Architectural Principles & Golden Rules
1. **The example calls the real code path.** E04's cost for candidate k comes from the same scorer the collector uses (`OptimalSliceEvaluator` / the family registry), E06 from `EvaluatePoseForDataset` shared with `BatchDataCollector`. A private re-implementation is a lint failure.
2. **Every visual claim has an invariant**, and `--verify` runs every step of every level-0 path headless. The CTest `verify_<example>` is the same check the user watches.
3. **Delay-stepped by default** (500 ms); `Space` / `N` / `B` / `+` / `−` / `[` / `]` / `S` / `H` per the framework.
4. **Architectural snapshot:** the `PipelineStrip` shows E-number, stage, inputs/outputs; `S` writes the PNG + JSON snapshot.
5. **Dependencies are honest:** an example whose underlying feature has not landed (e.g. E07 families, E10 bound model) shows an "unavailable: <entry>" panel for that part, never a placeholder.

## 3. Already-Implemented / Baseline State
- Real code paths available today: `MeshAsset`, `OrbitRig` (relaxed), `ViewpointMetricProfiler::GenerateRayGrid`, `OptimalSliceEvaluator`, `SplitConstrainedBuilder` (child-order fixed), `BatchDataCollector` + provenance, `HeadroomAudit`, `nosp_eval`, training/export with the fingerprint chain, `DynamicPartitionController`, `NOSPNeuralIndex`, `BruteForceIndex`, `ViewpointRadar`.
- Not yet available (the example shows "unavailable" for that part until it lands): `split-family-registry` (E04 families, E07), `multi-distance-orbit-sampling` (E02 shells), `runtime-inference-replay-runner` / a bound Model 1 ONNX (E10), `neural-index-real-predictor` + `test-scene-generator` (E11), `comparison-harness` (E12).

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
- **Stage 1, Item 1:** one `IStepModel` implementation per example (E01–E12) with declared levels, `StepCount`, `Apply`, `Narrate`, `RegisterInvariants`, `WriteSnapshotJson`.
- **Stage 1, Item 2:** `nosp_add_example` registrations with CATEGORY / TITLE / SUMMARY / KEYS and the E-number ordering field.

### Stage 2: Core Algorithm & Implementation (delivery order = pipeline order; each item is shippable alone)
- **Stage 2, Item 1:** E01 mesh, E02 Fibonacci orbit (incl. relaxation animation and camera tour), E03 camera rays. These need only code that exists today.
- **Stage 2, Item 2:** E04 candidate sweep, E05 forced build + traversal (shows the child-order contract).
- **Stage 2, Item 3:** E06 collection loop (with `collection-flow-viewer`), E08 audit.
- **Stage 2, Item 4:** E09 training replay (reads run dirs; the fingerprint badge).
- **Stage 2, Item 5:** E07, E10, E11, E12 as their dependencies land.
- **Stage 2, Item 6:** migrate the duplicated helpers in the 16 existing demos to `SceneDraw` (with `bunny-loader-duplication-in-demos`).

### Stage 3: Verification, Parity & Benchmarking
- **Stage 3, Item 1:** `tests/render/examples/test_<example>_model.cpp` per example: the model's step sequence and invariants without a window.
- **Stage 3, Item 2:** CTest `smoke_<example>` (`--smoke 30`) and `verify_<example>` (`--verify`, all steps) for every example.
- **Stage 3, Item 3:** cross-checks against the headless tools: E04 vs dataset records, E06 vs collector bytes, E08 vs the audit CSV, E09 vs `metrics.csv`, E11 vs `BruteForceIndex`.
- **Stage 3, Item 4:** snapshot set: `--snapshot-dir` for 3 chosen steps per example → `.ignore/benchmark_results/example_snapshots/` (PNG + JSON), referenced from each entry's evidence line.

#### Heightened Test Protocol
| HTP | Test | Exact assertion |
|---|---|---|
| G | `real_code_path_lint` | a static scan: no example re-implements the scorer / builder / collector (no `TraceRay` / `BuildWithSplit` calls outside the shared models; no private OBJ parser) |
| I | `verify_<example>` (×12) | `--verify` runs every level-0 step; every invariant green; exit 0 |
| V | `smoke_<example>` (×12) | `SMOKE OK` |
| U | `e02_tour_order_and_timing` | the tour visits poses 0..N−1 in order; at delay 500 ms, 10 s simulated → 20 poses |
| U | `e04_cost_equals_dataset` | 16 bunny poses: every candidate cost == the `.nospds` record `costVector` (bit-equal) |
| U | `e05_slot_contract_visible` | for every forced node in the walkthrough: near child == lower side; SAH-root parity 24/24 |
| U | `e06_live_equals_collector` | the live record memcmp-equals the collector record for 8 poses |
| U | `e08_matches_audit_csv` | the final per-row means == `nosp_headroom_audit` CSV (1e-9) |
| N | `e09_unbound_run_red` | an unbound run dir → a red fingerprint invariant, `--verify` exit 1 |
| G | `unavailable_not_substituted` | with `split-family-registry` absent, E07 shows "unavailable: split-family-registry" and draws no other family in its place |
| D | `snapshot_json_deterministic` (×12) | the same step on two runs → identical JSON |
| E | `example_snapshots/` | 3 snapshots per example with the command used |

## 5. Definite Acceptance Criteria
- E01–E06 and E08–E09 ship first and pass every HTP row. E07 and E10–E12 ship as their dependencies land, with honest "unavailable" panels until then.
- Every example is in its category folder and on the dashboard, steps with a delay, can be paused / stepped / rewound, narrates the real values, verifies itself live and headless, and writes snapshots.
- 0 new warnings; no per-frame allocation after warm-up; no synthetic data.
