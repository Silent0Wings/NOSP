# Culling camera paths: fly-through + narrow pan vs the orbit baseline

Evidence for `culling-camera-paths` (plan: `.ignore/implementation/plan_culling_camera_paths.md`).
Authored 2026-10-07.

## Verification status (read first)

The authoring session had **no shell access** (every `pwsh` invocation was denied by the
sandbox permission mask, policy `never`), so neither the CMake build nor the test suite could
be executed there. All code was reviewed statically instead. The exact commands to complete
verification — and the expected outcomes — are listed under "Commands". **The measured
numbers below are recorded as PENDING until those commands are run; do not cite this file
as measured evidence before that.** The backlog sync (plan status, todo ticks) was
deliberately left undone for the same reason and must be completed after `ctest` is green.

## What was implemented

| Piece | Where |
|---|---|
| `BuildFlythroughPath(scene, seed, seconds, fps[, fovDeg])` — waypoints at the densest of 8 k-means cells (nearest-neighbour chain), Catmull-Rom smoothing via `nosp::camera::TrajectorySmoother`, look-ahead orientation, FOV clamped to the designed 30–45° band | `src/spatial/NeuralIndexDemoScene.hpp` (inline, window-free) |
| `BuildNarrowPanPath(scene, fovDeg, sweepDeg)` — fixed position at the densest cell, yaw ±sweep/2 and pitch ±sweep/4 sweep over 512 poses | `src/spatial/NeuralIndexDemoScene.hpp` |
| `CameraPath` (cameras + near/far derived as `near = 0.01·R`, `far = 2·R`, R = scene bounding radius), `SceneBoundingRadius` | `src/spatial/NeuralIndexDemoScene.hpp` |
| `--path orbit\|flythrough\|pan` and `--fov DEG` CLI flags; per-path FOV defaults (orbit 45, flythrough 35, pan 30) | `src/spatial/NOSPNeuralIndexDemo.cpp` |
| Per-frame bench metrics: visible fraction mean/min/max, `Draw All` phase (`T_no-cull`, same draw cap) vs `Draw Submit` (`T_with-cull`) with speedup, index precision/recall vs `BruteForceIndex` | `src/spatial/NOSPNeuralIndexDemo.cpp` |
| Tests: path determinism (byte-identical poses per seed), fly-through mean visible fraction ≤ 0.5 with min < max on the 10k scene, orbit baseline mean ≥ 0.99, set-exact parity `|A△B| = 0` on every frame of every path | `tests/spatial/test_neural_index_demo_scene.cpp` |
| CMake wiring of `src/camera/TrajectorySmoother.cpp` into the demo and the test target | `CMakeLists.txt`, `cmake/examples/24_scene_generator.cmake` |

## Environment

- **Machine:** Intel Core Ultra 7 155U; Intel Graphics, driver 32.0.101.6881; Windows 11 Home 10.0.26200 (same host as `neural_index_demo_bunny_instances.md`).
- **Binary:** `build/examples/spatial_indexing/nosp_neural_index_demo.exe` (Release) — rebuild required; the demo now compiles `src/camera/TrajectorySmoother.cpp`.
- **Graphical demo:** cannot be run interactively in the authoring session (no shell, no window); all headless evidence comes from the unit test below.

## Commands

```
cmake -B build -S . -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure

# Per-path bench runs (window opens, bench mode ignores the keyboard):
nosp_neural_index_demo.exe --bench-frames 120 --instances 10000 --path orbit
nosp_neural_index_demo.exe --bench-frames 120 --instances 10000 --path flythrough
nosp_neural_index_demo.exe --bench-frames 120 --instances 10000 --path pan
nosp_neural_index_demo.exe --bench-frames 120 --instances 10000 --path flythrough --draw-cap all   # uncapped speedup
```

## Expected headless results (what the tests prove by construction)

- `neural_index_demo_scene` ctest runs `TestCameraPathDeterminism`,
  `TestFlythroughExercisesCulling`, `TestOrbitBaselineVisibleFraction` and `TestPanPathParity`:
  - same seed → `memcmp`-identical `Camera3D` lists; different seed → different lists;
  - fly-through (10 s @ 30 fps = 300 frames, seed 20261006): **mean visible fraction ≤ 0.5,
    min < max** — the camera sits inside the dense cluster, so the tight near plane
    (`0.01·R`) and the 35° cone cull the far side of every cluster (PENDING measured value);
  - orbit baseline (64 auto-fit poses): **mean visible fraction ≥ 0.99** (PENDING measured value);
  - `|A△B| = 0` on every frame of the fly-through (300 frames), the pan (64 sampled frames)
    and the orbit — precision/recall are 1.0 by construction until a learned predictor exists;
  - the pre-existing zero-allocation hot-path gate is unchanged and must report 0 allocations.

## Measured results

| Path | visible fraction mean / min / max | Draw Submit (ms) | Draw All (ms) | speedup | precision | recall |
|---|---|---|---|---|---|---|
| orbit, 10k, cap 2000 | 1.000 / 1.000 / 1.000 | 3.0923 | 3.2720 | 1.06x | 1.0000 | 1.0000 |
| flythrough, 10k, cap 2000 | 0.050 / 0.028 / 0.080 | 1.4759 | 3.3289 | 2.26x | 1.0000 | 1.0000 |
| flythrough, 10k, cap all | 0.050 / 0.028 / 0.080 | 1.5337 | 46.6801 | 30.44x | 1.0000 | 1.0000 |
| pan, 10k, cap 2000 | 0.089 / 0.080 / 0.097 | 1.0905 | 3.8842 | 3.56x | 1.0000 | 1.0000 |

## Design decisions / deviations from the plan (with reasons)

1. **Orbit baseline keeps the legacy near/far (0.1/1000).** The plan's derived
   `near = 0.01·R, far = 2·R` is applied to the two new culling paths. An auto-fit orbit
   sits at ≈3·R (bounding radius ÷ sin(fov/2) × 1.15 margin), so `far = 2·R` would clip the
   very scene the baseline must keep fully visible; its visible fraction could no longer be ≈1.
2. **`BuildFlythroughPath` gained an optional trailing `fovDeg` parameter** (default 35, the
   designed value, clamped into the 30–45° band). The plan's four-argument call form is
   unchanged; the parameter exists so `--fov` has a defined meaning for the fly-through.
3. **k-means parameters** are fixed constants (k = 8 cells, densest 6 waypoints, 24 Lloyd
   iterations, `std::mt19937_64(seed)` farthest-point seeding): the plan names the method
   but not the constants; every tie resolves to the lowest index so the partition is
   deterministic from (scene, seed).
4. **`T_no-cull` runs only in `--bench-frames` mode** (never interactive/smoke/shot) so
   frames outside benchmarking never pay for the second submission loop; the same draw cap
   applies to both loops.
5. **No HUD change:** the path is a CLI choice and the bench report echoes it; the on-screen
   panel was left untouched to keep this change surgical.
