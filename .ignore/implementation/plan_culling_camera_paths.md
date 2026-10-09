# Implementation Plan: Camera paths that actually exercise culling

**Feature Name:** `culling-camera-paths`
**Plan Status:** 🟢 Completed
> [!NOTE]
> Source: solutions supplied by the user on 2026-10-07 and recorded in `.ignore/open_questions.md` (A5). Facts marked *verified* were checked in this repository; everything else is the received method, not yet measured.

**Target Files:** `src/spatial/NOSPNeuralIndexDemo.cpp` (`--path orbit|flythrough|pan`, `--fov`); `src/spatial/NeuralIndexDemoScene.hpp` (path builders, window-free); `tests/spatial/test_neural_index_demo_scene.cpp`; `.ignore/benchmark_results/culling_camera_paths.md`.

**Architectural References:** `.ignore/architectural_solution.md` §3.4 (fairness: every backend uses the same frustum); `include/nosp/camera/TrajectorySmoother.hpp` (Catmull-Rom smoother, reused for the spline).

## 1. Problem & Scope
- On the auto-fit orbit, every instance is visible on every frame, so the demo measures "return everything", not culling (verified 2026-10-07: visible 10000/10000 in every 10k run).
- **Received design:**
  - **primary:** an interior fly-through through the dense cluster, FOV 30–45°, tight near/far, smooth translation, 10–30 s;
  - **secondary:** a fixed-position narrow-FOV pan (about 30°);
  - the orbit is kept as the baseline.
- **Scope:** both paths, per-frame visible fraction, and culling speedup.
- **Not applicable here:**
  - occlusion culling: the indices do frustum culling only;
  - precision and recall are 1.0 by construction while parity is exact. They are reported, and become meaningful with `neural-index-real-predictor`.

## 2. Golden Rules
- Paths are deterministic from (scene, seed) and window-free to build, so tests can check them.
- The same path is used for every backend.

## 3. Baseline
- `TrajectorySmoother::Build(waypoints)` exists.
- The scene bounds and the instance list are available from `DemoScene`.

## 4. Staged Implementation
**Stage 1, Item 1:** `BuildFlythroughPath(scene, seed, seconds, fps)`: waypoints through the densest k-means cells of the instance centres, ordered by nearest neighbour, smoothed with `TrajectorySmoother`, look-ahead along the tangent.

**Stage 1, Item 2:** `BuildNarrowPanPath(scene, fovDeg, sweepDeg)`: a fixed position at the densest cell; yaw and pitch sweep.

**Stage 2, Item 1:** demo flags `--path` and `--fov`. Near and far are derived from the scene radius (`near = 0.01·R`, `far = 2·R`).

**Stage 2, Item 2:** per-frame metrics in the bench report:
- visible fraction mean / min / max;
- `T_no-cull` (draw all, same cap) against `T_with-cull`;
- index precision and recall against the oracle.

**Stage 3, Item 1:** tests:
- each path is deterministic (byte-identical pose list for the same seed);
- the fly-through's mean visible fraction is ≤ 0.5 and varies (min < max) on the 10k scene;
- the orbit baseline's visible fraction ≈ 1.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| U | determinism | same seed → identical poses |
| G | culling exercised | fly-through mean visible fraction ≤ 0.5 with min < max; orbit ≈ 1.0 |
| I | parity | `|A△B| = 0` on every frame of every path |
| E | report | per-path visible fraction, speedup, precision / recall, commands |

## 6. Acceptance Criteria
- At least one path culls a substantial, varying fraction, and its query and speedup numbers are recorded against the orbit baseline.
