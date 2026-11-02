# NOSP Agent Backlog & Operating Directives (`.agents/todo.md`)

> **CRITICAL ARCHITECTURAL DIRECTIVE: C++20 ZERO-ALLOCATION & ORACLE PARITY**
> All agents working on the NOSP repository must adhere to the zero-allocation hot path invariant and 100% oracle parity requirement against `BruteForceIndex`. Under no circumstances should an agent create loose source files at the repo root or outside sanctioned directory roles (`src/`, `include/nosp/`, `tools/training/`, `assets/`, `tests/`).
> All documentation, task breakdowns, implementation plans, and commit messages must be authored in English only.

---

## Active Operational Directives

1. **Four-Way Traceability Lifecycle**:
   `architectural_solution.md` $\to$ `.ignore/todo/todo_*.md` $\to$ `.ignore/implementation/plan_*.md` $\to$ `src/` & `include/nosp/`.
   Never implement a feature without an approved plan or a tracked todo entry.

2. **Domain File Ownership**:
   Always assign new tasks to their designated subcategory backlog file:
   - [todo_camera_rig.md](../.ignore/todo/todo_camera_rig.md): Viewpoint sampling, Fibonacci spiral, pose serialization.
   - [todo_spatial_splitting.md](../.ignore/todo/todo_spatial_splitting.md): Mesh slicing, BVH builders, spatial baselines, tree compression.
   - [todo_models_ml.md](../.ignore/todo/todo_models_ml.md): PyTorch models, ONNX export, training pipelines, ablations.
   - [todo_raylib_integration.md](../.ignore/todo/todo_raylib_integration.md): Instanced rendering, ONNX runtime bridge, HUD, gizmos, interactive demos.
   - [todo_benchmarking.md](../.ignore/todo/todo_benchmarking.md): Google Benchmark, comparison harness, Tracy hooks, RenderDoc validation, reports.

3. **Multi-Agent Disjoint Partitioning**:
   When dispatching parallel tasks to multiple agents, strictly partition file ownership so no two agents edit the same header, source, or test file concurrently.

---

## Active Open Task Tracking (Modular Parallel Slices)

### Research-Idea Docs & Verdict Follow-ups (opened 2026-11-02)
- [ ] 🔥 **rerun-broken-verdicts**: 18 of the 23 recorded full verdicts do not count under rule 10, because the code or a binary changed after the run: ideas 01, 08, 09, 10, 11, 12, 14, 15, 17, 18, 19, 20, 21, 22, 23, 24, 25, 31. This includes both PASS verdicts (09, 14), so no idea currently has a PASS that counts; treat these verdicts as what was measured then, not as standing results. Re-run on a quiet machine after the owner agrees, then run `tools/docs/build_ideas_docs.py --refresh-integrity`. Reasons per idea: `doc/ideas/integrity_snapshot.json`. Older entry for the same work: `rerun-kept-verdicts` in `.ignore/todo/todo.md`. Re-run 14 only after the last planned `nosp_core` change, because `nosp_structsel` relinks on every one.
- [ ] 🔥 **onion-kmedoids-run**: idea 36 has no real run and `nosp_onion_kmedoids.exe` is not in `build/bin`. Build it into the canonical tree, then run `--quick`, then the full flow. Full entry: `.ignore/todo/todo.md` section Q.
- [x] **idea-32-launcher-missing-flow**: DONE 2026-11-02, owner approved: added the `:stub` fallback to `run_all.bat`. The flow, gate and results were not touched.
- [ ] **idea-32-gate-confirmation**: idea 32's two path readings (every path, every seed x split) are still open. The owner confirmed them for idea 36 only. Tracked by `knn-proto-run-and-validate` in `.ignore/todo/todo.md`.
- [ ] **idea-13-gate-undeclared**: idea 13 has no flow and no declared gate. The plan only describes a future Gate D. Declare it before the first full run (rule 4). Depends on the Phase 1 result of the partitioner gradient.
- [ ] **integrity-review-ideas**: ideas 02, 03, 04, 05, 06, 16, 30 and 33 are REVIEW, from grandfathered rule-9 hits in imported tool modules (for example, `np.random` permutation). Decide per hit whether it is a legitimate split or a real problem. Evidence: `playground/_shared/integrity.py`.
- [x] **idea-readme-body-stale**: DONE 2026-11-02: corrected status text from `verdict.json` in ideas 02-12, 14, 15 and 31. Idea 01 (frozen) already stated its FAIL and was left alone.
- [ ] **idea-23-readme-cites-superseded-idea-21-result**: `playground/23_axis_split_model1_hdc_3bands_confirm/README.md:40` says idea 21 "passed 8/8". That was true of its 2026-10-18 re-run, but idea 21's latest full verdict (2026-10-28) is FAIL 7/8 (seed 1337 failed both criteria), and both verdicts are older than today's code. Keep the sentence as the reason idea 23 was declared, and add that later result beside it. README text outside the card does not stale a verdict.
- [ ] **idea-plans-missing-18-25**: ideas 18-25 have no dedicated plan. Their cards link the parent plan with a note saying so, and their decisions are in the flow docstrings and backlog entries. Decide whether each needs its own plan.
- [ ] **idea-project-code-paths**: the "What Idea Means" rule in `AGENTS.md` lists each idea's playground path, but not the engine files each one uses in `src/`, `include/nosp/` and `tools/training/`. Those are only named in each plan or README. Add per-idea lists to `doc/ideas/catalog.json` if the owner wants them.
- [x] **wining-ideas-doc-contradicts-verdicts**: DONE 2026-11-02, owner decision: deleted `doc/wining_ideas.md` and its references. `doc/ideas/README.md` gives status for every idea.
- [x] **knowledge-graph-wrong-project**: DONE 2026-11-02, owner decision: deleted `knowledge-graph.md`, which described a TypeScript DSL code generator, and its `root_allowlist.txt` row.
- [ ] **backlog-dead-references**: `check-orphan-references.js` reports 4 dead references in `.ignore/todo/todo.md`, and none can be fixed by editing a link. Three name `.ignore/training_runs/UNBOUND_RUNS.md`, which is git-ignored and not on this machine, so it must come from the machine that produced it. The fourth (`families.md`, line 3271) names a generated output, so it looks like a false positive of the script. Owner decision: find the file or retire the references.
- [x] **agent-prompts-wrong-repo-path**: DONE 2026-11-02: `plan_prompt`, `bugfix_prompt` and `grade_prompt` now name this checkout, and `parallel_prompt`'s `dsh-ctl` example points at `Github_Clones`. The prompts still hard-code one machine's path, as all of them did before.
- [ ] **agent-prompts-untracked**: `.agents/audit_prompt.md` and `.agents/parallel_prompt.md` are not in git, because the global gitignore has a `/.agents` rule and they were never force-added, unlike the other prompts. Their content, including the docs footer, exists on this machine only. Owner decision: track them, or leave them local.
- [x] **absolute-file-links**: DONE 2026-11-02 for live docs (this file, `notebooks/README.md`). `audits/` reports keep theirs as historical records.

### Benchmark & Telemetry
- [x] **metrics-telemetry-collector**: Google Benchmark headless suite (`src/benchmark/BenchmarkMain.cpp`, `include/nosp/benchmark/MetricsCollector.hpp`)
- [x] **benchmark-scenario-suite**: Matrix of scenes × scales × trajectories (`include/nosp/benchmark/Scenario.hpp`, `src/benchmark/Scenario.cpp`)
- [x] **renderdoc-capture-validation**: In-engine RenderDoc API integration (`include/nosp/benchmark/RenderDocHook.hpp`, `src/benchmark/RenderDocHook.cpp`)
- [x] **performance-acceptance-gate**: Automated CI/CD gate enforcing performance thresholds (`include/nosp/benchmark/AcceptanceGate.hpp`, `src/benchmark/AcceptanceGate.cpp`)

### Raylib Engine Integration & Runtime
- [ ] **split-temporal-stabilizer**: Hysteresis and offset smoothing (`include/nosp/neural/SplitStabilizer.hpp`, `src/neural/SplitStabilizer.cpp`) (REOPENED 2026-10-28 batch 30 by the mirror-consistency pass: the master todo.md entry records open work)
- [ ] **prediction-cache**: Quantized pose spatial hash memoization ring cache (`include/nosp/neural/PredictionCache.hpp`, `src/neural/PredictionCache.cpp`) (REOPENED 2026-10-28 batch 30 by the mirror-consistency pass: the master todo.md entry records open work)
- [x] **model-hot-reload**: Background file-watcher and atomic model swapping (`include/nosp/neural/ModelHotReload.hpp`, `src/neural/ModelHotReload.cpp`)
- [x] **viewpoint-coverage-radar**: 2D Lambert projection HUD overlay (`include/nosp/render/ViewpointRadar.hpp`, `src/render/ViewpointRadar.cpp`)
- [ ] **raylib-instanced-renderer**: High-performance `DrawMeshInstanced` pipeline (`include/nosp/render/InstancedRenderer.hpp`, `src/render/InstancedRenderer.cpp`) (REOPENED 2026-10-28 batch 30 by the mirror-consistency pass: the master todo.md entry records open work) [ambigious] [need revision] (CPU/GPU timing open per todo.md)
- [x] **interactive-viewer-templates**: Specialized visualizer preset templates (`include/nosp/render/ViewerPresets.hpp`, `src/render/ViewerPresets.cpp`)
- [x] **run-app-launcher-path-defect**: Fix `scripts/run_app.bat` and `run_app.ps1` binary path from `build/nosp_app.exe` to `build/bin/nosp_app.exe` (`scripts/run_app.bat`, `scripts/run_app.ps1`) — DONE 2026-10-06 (master todo.md:1551); `.agents/todo.md` tick synced 2026-10-15

### Spatial Splitting & Baselines
- [ ] **nosp-neural-index**: View-conditioned `SpatialIndex` adapter for instance culling (`include/nosp/spatial/NOSPNeuralIndex.hpp`, `src/spatial/NOSPNeuralIndex.cpp`) (REOPENED 2026-10-28 batch 30 by the mirror-consistency pass: the master todo.md entry records open work)
- [x] **tinybvh-backend**: Integration of `tinybvh` (binned SAH / SBVH) baseline (`include/nosp/spatial/TinyBVHIndex.hpp`, `src/spatial/TinyBVHIndex.cpp`)
- [x] **hierarchical-split-recursion**: Multi-level greedy top-down labels (`include/nosp/spatial/HierarchicalSplitter.hpp`, `src/spatial/HierarchicalSplitter.cpp`)
- [x] **view-aligned-depth-slicing**: Camera-aligned slicing plane sliding forward/backward to optimize split distance from viewpoint (Difficulty: Medium, Effort: Medium — `include/nosp/spatial/ViewAlignedSplitter.hpp`, `src/spatial/ViewAlignedSplitter.cpp`) — plan: [`.ignore/implementation/plan_view_aligned_depth_slicing.md`](../.ignore/implementation/plan_view_aligned_depth_slicing.md) (Stage 1, Item 1) — plan 🟢 Completed, all five stages in, 36/36 CTest suites and 121/121 Python tests green. The plan's ≥15% traversal-reduction acceptance measurement is deferred to `mesh-asset-pipeline` (no loadable bunny mesh here); see `.ignore/todo/todo.md`.
- [x] **oriented-split-plane-contract**: Formalize `SplitPlane::Oriented` with $\mathbf{n} = -\hat{\mathbf{v}}$ ($h \ge 0$ NEAR side) and synchronize plan docs (`include/nosp/Core.hpp`, `include/nosp/spatial/MeshSplitter.hpp`) — DONE (master todo.md:798); `.agents/todo.md` tick synced 2026-10-15
- [x] **measure-view-depth-traversal-headroom** (synced 2026-10-28: closed in todo_spatial_splitting.md:198, see evidence there): Measure $\ge 15\%$ traversal reduction on the Stanford Bunny once `mesh-asset-pipeline` lands (`tests/spatial/test_view_aligned_splitter.cpp`)
  - **Evidence (2026-10-28, session c226c6d8, run queue T14 (same run as T5)):** MEASURED, criterion UNMET: `bunny_view_depth_headroom` (MSVC and MinGW agree) gives top-quartile box tests, view-depth vs median axis, mean -1.48 % (MinGW -1.481 %, n = 14) against the >= 15 % target; VERDICT UNMET. Left open: the target is not met, so this is not a completed item. The measuring test is `tests/spatial/test_bunny_view_depth_headroom.cpp`, not `test_view_aligned_splitter.cpp`.
- [x] **shared-no-alloc-test-harness** (synced 2026-10-28: closed in todo_spatial_splitting.md:211, see evidence there): Extract shared zero-allocation test harness header replacing duplicated `operator new` counters across suites (`tests/`)
- [x] **oracle-parity-trajectory-families**: Validate 100% oracle parity separately on equatorial, helical, and polar trajectories across 1,024 poses (`tests/spatial/test_view_aligned_splitter.cpp`)
  - **Evidence (2026-10-28, session c226c6d8, run queue T15):** `ctest -R view_aligned_depth_slicing -V` (MSVC `build/`, Passed 5.7 s): trajectory[equatorial], [helical], [polar] each 1024 poses x 19 candidates, oracle parity 100 % (leaks 0, duplicates 0, 19456/19456 candidates matched); the 1024-pose orbit conservation/containment/determinism group also holds.
- [x] **depth-sweep-latency-budget** (synced 2026-10-28: closed in todo_spatial_splitting.md:243, see evidence there): Optimize 19-candidate depth sweep to achieve $< 50\,\mu\text{s}$ target (`src/spatial/OptimalSliceEvaluator.cpp`)

### Machine Learning & Training Pipeline
- [x] **model1-generalizer-trainer**: Standalone PyTorch training script with hybrid loss (`tools/training/train_model1.py`, `tools/training/nosp_train/loss.py`)
- [x] **offline-headroom-evaluator**: Headless CLI tool re-scoring predicted splits vs brute-force optimum (`include/nosp/spatial/HeadroomEvaluator.hpp`, `src/spatial/HeadroomEvaluator.cpp`)
- [x] **ablation-study-matrix**: Systematic ablation matrix runner (`tools/training/nosp_train/ablations.py`, `tools/training/run_ablations.py`)
- [x] **view-aligned-depth-training**: Multi-head model architecture and loss training for camera-relative split distance (`tools/training/nosp_train/model1.py`, `tools/training/train_model1.py`)
- [x] **regenerate-dataset-schema-v2**: Re-run `DatagenMain.cpp` to emit 5,000-record v2 dataset with populated `viewDepthBestT`/`Distance`/`HeadroomPct` (`src/spatial/DatagenMain.cpp`) — DONE (master todo.md:1274); `.agents/todo.md` tick synced 2026-10-15
- [x] **view-depth-mode-classification-head**: Add 4-way learned split mode classification head alongside 3-wide axis head (`tools/training/nosp_train/model1.py`) (synced 2026-10-28 batch 30: done; the mirror-consistency evidence pass found it implemented, see the other tracker copy)
- [x] **model2-lut-view-depth-output**: Extend Model 2's learned LUT with continuous camera-relative view-aligned split distance (`tools/training/export_model2_onnx.py`) (synced 2026-10-28 batch 30: done; the mirror-consistency evidence pass found it implemented, see the other tracker copy)
- [x] **train-model1-dataset-branch-fix**: Fix non-synthetic dataset tuple unpacking in `train_model1.py` (`tools/training/train_model1.py`) — DONE (master todo.md:1264); `.agents/todo.md` tick synced 2026-10-15

### Interactive Feature Examples (`build/examples/`)
- [x] **feature-example-demos**: Standalone interactive Raylib executables for new engine features (Difficulty: Medium, Effort: Medium — `src/render/*Demo.cpp`, `src/spatial/*Demo.cpp`, `CMakeLists.txt`) — plan: [`.ignore/implementation/plan_feature_example_demos.md`](../.ignore/implementation/plan_feature_example_demos.md) (Stage 1, Item 1) — DONE (master todo.md:1536); `.agents/todo.md` tick synced 2026-10-15
  - [x] `nosp_viewpoint_radar_demo` (`src/render/ViewpointRadarDemo.cpp` $\to$ `build/examples/nosp_viewpoint_radar_demo.exe`)
  - [x] `nosp_instanced_renderer_demo` (`src/render/InstancedRendererDemo.cpp` $\to$ `build/examples/nosp_instanced_renderer_demo.exe`)
  - [x] `nosp_viewer_presets_demo` (`src/render/ViewerPresetsDemo.cpp` $\to$ `build/examples/nosp_viewer_presets_demo.exe`)
  - [x] `nosp_neural_index_demo` (`src/spatial/NOSPNeuralIndexDemo.cpp` $\to$ `build/examples/nosp_neural_index_demo.exe`)
  - [x] `nosp_tinybvh_demo` (`src/spatial/TinyBVHDemo.cpp` $\to$ `build/examples/nosp_tinybvh_demo.exe`)
  - [x] `nosp_headroom_evaluator_demo` (`src/spatial/HeadroomEvaluatorDemo.cpp` $\to$ `build/examples/nosp_headroom_evaluator_demo.exe`)

### Scripts & Developer Tooling Scaffolding
- [x] **scripts-modular-folder-restructure** (synced 2026-10-28: done in batch 18, see .ignore/todo/todo.md): Restructure loose root scripts in `scripts/` into specialized focused sub-directories (`build/`, `setup/`, `run/`, `dashboard/`, `ml/`) with root delegation wrappers (`scripts/`)
- [ ] **root-directory-hygiene-cleanup**: Relocate loose scratch scripts, third-party vendor zips/installers, and misplaced task docs out of repository root (`tools/training/scratch/`, `external/archive/`, `.ignore/todo/ambiguity/`, `scripts/`)

---

## Completed Milestones

- [x] **M0: Buildable Skeleton & Foundations** (CMake targets, core geometry math, frustum extractor, headless mesh pipeline)
- [x] **M1: Ground-Truth Dataset Pipeline** (Stanford Bunny dataset generation, Fibonacci viewpoint sampler, optimal slice evaluator, batch data collector)
- [x] **Phase 1B Classical Spatial Baselines** (Brute Force oracle, Uniform Grid, Octree, BVH, Indexicon KDTree/Quadtree/RTree, PCA-oriented index)
