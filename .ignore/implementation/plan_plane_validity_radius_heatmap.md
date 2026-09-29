# Implementation Plan: Plane Validity Radius Heat Map (measured hysteresis for skipping inference)

**Feature Name:** `plane-validity-radius-heatmap`
**Plan Status:** 🔵 In Progress
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, section D (entry `plane-validity-radius-heatmap`); mirrored in `.ignore/todo/todo_raylib_integration.md`
**Depends on:** `bunny-ground-truth-dataset` (anchor labels); `collection-campaign-runner` (optional: overall-best plane across categories as the anchor plane); `runtime-inference-replay-runner` (path test + model phase); `jitter-label-stability` (noise floor reference)
**Calibrates:** `pose-delta-hysteresis` (the hand-picked 0.05·R / 2.5° thresholds in `PredictionCache::IsCameraDirty` and the controller's `ShouldRefit`), `split-temporal-stabilizer`
**Target Files:**
- `include/nosp/camera/NeighborhoodSampler.hpp`, `src/camera/NeighborhoodSampler.cpp` (new: deterministic perturbed poses around an anchor)
- `include/nosp/spatial/OptimalSliceEvaluator.hpp`, `src/spatial/OptimalSliceEvaluator.cpp` (expose `ScoreFixedPlane`; no label change)
- `include/nosp/spatial/PlaneRetentionProbe.hpp`, `src/spatial/PlaneRetentionProbe.cpp` (new: retention per neighbor, validity radii per anchor)
- `include/nosp/neural/ValidityRadiusMap.hpp`, `src/neural/ValidityRadiusMap.cpp` (new: `.nospvrm` file + runtime `RadiusMapGate`)
- `src/tools/ValidityHeatmapMain.cpp` (new executable `nosp_validity_heatmap`)
- `src/tools/RuntimeReplay.cpp` (from `runtime-inference-replay-runner`: `--refit-gate` option)
- `tools/training/plot_validity_heatmap.py`, `tools/training/tests/test_validity_heatmap.py` (new: PNG heat maps + reader)
- `tests/camera/test_neighborhood_sampler.cpp`, `tests/spatial/test_plane_retention_probe.cpp`, `tests/neural/test_validity_radius_map.cpp` (new)
- `CMakeLists.txt`

**Architectural References:** `architectural_solution.md` §3.1 (cost objective, ray grid), §3.3 (Model 1 inference), §2 (Runtime subgraph: Encoder → ORT → Controller); `design_intent.md` §1.2 (non-unique optima → near-ties are expected); backlog finding F7 (`ShouldRefit`, `PredictionCache`, `SplitStabilizer` have no caller).

---

## 1. Problem Statement & Scope

### 1.1 Problem (user, 2026-10-06)
After the best plane is found for a camera pose, does a small camera move make that plane noticeably worse, or does one plane stay good for a whole neighborhood? If it stays good, the runtime does not need to infer again while the camera stays in that neighborhood. Today:
- the refit gate thresholds (`0.05·R`, `2.5°`) are guesses (`PredictionCache.hpp:12-13,53-55`); nothing measured them;
- nothing knows whether the safe neighborhood is the same everywhere on the sphere (it probably is not: views near a label boundary should be fragile, views in the middle of a stable region robust);
- the gate is not wired into any runtime path (F7), so inference count per path is unmeasured.

### 1.2 Decisions (user, 2026-10-06)
| Question | Decision |
|---|---|
| "97th percentile effectiveness" | **Gain retention ≥ 0.97**: `ρ = (C_SAH − C_held) / (C_SAH − C_opt)` at the neighbor pose |
| Which moves count | **Orbit + zoom + look offset**: camera displacement in any 3D direction plus off-center look rotation |
| Runtime output | **Per-region validity radius map** (heat map over the sphere); skip inference while inside the radius |
| Which plane is held | **Oracle plane first** (works today, upper bound), **Model 1 prediction second** |

Why gain retention, not a raw cost ratio: on real meshes the best plane is often only a few percent cheaper than SAH, so `C_opt / C_held ≥ 0.97` would pass almost everywhere and prove nothing. `ρ` asks how much of the *per-view benefit* survives.

### 1.3 Definitions
- **Anchor** `A`: an orbit pose with its labeled best plane `π_A` (world-space `n, d`). The plane is **held in world space** when the camera moves. That is exactly what happens at runtime when inference is skipped.
- **Neighbor** `N`: a perturbed pose (§4 Stage 2, Item 1). Position displacement `δp = ‖p_N − p_A‖ / R` (R = bounding-sphere radius), look deviation `β` (degrees between N's forward vector and the direction to the object center).
- **Costs at N** (same M×M ray grid generated from N's camera, same composite metric `Ct·box + Ci·tri`):
  - `C_held` = cost of `π_A` scored at N;
  - `C_opt` = cost of N's own best candidate (full labeler at N, same families as the anchor);
  - `C_SAH` = unconstrained SAH tree cost at N.
- **Flat neighbor:** headroom `h = (C_SAH − C_opt) / C_SAH < ε_flat` (default 0.5%). `ρ` is undefined there; such a neighbor **passes iff `C_held ≤ C_opt · (1 + ε_flat)`** and is counted separately (`flatCount`), never silently mixed into `ρ` statistics.
- `ρ < 0` (the held plane is worse than SAH at N) is valid data and is reported.
- **Validity radius** `r*(A)`: the largest position shell `δp_k` such that **every** neighbor on shells `δp_1..δp_k` (with β = 0) passes. **Look tolerance** `β*(A)`: the same rule on the look-offset shells at δp = 0. Worst case over directions is the gate. The 10th percentile over directions is reported beside it, for information only.

### 1.4 Goals
1. Per anchor: retention curves `ρ(δp)` and `ρ(β)` (min / p10 / median over directions), `r*`, `β*`.
2. Heat maps: `r*` and `β*` over the sphere (equirectangular azimuth × elevation PNG plus a 3D colored sphere in `nosp_collection_viewer` when it exists), and a polar per-direction plot for selected anchors.
3. A `.nospvrm` map plus a runtime `RadiusMapGate` that skips inference while the camera stays inside the radius of the last inferred pose.
4. A path test that reports inference count and retention per frame for three gates: every-frame, the fixed thresholds, and the radius map.

### 1.5 Non-Goals
- No change to labels, the scorer, or the dataset schema.
- No new model. The model phase reuses Model 1 through `runtime-inference-replay-runner`.
- No claim that the radius map wins. It is measured against the fixed thresholds and reported either way.
- Not `split-temporal-stabilizer` (frame-to-frame flicker of *predictions*). This entry measures the *geometry's* tolerance; the stabilizer may later read `r*`.

---

## 2. Architectural Principles & Golden Rules
1. **One scorer.** `C_held`, `C_opt`, `C_SAH` all come from the existing `OptimalSliceEvaluator` path. `ScoreFixedPlane` is the file-local `scorePlane` made public, not a second implementation (bit-identity test).
2. **Held means held in world space.** A view-dependent plane (view-depth, camera-frame) is **not** re-derived from N's camera. Its world `n, d` stay frozen.
3. **Build once where the tree does not depend on the camera.** World-space planes produce the same tree from every camera. Only the rays change, so `π_A`'s tree and the 153 axis-candidate trees are built once per mesh and re-traced per neighbor. View-dependent candidates are rebuilt per neighbor. This cache must be bit-identical to the uncached labeler (G gate).
4. **The noise floor is measured, not assumed.** Moving the camera also moves the ray grid, and grid sampling alone can flip a near-tie label (`jitter-label-stability`). Shell 0 re-scores at the anchor with K = 4 sub-pixel grid jitters. Its retention spread is the noise floor printed next to every heat map. A radius that is only "broken" by noise-floor-sized drops is flagged `noise_limited`.
5. **Conservative runtime lookup.** The gate uses the **minimum** `r*` over the k = 3 nearest anchors (by direction). Outside the sampled radius band, the gate falls back to the fixed thresholds and counts the fallback.
6. **Determinism.** Neighbor sets come from (anchor id, seed) only. Output is byte-identical across thread counts. Timing goes in a separate file.
7. **Zero allocation per neighbor** after warm-up (`NOSP_EXPECT_NO_ALLOC`), and `RadiusMapGate::ShouldInfer` is allocation-free and O(k·log n) or better.
8. **Namespaces:** sampler in `nosp::camera`, probe in `nosp::spatial`, map + gate in `nosp::neural`.

---

## 3. Baseline State (verified 2026-10-06)
- `PredictionCache` (`include/nosp/neural/PredictionCache.hpp`): `QuantizationConfig{positionVoxelSize = 0.05, angularStepDeg = 2.5}`, `IsCameraDirty(camera, 0.05f, 2.5f)`, a 64-128 entry ring.
- `DynamicPartitionController::ShouldRefit` (`DynamicPartitionController.hpp:215`) with movement thresholds in `Config` (`:140`); `lastRefitCamera_` (`:339`).
- `SplitStabilizer` (`SplitStabilizer.hpp:9-13`): `consecutiveFrameThreshold = 3`, `offsetDeadband = 0.02`.
- `OptimalSliceEvaluator::EvaluateViewpointWithCachedRays` (`OptimalSliceEvaluator.hpp:69`); `scorePlane` is file-local (`OptimalSliceEvaluator.cpp:136-162`).
- `ViewpointMetricProfiler::GenerateRayGrid(camera, M, seed)` builds the per-camera ray grid.
- `OrbitRig::SafeUp` holds the pole fallback for the camera basis (reuse it for look offsets).
- `runtime-inference-replay-runner` (planned) defines `CameraPathScript` paths: static, slow-orbit, fast-orbit, jitter, revisit, teleport.

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures

**Stage 1, Item 1: `NeighborhoodSampler`** (`nosp::camera`)
```cpp
struct NeighborhoodConfig {
    std::array<float, 8> positionShells{0.0025f, 0.005f, 0.01f, 0.02f, 0.05f, 0.1f, 0.2f, 0.4f}; // δp in units of R
    std::uint32_t        directionsPerShell = 26;   // Fibonacci directions on S² (tangential = orbit, radial = zoom)
    std::array<float, 5> lookShellsDeg{0.5f, 1.0f, 2.0f, 4.0f, 8.0f};
    std::uint32_t        lookBearings = 8;          // directions of the look offset around the forward axis
    std::uint32_t        noiseJitters = 4;          // shell 0: same pose, jittered ray grid
    std::uint64_t        seed = 1337;
};
enum class NeighborKind : std::uint8_t { Noise, Position, Look };
struct NeighborPose {
    Camera3D camera; NeighborKind kind; std::uint8_t shell; std::uint16_t dir;
    float deltaP;   // ‖p − p_A‖ / R
    float betaDeg;  // look deviation from the object center
    std::uint32_t rayJitterSeed;
};
[[nodiscard]] std::uint32_t NeighborCount(const NeighborhoodConfig&) noexcept; // 4 + 8·26 + 5·8 = 252
void GenerateNeighbors(const Camera3D& anchor, Vector3 center, float R,
                       const NeighborhoodConfig&, std::span<NeighborPose> out) noexcept;
```
Position neighbors keep looking at the object center. Look neighbors keep `p_A` and rotate the forward vector by β around the anchor's right/up axes at evenly spaced bearings. Look shells larger than `fovy/2 − objectAngularRadius` are skipped and recorded as `outOfView`, never scored.

**Stage 1, Item 2: `ScoreFixedPlane`**
```cpp
struct FixedPlaneScore { std::uint64_t boxTests, triTests; double composite; bool valid; };
[[nodiscard]] static FixedPlaneScore ScoreFixedPlane(std::span<const Triangle>, const SplitPlane&,
                                                     std::span<const Ray>, EvalScratch&);
```

**Stage 1, Item 3: `PlaneRetentionProbe`** (`nosp::spatial`)
```cpp
struct RetentionSample { std::uint16_t neighborIndex; double cHeld, cOpt, cSah;
                         float rho; bool flat, pass; };
struct AnchorRetention {
    std::uint32_t anchorId; float validRadius;        // r*, units of R (0 = fails at the first shell)
    float lookToleranceDeg;                           // β*
    float noiseFloorRho;                              // min ρ over the noise jitters
    bool  noiseLimited;                               // first failing ρ within the noise floor
    std::array<float, 8> rhoMinPerShell, rhoP10PerShell, rhoMedianPerShell;
    std::array<float, 5> rhoMinPerLook;
    std::uint32_t flatCount, outOfViewCount;
};
enum class HeldPlaneSource : std::uint8_t { Oracle, Model1 };
class PlaneRetentionProbe {
public:
    PlaneRetentionProbe(std::span<const Triangle>, const ProbeConfig&);   // builds the view-independent tree cache
    AnchorRetention ProbeAnchor(const Camera3D& anchor, const SplitPlane& heldPlane,
                                std::span<RetentionSample> samplesOut, ProbeScratch&) const;
};
```

**Stage 1, Item 4: `ValidityRadiusMap` + `RadiusMapGate`** (`nosp::neural`)
```cpp
struct RadiusMapEntry { Vector3 dir; float orbitRadius; float validRadius; float lookToleranceDeg; std::uint8_t flags; };
class ValidityRadiusMap {             // .nospvrm: magic NOSPVRM\0, version, mesh sha256, provenance hash, entries, CRC32
public:
    static ValidityRadiusMap Load(const std::filesystem::path&);   // throws on bad magic/CRC/mesh mismatch
    void Save(const std::filesystem::path&) const;
    [[nodiscard]] float RadiusAt(Vector3 dir, std::uint32_t k = 3) const noexcept; // min over k nearest
    [[nodiscard]] float LookToleranceAt(Vector3 dir, std::uint32_t k = 3) const noexcept;
};
class RadiusMapGate {
public:
    explicit RadiusMapGate(const ValidityRadiusMap&, FallbackThresholds fixed = {0.05f, 2.5f});
    [[nodiscard]] bool ShouldInfer(const Camera3D& now) noexcept;  // true → infer, then OnInferred(now)
    void OnInferred(const Camera3D& at) noexcept;                   // caches r*, β* for the inferred pose
    [[nodiscard]] const GateTelemetry& Telemetry() const noexcept;  // inferences, skips, fallbacks
};
```

### Stage 2: Core Algorithm & Implementation

**Stage 2, Item 1: Sampler.** Fibonacci directions on S² for displacement (the same generator as `OrbitRig`, seeded), so displacement covers tangential moves (orbit) and radial moves (zoom) evenly. Look offsets: rotate the forward vector by β around `cos(φ)·right + sin(φ)·up`, then rebuild up with `SafeUp`.

**Stage 2, Item 2: Probe per anchor.**
```
build π_A tree once (world plane, camera-independent)
for each neighbor N:
    rays ← GenerateRayGrid(N.camera, M, N.rayJitterSeed)
    C_held ← trace π_A tree (rays)                      // no rebuild
    C_SAH  ← trace cached SAH tree (rays)               // no rebuild
    C_opt  ← labeler at N: cached axis trees re-traced + view-dependent candidates rebuilt
    h ← (C_SAH − C_opt)/C_SAH
    flat ← h < ε_flat
    ρ ← flat ? NaN : (C_SAH − C_held)/(C_SAH − C_opt)
    pass ← flat ? C_held ≤ C_opt(1+ε_flat) : ρ ≥ 0.97
r* ← largest shell k with all position neighbors on shells 1..k passing
β* ← largest look shell with all bearings on look shells 1..k passing
noiseLimited ← the first failing ρ ≥ noiseFloorRho − 0.01
```
Anchors: every pose of the bunny dataset's orbit set (default 256 for the heat map; 32 for tests). Parallel over anchors, ordered writer by anchor id.

**Stage 2, Item 3: Executable `nosp_validity_heatmap`.**
```
nosp_validity_heatmap --out DIR [--mesh bunny|PATH] [--anchors N] [--rays M] [--seed S]
                      [--held oracle|model --model PATH.onnx] [--eps-flat 0.005] [--retention 0.97]
                      [--threads T] [--smoke]
```
Outputs in `DIR`: `retention_samples.csv` (one row per neighbor), `anchors.csv` (one row per anchor: az, el, r*, β*, noise floor, flags), `map.nospvrm`, `provenance.json`, `timing.csv`. `--held model` needs the bound Model 1 ONNX from `runtime-inference-replay-runner` and exits 2 when it is missing (no stub).

**Stage 2, Item 4: Heat maps.** `plot_validity_heatmap.py DIR` writes:
- `heatmap_radius.png`, `heatmap_look.png`: equirectangular azimuth × elevation, anchors as cells (spherical Voronoi), one perceptually uniform sequential palette, `noise_limited` cells hatched;
- `retention_vs_distance.png`: ρ min / p10 / median vs δp, one line per anchor, with the noise-floor band;
- `polar_<anchor>.png` for the 4 anchors with the smallest and the 4 with the largest `r*`;
- a 3D overlay in `nosp_collection_viewer` (sphere colored by `r*`), added when that viewer lands.

**Stage 2, Item 5: Path test.** `nosp_runtime_replay --refit-gate every-frame|fixed|radius-map --map map.nospvrm`. Before the model is wired in, `--predictor oracle` runs the labeler as the "inference" (same counting, no ONNX), which tests the gate logic and the oracle upper bound today. Per frame, the replay records `inferred`, `ρ` of the currently held plane against that frame's oracle optimum, and `C_held / C_SAH`.

### Stage 3: Verification, Parity & Benchmarking

| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_neighborhood_sampler.cpp :: counts_and_distances` | 252 neighbors; every position neighbor has `δp` equal to its shell (±1e-6) and looks at the center; every look neighbor has `p == p_A` and `β` equal to its shell (±1e-4°) |
| U | `... :: displacement_covers_radial_and_tangential` | among the 26 directions, at least one is within 15° of radial-in, radial-out and of each tangent axis |
| U | `... :: out_of_view_skipped` | a look shell larger than `fovy/2 − objectAngularRadius` → `outOfView`, never scored |
| D | `... :: deterministic` | same (anchor, seed) → bit-identical poses |
| G | `test_plane_retention_probe.cpp :: score_fixed_plane_bit_identical` | `ScoreFixedPlane(π_A)` at the anchor == the labeler's cost for the same candidate (bit-equal) |
| G | `... :: tree_cache_bit_identical` | `C_opt` with the axis-tree cache == the uncached labeler at 32 neighbors (bit-equal costs, same argmin) |
| G | `... :: held_plane_is_world_fixed` | a view-depth anchor plane: the `n, d` used at every neighbor equal the anchor's (memcmp) |
| U | `... :: rho_at_anchor_is_one` | a noise neighbor with jitter seed 0 → `C_held == C_opt`, ρ = 1 (or `flat`) |
| U | `... :: flat_handling` | a fixture with `C_SAH == C_opt` → `flat`, `ρ` NaN, pass decided by the ε_flat rule, counted in `flatCount` |
| U | `... :: radius_is_monotone_prefix` | a synthetic sample table that fails on shell 4 but passes on shell 5 → `r* = shell 3` (no skipping over a failure) |
| N | `... :: negative_rho_reported` | a held plane worse than SAH at N → ρ < 0 kept in the CSV, pass = false |
| U | `test_validity_radius_map.cpp :: roundtrip_and_crc` | save/load equal; one flipped byte → throws |
| N | `... :: mesh_mismatch_refused` | a map for another mesh sha → throws with both hashes in the message |
| U | `... :: gate_min_of_k_nearest` | map with radii {0.1, 0.02, 0.1} at the 3 nearest anchors → gate uses 0.02 |
| U | `... :: gate_skips_inside_radius` | a move of 0.5·r* → no inference; 1.5·r* → inference; a look rotation > β* → inference |
| U | `... :: gate_fallback_outside_band` | a camera radius outside the sampled band → fixed thresholds used, `fallbacks` incremented |
| U | `... :: gate_no_alloc` | `NOSP_EXPECT_NO_ALLOC` around 10k `ShouldInfer` calls |
| D | `... :: heatmap_thread_invariant` | 1 vs 8 threads → identical `anchors.csv`, `retention_samples.csv`, `map.nospvrm` |
| V | `nosp_validity_heatmap --smoke` (CTest) | 4 anchors × 16 rays, exit 0 |
| N | `... :: held_model_without_model_exit_2` | `--held model` with no ONNX → exit 2, no fallback |
| I | `... :: bunny_32_anchors` | 32 bunny anchors → all outputs exist; the Python reader loads them; the plot script writes all PNGs |
| I | replay `--predictor oracle`, paths slow-orbit / jitter / revisit, gates every-frame / fixed / radius-map | CSVs exist; the every-frame gate has ρ = 1 on every frame |
| E | `.ignore/benchmark_results/plane_validity_heatmap_bunny.md` | the command; the `r*` and `β*` distributions (min / p10 / median / max); the noise floor and the share of `noise_limited` anchors; the heat-map PNGs; the path table: inferences per path and the share of frames with ρ ≥ 0.97 for each gate; the comparison of the measured median `r*` with the hand-picked 0.05·R |

---

## 5. Definite Acceptance Criteria
- `ScoreFixedPlane` and the tree cache are bit-identical to the labeler (100%).
- Heat maps and `.nospvrm` exist for ≥ 256 bunny anchors with the oracle plane, plus the noise floor.
- On the scripted paths with the oracle predictor, the radius-map gate keeps **ρ ≥ 0.97 on ≥ 97% of frames** (the user's 97th-percentile target, applied over frames). Its inference count vs the every-frame and fixed gates is **reported, not gated**: if it saves nothing, the report says so.
- Model phase (after `runtime-inference-replay-runner`): the same table with `--held model`.
- 0 warnings under MSVC `/W4 /WX`; all tests above pass; allocation guards pass.

## 6. Risks & Mitigations
- **Headroom is small on the bunny, so many neighbors are `flat`.** That is a valid result: in flat regions any plane is fine and the radius is large. The report gives `flatCount` per anchor so a large radius cannot be mistaken for a robust optimum.
- **Ray-grid noise looks like sensitivity.** Mitigation: the measured noise floor and the `noise_limited` flag (Golden Rule 4).
- **Cost.** 252 neighbors × 256 anchors ≈ 64.5k neighbor evaluations. The view-independent tree cache makes most of these trace-only; record the wall time in `timing.csv` and reduce `directionsPerShell` only with the change recorded in provenance.
- **Anchors are orbit poses at one radius.** Zoom is covered within ±0.4·R only; beyond that the gate falls back and counts it.

## 7. Verification Commands
```
cmake --build build --config Release --target nosp_validity_heatmap nosp_neighborhood_sampler_tests nosp_plane_retention_probe_tests nosp_validity_radius_map_tests
ctest --test-dir build -C Release -R "neighborhood_sampler|plane_retention|validity_radius|validity_heatmap" --output-on-failure
build\bin\Release\nosp_validity_heatmap.exe --out .ignore\benchmark_results\validity_bunny --mesh bunny --anchors 256 --rays 64
tools\training\.venv\Scripts\python tools\training\plot_validity_heatmap.py .ignore\benchmark_results\validity_bunny
build\bin\Release\nosp_runtime_replay.exe --predictor oracle --path slow-orbit,jitter,revisit --refit-gate radius-map --map .ignore\benchmark_results\validity_bunny\map.nospvrm
```

---

## 8. Execution Progress (2026-09-28 / Remediation Pass)

Stages 1-2 completed; Stage 3 partly done.
Backlog entry remains unchecked pending blocked downstream runner (`runtime-inference-replay-runner`).

### Done (built, warning-free under `/W4 /WX`, CTest green)
- `NeighborhoodSampler` (`include/nosp/camera/`, `src/camera/`): 252 neighbors, deterministic noise jitter offsets derived from `seed`, out-of-view look shells skipped and not written, `GenerateNeighbors` returns written count. Tests: `nosp_neighborhood_sampler_tests` (982 checks).
- `OptimalSliceEvaluator::ScoreFixedPlane`: `ScorePlaneOnRays` shared helper used by labeler and `ScoreFixedPlane`. Full regression suite `nosp_evaluator_tests` passing (575 checks).
- `PlaneRetentionProbe` (`include/nosp/spatial/`, `src/spatial/`):
  - View-independent tree cache: SAH unconstrained tree and 153 axis candidate BVHs built once at probe construction; $\pi_A$ built once per anchor; neighbors re-trace cached trees and build only 19 view-depth candidates. Bit-identity verified against uncached labeler across 32 neighbors (`TestTreeCacheBitIdentical`).
  - Allocation-free neighbor loop: `SplitConstrainedBuilder::BuildWithSplit(..., FlatBVH& outBvh)` builds directly into pre-allocated scratch storage; per-neighbor probe loop verified with zero allocations via `NOSP_EXPECT_NO_ALLOC` (`TestProbeNoAlloc`).
  - Correct float rounding for $c_{held}$ eliminates $\rho > 1$ floating drift.
  - Tests: `nosp_plane_retention_probe_tests` (108 checks).
- `ValidityRadiusMap` + `RadiusMapGate` (`include/nosp/neural/`, `src/neural/`):
  - Version 2 format stores `sampledDeltaR` (0.4·R) with backward compatibility for version 1.
  - `RadiusMapGate::OutsideBand` widened by `sampledDeltaR`, correctly accepting zoom/orbit variations within tolerance.
  - Explicit little-endian native byte order assertion (`static_assert(std::endian::native == std::endian::little)`).
  - Tests: `nosp_validity_radius_map_tests` (50 checks, includes single-orbit gate tests and `NOSP_EXPECT_NO_ALLOC`).
- `nosp_validity_heatmap` CLI (`src/tools/ValidityHeatmapMain.cpp`):
  - Accepts `--threads T` for multi-threaded anchor processing with deterministic ordered output.
  - Accepts `--mesh bunny` alias and resolves mesh paths robustly.
  - `--seed` correctly alters output deterministically.
  - `provenance.json` escapes Windows backslashes and quotes; records `directions_per_shell`, `look_bearings`, `noise_jitters`.
  - `provenanceHash` hashes measurement inputs (independent of `--out` path).
  - `--held model` exits 2 without model fallback.
- Visualization & Python tests:
  - `tools/training/plot_validity_heatmap.py`: decodes `.nospvrm` (CRC32 validation), parses CSVs and JSON, generates `heatmap_radius.png`, `heatmap_look.png`, `retention_vs_distance.png`, and `polar_<anchor>.png`.
  - `tools/training/tests/test_validity_heatmap.py`: verifies binary parsing, corrupted CRC rejection, provenance reading, plot generation, and 1-vs-4 thread output bit-identity (5 checks pass).
- CTest registration:
  - `neighborhood_sampler`: Passed
  - `plane_retention_probe`: Passed
  - `validity_radius_map`: Passed
  - `optimal_slice_evaluator`: Passed
  - `validity_heatmap_smoke`: Passed
  - `validity_heatmap_bunny_integration`: Passed (full 252-neighbor run on Stanford Bunny)

### Plan Decisions & Approvals
1. **Sampler coverage tolerance:** 25° worst-case direction error across 26-direction Fibonacci lattice accepted over ~64 directions to preserve 252 neighbor evaluation budget.
2. **Mesh content hash:** 64-bit FNV-1a content hash accepted over SHA-256 to avoid crypto dependency.
3. **Band widening:** Widened by $\pm 0.4\cdot R$ displacement shell in version 2 `.nospvrm` format.

### Blocked Downstream Items
- `nosp_runtime_replay --refit-gate` and benchmark report (`plane_validity_heatmap_bunny.md`): Blocked on `runtime-inference-replay-runner`.
- `--held model`: Blocked on ONNX runtime / trained Model 1 integration.

