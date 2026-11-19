# Implementation Plan: Path-Specialized Partition (one tree built for a guaranteed camera path)

**Feature Name:** `path-specialized-partition`
**Plan Status:** 🟡 Partial (2026-10-16) — Stage 1 Items 1-2 and Stage 2 Items 1-3 (`PathRaySet`, `PathWeightedBuilder`) built and tested for idea 26; `nosp_path_tree` (report, `--visual`), plots and measurement still open.
**Backlog entry:** `.ignore/todo/todo.md` → section M (entry `path-specialized-partition`); mirrored in `.ignore/todo/todo_spatial_splitting.md`
**Depends on:** nothing unbuilt. Reuses `ReadPosesCsv` (`include/nosp/spatial/DatasetProvenance.hpp:159`), `SplitConstrainedBuilder::BuildDefaultSAH` (`include/nosp/spatial/SplitConstrainedBuilder.hpp:90`), `TraceRaySet` + `CompositeTraversalCost` (`include/nosp/spatial/TraversalKernel.hpp:197`, `:71`), `OrbitTrajectory::GreatCircle` / `Helix` (`include/nosp/camera/OrbitTrajectory.hpp`), `BuildFlythroughPath` / `BuildNarrowPanPath` (`src/spatial/NeuralIndexDemoScene.hpp`), the camera ray grid used by `ViewpointMetricProfiler`.
**Compared against:** static SAH (`BuildDefaultSAH`); the best single root plane for the whole path (153 axis candidates, summed path cost); the per-frame oracle root split (upper bound for a root-only method, not reachable by one static tree).
**Related, not the same:** `model2-learned-lut` (memorizes a model over a path, still infers, has an off-path fallback), `cached-partition-buckets` (n trees switched by sphere region), §K `offline-bake-tool` (bakes model answers over a pose grid). None of them changes the tree *below* the root for a known ray workload.

**Target Files:**
- `include/nosp/spatial/PathRaySet.hpp`, `src/spatial/PathRaySet.cpp` (new: poses → per-frame ray batches, frame weights, path fingerprint)
- `include/nosp/spatial/PathWeightedBuilder.hpp`, `src/spatial/PathWeightedBuilder.cpp` (new: top-down builder whose split cost uses the path's measured ray distribution)
- `src/tools/PathTreeMain.cpp` (new executable `nosp_path_tree`, headless report + `--visual`)
- `src/tools/PathTreeVisual.cpp` (new: raylib view of the path, the tree depth over the mesh, per-region ray density)
- `tools/training/plot_path_tree.py` (new: per-frame cost curve, depth-vs-ray-density scatter)
- `tests/spatial/test_path_ray_set.cpp`, `tests/spatial/test_path_weighted_builder.cpp` (new)
- `CMakeLists.txt`

**Architectural References:** `architectural_solution.md` §3.1 (composite cost Ct·box + Ci·tri, ray grid); `TraversalKernel.hpp:62-70` (why box tests alone are gameable); `design_intent.md` §1.2 (benefits measured, not inferred).

---

## 1. Problem Statement & Scope

### 1.1 Problem (user, 2026-10-17)
If the camera path is **defined and guaranteed** (cinematic track, fixed game or surveillance camera, authored fly-through), the partition does not have to be good for every view. It only has to be good for the rays that path will actually cast. Example: if the path rarely sees the back of the bunny, the back can be grouped into a **shallow, coarse subtree** (few big leaves), and the depth budget goes to the regions the path hits often. The partition then varies with the path.

SAH assumes rays come uniformly from all directions (hit probability ∝ child surface area). For a known path that assumption is wrong, and the gap is the opportunity.

### 1.2 Decisions (user, 2026-10-17)
| Question | Decision |
|---|---|
| What is produced | **One static tree for the whole path**, weighted by the path's ray distribution. No switching, no inference, no rebuild at runtime. |
| How the path is given | **An ordered pose file** in the `ReadPosesCsv` format (the one `nosp_datagen --poses` reads). The existing generators (great circle, helix, fly-through, pan) write such a file. The file's sha256 goes into the tree's provenance. |

### 1.3 Open decisions (owner; the plan's defaults are marked and are used until decided)
| # | Question | Default in this plan |
|---|---|---|
| D1 | Which rays count: primary rays only, or also frustum-culling queries? | Primary rays only (the same camera ray grid the labeler uses). Frustum queries can be a second workload later. |
| D2 | Frame weighting: does every frame count equally, or by dwell time (slow segments count more)? | Equal per frame. A frame **is** dwell time at a fixed fps. |
| D3 | How strongly to trust the measured distribution vs SAH (`α` in §1.4) | Sweep `α ∈ {0, 0.25, 0.5, 0.75, 0.9, 1.0}` and report all; no default is claimed before the measurement. |
| D4 | Held-out rays: what counts as "the same path" for validation? | The same path sampled at half-frame offsets plus per-pixel sub-sample jitter (§1.4). |
| D5 | Leaf size limit for never-hit regions (`BuildConfig::leafSize` is capped at 64) | Never-hit regions collapse to leaves of up to 64 primitives; a bigger cap needs a FlatBVH layout check first (Risk R2). |

### 1.4 Definitions
- **Path** `Π = (π_1 … π_F)`: ordered poses from the pose file (position, orientation, fov, near/far as `ReadPosesCsv` gives them).
- **Training rays** `R_train`: for each frame, the `W×H` camera ray grid of the labeler (default 64×64). All frames pooled, frame weight `w_f = 1/F` (D2).
- **Held-out rays** `R_test`: the same path at `π_{f+½}` (pose interpolation between consecutive frames: position lerp, orientation slerp), plus the frame poses with a seeded sub-pixel jitter on every ray. They are never used by the builder.
- **Ray-entry probability** for a candidate child box `B` under parent box `P`: `p_ray(B|P) = (Σ rays whose segment [0, t_hit_ref] enters B) / (Σ rays entering P)`. `t_hit_ref` is the ray's first hit in the SAH reference tree, so rays stopped by nearer geometry do not count for boxes behind it (this is what makes the "back of the bunny" cheap). Rays that miss the mesh use `t = far`.
- **Path-weighted split cost** at a node: `C(split) = Ct + Ci · Σ_child p(child) · N_child`, with `p(child) = α · p_ray(child|P) + (1 − α) · SA(child)/SA(P)`. `α = 0` is exactly SAH, `α = 1` is purely measured. A node with fewer than `k_min` training rays (default 1) becomes a leaf, split only to keep `N ≤ leafSize_cold` (D5).
- **Path cost** of a tree `T`: `C_path(T) = Σ_f w_f · CompositeTraversalCost(TraceRaySet(T, rays_f))`, the same ground truth every other entry uses. All comparisons use the SAME ray batches.
- **Gain**: `g = 1 − C_path(T_path) / C_path(T_SAH)` on `R_train` and on `R_test`.

### 1.5 Goals
1. `nosp_path_tree --poses FILE --mesh MESH` builds `T_path` for a path and reports `C_path` vs static SAH and vs the best single root plane, on training and held-out rays.
2. A path set that tests the claim both ways: the "rarely sees the back" case (a front-only arc), and controls where it should **not** help much (a full great circle, a helix covering both hemispheres).
3. A visual check: the mesh colored by tree leaf depth next to the per-region ray density, so "the back got shallow" can be seen, not only read.
4. An `α` sweep (D3) with the result reported as measured, including if `α = 0` (SAH) wins.

### 1.6 Non-Goals
- No neural model and no runtime switching (that is `cached-partition-buckets`).
- No claim that the result is optimal. The builder is greedy top-down like SAH.
- No dynamic or deforming meshes. The tree is only valid for this mesh and this path (both fingerprints are checked).

## 2. Architectural Principles & Golden Rules
- **Measure on the same rays.** `C_path` for every entrant comes from `TraceRaySet` on identical ray spans; composite cost is reported, box tests alone never.
- **Held-out is separate.** `R_test` is built from different poses and jitter than `R_train` and is never seen by the builder. Training-ray gains are labelled "in-sample".
- **No synthetic geometry.** The bunny (`external/3d/bunny.obj.txt`) and the existing culling scene only. A test fixture may transform real triangles (scale, rotate), never invent them.
- **Fingerprint chain.** The output tree file records the mesh sha256, the pose-file sha256, `α`, `k_min`, `W×H`. Loading it with another mesh or path is refused (exit 2), never silently used.
- **Determinism.** Same inputs → byte-identical tree; parallel ray counting is reduced in a fixed order.
- **Zero allocation where the repo requires it.** Building is offline and may allocate. Runtime traversal is the unchanged `FlatBVH` kernel.
- **Long runs need the owner's OK** (memory: no long re-runs without asking), and timing runs record AC power first.

## 3. Baseline State (verified 2026-10-17 in the working tree)
- Pose file IO exists: `ReadPosesCsv` (`DatasetProvenance.hpp:159`, used by `BatchDataCollector.cpp:227` with a sha256 of the file); `nosp_datagen --poses FILE` / `--dump-poses FILE` (`src/spatial/DatagenMain.cpp:389-397`).
- Builders: `BuildDefaultSAH`, `BuildWithSplit`, `BuildWithSplitTree` (`SplitConstrainedBuilder.hpp:90-190`), binned SAH with `BuildConfig {leafSize ≤ 64, binCount, maxDepth, Ct = 1.0, Ci = 1.2}`. No builder takes a ray distribution today (grep for ray-weighted building finds nothing).
- Cost: `TraceRaySet` (counted path, per-ray `RayHit` optional) and `CompositeTraversalCost`.
- Paths: `OrbitTrajectory::GreatCircle` / `Helix`; `BuildFlythroughPath` / `BuildNarrowPanPath`; `RuntimeReplay.hpp` paths (static, orbits, jitter, revisit, teleport). Whether a **partial arc** (front-only) can be generated directly is unverified; if not, Stage 1 Item 3 writes it as a pose file from `GreatCircle` by keeping a frame range.

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
**Stage 1, Item 1: `PathRaySet`** (`nosp::spatial`). `Build(poses, W, H, mode = Train | HalfFrame | Jitter, seed)` → contiguous `std::vector<Ray>` with per-frame offsets and weights; `Fingerprint()` = sha256 of the pose file + `W,H,mode,seed`.
**Stage 1, Item 2: `PathWeightedBuilder`** (`nosp::spatial`). `Build(tris, const PathRaySet&, const PathBuildConfig&, BuildArena&) → FlatBVH`, with `PathBuildConfig { BuildConfig base; float alpha; uint32_t kMin; uint16_t leafSizeCold; }`. `alpha = 0` must reproduce `BuildDefaultSAH` bit for bit (HTP `G`).
**Stage 1, Item 3: Path files.** `nosp_path_tree --write-path {great_circle|helix|front_arc|flythrough|pan} ... --out FILE` writes `ReadPosesCsv`-format files so every path is a file.

### Stage 2: Core Algorithm & Implementation
**Stage 2, Item 1: Reference hits.** Trace `R_train` once through the SAH tree to get `t_hit_ref` per ray (clips each ray segment).
**Stage 2, Item 2: Ray counting per candidate.** At each node, for each binned candidate, count training rays whose clipped segment enters each child AABB (slab test). Rays are filtered to those entering the node, so the work shrinks with depth. Ray indices are partitioned in place like primitives.
**Stage 2, Item 3: Split choice and cold leaves.** Cost per §1.4; nodes with `< k_min` rays stop splitting by cost and only split to respect `leafSizeCold`.
**Stage 2, Item 4: Executable `nosp_path_tree`.** Report `C_path` (train / held-out) for SAH, best single root plane, and `T_path` per `α`; leaf-depth histogram split into "hit" and "cold" regions; output `path_tree_<path>.md` + CSV + `.nosppt` (tree + provenance).
**Stage 2, Item 5: Visual mode.** `--visual [--smoke N] [--smoke-shot PNG]`: mesh colored by leaf depth, per-triangle training-ray hit density beside it, path trail and current frustum; key to step frames with a per-frame cost bar SAH vs `T_path`. Every number on screen is a report field.
**Stage 2, Item 6: Plots.** `plot_path_tree.py DIR`: per-frame cost ratio curve, `α` sweep curve (train vs held-out), depth-vs-density scatter.

### Stage 3: Verification, Parity & Benchmarking
**Test Suite (HTP):**
- `U` `PathRaySet` is deterministic and its frame offsets are consistent; the clipped-segment entry test matches a brute-force per-ray box test; cold-leaf rule respects `leafSizeCold`; `α` outside [0,1] is refused.
- `G` `α = 0` is bit-identical to `BuildDefaultSAH`; every `C_path` comes from `TraceRaySet` on the same ray span; held-out rays share no pose with training rays.
- `N` mismatched mesh or pose-file sha256 → exit 2; empty or 1-pose path → exit 2; a path that never hits the mesh → reported, no fake gain.
- `D` byte-identical `.nosppt` across runs and thread counts.
- `V` `nosp_path_tree --visual --smoke 20` (CTest, smoke label).
- `I` bunny: front_arc, great_circle, helix; the culling scene: flythrough, pan.
- `E` `.ignore/benchmark_results/path_specialized_partition.md`: per path and `α`, train and held-out gain vs SAH and vs the best root plane, cold-leaf share, build time; machine and power state recorded.

## 5. Definite Acceptance Criteria
1. `α = 0` reproduces SAH exactly (test).
2. Per path, train **and** held-out `C_path` for SAH, best root plane and `T_path` (all `α`) are reported from the same rays.
3. The front-arc case shows (or measurably fails to show) a shallower tree over the cold region, in both the depth histogram and the visual.
4. The controls (great circle, helix) are reported the same way; if `T_path` does not beat SAH there, that is recorded as the expected result, not hidden.
5. No claim of benefit beyond the measured paths and mesh.

## 6. Risks & Mitigations
| # | Risk | Mitigation |
|---|---|---|
| R1 | Overfitting to the training frames (gain in-sample only) | Held-out half-frame + jitter rays (D4); the `α` sweep shows where in-sample and held-out diverge. |
| R2 | Cold leaves bigger than 64 primitives break the FlatBVH layout | Cap at 64 (D5) until `FlatBvhValidate` is checked with larger leaves. |
| R3 | Ray counting per candidate is slow (rays × bins × nodes) | Ray filtering per node; measure build time and report it; ask before long runs. |
| R4 | The ray clip could depend on the reference tree (`t_hit_ref` comes from the SAH tree) | The first hit is a property of the geometry, not the tree; assert in a test that the first-hit `t` from `T_path` equals the SAH one for every ray. |
| R5 | The headroom on the bunny is small (the oracle root split is ~2–3 % under SAH in earlier reports) | This entry changes the whole tree, not only the root, so the ceiling differs; it is measured, not assumed either way. |
| R6 | Literature overlap (ray-distribution-aware BVH construction, e.g. "RDH" by Bittner & Havran) is from memory | Verify the references before citing them in any report. |

## 7. Verification Commands
```
cmake --build build --target nosp_path_tree nosp_path_tree_tests
ctest --test-dir build -R "path_(ray_set|weighted_builder|tree_visual_smoke)"
build/bin/nosp_path_tree --write-path front_arc --mesh external/3d/bunny.obj.txt --frames 180 --out build/path_tree/front_arc.poses
build/bin/nosp_path_tree --poses build/path_tree/front_arc.poses --mesh external/3d/bunny.obj.txt --alpha-sweep --out .ignore/benchmark_results/path_tree/
python tools/training/plot_path_tree.py .ignore/benchmark_results/path_tree/
build/bin/nosp_path_tree --poses build/path_tree/front_arc.poses --mesh external/3d/bunny.obj.txt --visual
```
