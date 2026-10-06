# Implementation Plan: Fibonacci + Annealed Repulsion Relaxation for OrbitRig

**Feature Name:** `orbit-repulsion-relaxation`
**Plan Status:** 🟢 Implemented 2026-10-06 (default `relaxSteps = 50`, chosen by measurement; see `orbit_relaxation_stats.md`)
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry B5
**Authority:** `design_intent.md` §2 ("Fibonacci sphere lattice, refined by 50–100 annealed repulsion (Thomson/Tammes) steps"); spec `.ignore/Camera sampling/camera_viewpoint_sampling.md` §2.1–§3
**Target Files:**
- `include/nosp/camera/OrbitRig.hpp`, `src/camera/OrbitRig.cpp`
- `tests/camera/test_orbit_rig.cpp`
- `src/camera/OrbitRigDemo.cpp` (toggle: raw vs relaxed, plus a min-spacing readout)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`camera-orbit-generator` is ticked `[x]` in `todo.md`, and its Behaviors line reads "Fibonacci seed → 50–100 annealed repulsion steps → …". The code does not do this:
- `OrbitRig::Generate` (`src/camera/OrbitRig.cpp:141-160`) uses golden-angle azimuth with elevation linear in sin(el), which is a Fibonacci spiral **without any relaxation**;
- a repo-wide grep for `repuls|relax|thomson|tammes` in `src/` and `include/` finds nothing (2026-10-06);
- its sub-tasks `bounding-sphere-fit` and `fibonacci-sphere-sampler` are still `[ ]`.

The design intent explicitly supersedes the drawn layout with Fibonacci + relaxation, so the shipped sampler violates the highest-authority document.

### 1.2 Scope
- Add `OrbitParams::relaxSteps` (default **75**, range [0, 200]; 0 = raw Fibonacci, which keeps the old behaviour available for comparison) and `OrbitParams::relaxSeed` (default 1337).
- After generating unit directions, run annealed repulsion on the unit sphere:
  - forces `f_i = Σ_j (p_i − p_j)/‖p_i − p_j‖³` (Thomson, Coulomb), using O(N²) for N ≤ 4096. This is offline, and 4096² × 75 ≈ 1.3 G flops is acceptable for datagen. Note the cost in the doc;
  - step size `η_k = η_0 · (1 − k/K)` (linear anneal), with η_0 = 0.5 / √N;
  - re-project onto the sphere after each step;
  - accumulate in double precision with a fixed iteration order, so the result is deterministic across platforms and thread counts (the relaxation is single-threaded).
- If the elevation band is clamped (elevMin/elevMax not ±90), relax with the points clamped back into the band after each step.
- Add telemetry `OrbitRig::SamplingStats { minAngularSpacingDeg, meanNearestNeighbourDeg, cvNearestNeighbour }`.

### 1.3 Non-Goals
- No change to camera construction (target, up vector, fov, projection).
- No trajectory paths (that is `trajectory-mode`).

## 2. Golden Rules
1. **The datagen and every viewer must get identical poses** from identical `OrbitParams`. The relaxation must be a pure function of (N, band, relaxSteps, relaxSeed).
2. **Default changes are dataset-breaking.** Changing the default to relaxed changes every pose, so `bunny-ground-truth-dataset` must regenerate *after* this lands, or record `relax_steps` in provenance. Recommended order: land this first.
3. **Poles and both hemispheres stay covered** (design intent §2).

## 3. Baseline State (verified 2026-10-06)
- `OrbitParams` fields: `include/nosp/camera/OrbitRig.hpp:11-19`.
- `Generate` loop: `src/camera/OrbitRig.cpp:150-175`; `kGoldenAngle` azimuth; `SafeUp` for the up vector.
- `tests/camera/test_orbit_rig.cpp` exists (extend it; do not create a new suite).

## 4. Implementation Stages
1. Factor direction generation into `GenerateDirections(N, band) -> std::vector<DVec3>`.
2. `RelaxDirections(dirs, steps, seed, band)` (a seeded tiny jitter breaks exact symmetry before step 0).
3. `ComputeSamplingStats(dirs)`.
4. `Generate` = directions → relax → scale/translate → Camera3D (unchanged).
5. Demo: `R` toggles raw/relaxed live; the HUD shows min-spacing and the CV of nearest-neighbour distance.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_orbit_rig.cpp :: relax_improves_min_spacing` | N ∈ {64, 256, 1024}: relaxed min angular spacing ≥ 1.05 × raw min spacing |
| U | `... :: relax_raises_min_over_mean` | relaxed min/mean NN ratio > raw ratio + 0.02. **Corrected 2026-10-06:** the original row ("relaxed NN CV < raw CV") was a wrong expectation. The raw spiral already has CV ≈ 0.01, and Thomson-relaxed sets carry lattice defects (see `orbit_relaxation_stats.md`) |
| U | `... :: relaxed_points_on_sphere` | ‖p‖ = R ± 1e-5·R for every pose |
| U | `... :: both_hemispheres_and_poles` | N = 256 full band: counts above and below the equator differ by ≤ 2; ∃ pose with elevation > 80° and ∃ one < −80° |
| U | `... :: band_respected` | elev band [−30, 60]: every relaxed pose stays inside it |
| N | `... :: relax_steps_out_of_range` | relaxSteps = 1000 → rejected with a stderr notice and clamped to 200 (consistent with the existing param-validation style) |
| D | `... :: deterministic_bitwise` | two calls with the same params → bit-identical positions |
| D | `... :: zero_steps_equals_legacy` | relaxSteps = 0 reproduces the pre-change poses bit-for-bit (a frozen 8-pose golden table captured before the change) |
| G | `... :: no_ring_collinearity` | relaxed N ∈ {256, 1024}: max poses within **±0.05°** of any latitude ≤ √N/2 (a ring layout puts ≈ √N there). **Corrected 2026-10-06:** the original 0.5° window is wider than the mean latitude spacing at N = 256 (≈ 0.7°), so it fails on any well-spread set |
| V | `nosp_orbit_demo --smoke` | exits 0 |
| E | `.ignore/benchmark_results/orbit_relaxation_stats.md` | raw vs relaxed stats for N = 64/256/1024/4096 + timing |

## 6. Risks & Mitigations
- **O(N²) at N = 4096 is slow in Debug.** Tests use N ≤ 1024; the E artifact is generated in Release.
- **Determinism across compilers.** Use double precision, fixed loop order and no FMA-sensitive reductions (use a pairwise sum or Kahan if a cross-compiler test shows drift).

## 7. Verification Commands
```
ctest --test-dir build -C Release -R orbit --output-on-failure
build\bin\nosp_orbit_demo.exe
```

## 8. Done When
- The relaxation is implemented and on by default; the design-intent sampling method is what the datagen uses.
- `camera-orbit-generator`'s sub-tasks are reconciled with the code (ticked or annotated).
- The stats artifact exists.
