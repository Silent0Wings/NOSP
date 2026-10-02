# Plan: nosp_evaluator_demo (Interactive Evaluator Visual Demo)

Stage 1 · Sub-task of `optimal-slice-evaluator` (`runnable-evaluator-demo`, todo L360) · Difficulty: Medium · Effort: Medium

Files:
- src/spatial/OptimalSliceEvaluatorDemo.cpp (new — single-file demo, house pattern like OrbitRigDemo)
- CMakeLists.txt (new target `nosp_evaluator_demo`, links raylib; the existing `.*Demo\\.cpp$` glob filter already keeps it out of `nosp_app`)

Source of truth:
- Tracker: `.ignore/todo/todo.md` `runnable-evaluator-demo` (L360)
- Rule: todo L30 "Runnable Interactive Demo Rule" (every major stage needs a runnable demo)
- APIs: OptimalSliceEvaluator.hpp, ViewpointMetricProfiler.hpp, OrbitRig.hpp, MeshSplitter.hpp

## 1. Goal

Interactive Raylib window that makes the evaluator's ground-truth loop visible:
orbital camera poses, the cached frustum ray grid, candidate split-plane
quads cutting the geometry, and the live cost-curve sweep t in [0,1] across
X/Y/Z — everything the batch pipeline computes offline, on screen.

## 2. Non-goals

- No rendering of evaluation internals beyond what is listed (no BVH node
  drawing, no dataset export — batch-data-collector's job).
- No windowless mode; this target is demo-only and carries no unit tests
  (precedent: nosp_orbit_demo). Correctness of the evaluated numbers is
  already pinned by evaluator/profiler test suites.
- No mesh loader: `assets/` is empty and mesh-asset-pipeline is not part of
  this milestone; the demo synthesizes a deterministic triangle cluster
  (same seed style as the test fixtures) so it never blocks on files.

## 3. Runtime design

### 3.1 Scene & pipeline state (built once at startup)

1. **Geometry**: synthetic cluster ~600 triangles (mt19937 fixed seed, two
   tight blobs like the SAH-quality fixture — split planes visibly separate them).
2. **Poses**: `OrbitRig::Generate(bounds, {count=12, elev clamped +/-75})`
   -> vector<OrbitPose>; active pose index cycles with arrows.
3. **Ray grid per pose** (L2 ray-cache contract): on pose change,
   `ViewpointMetricProfiler::GenerateRayGrid(pose.camera, 64, aspect, rays)`
   into ONE reused vector (reserve 64*64 once); `RayHit` scratch sized once.
4. **Evaluation**: `OptimalSliceEvaluator::EvaluateViewpointWithCachedRays`
   with a reused `BuildArena` -> `EvaluationResult` (bestSplit, sahCost,
   headroomPct, nearTie, **costVector[153]**, topK). Re-evaluated ONLY on
   pose change or config change (never per frame).

### 3.2 Visualization layers (draw order)

1. Geometry: `DrawTriangle3D` over the cluster (flat shading, ~600 draws — fine).
2. Orbit path: thin line loop through all pose positions; active pose red.
3. Ray grid: subsampled rays (every 4th = 256 lines) from active pose
   `GenerateRayGrid` output, drawn as `DrawLine3D` (dim); rays that hit
   highlighted (per-ray RayHit from the evaluation scratch if exposed, else
   recompute via `TraverseRay<false>` for the subsample only).
4. **Active candidate plane**: quad from `SplitPlane::AxisAligned(axis, box, t)`
   spanning the scene bounds, semi-transparent; the two child bounds drawn as
   wireframes (`MeshSplitter::ClassifyTriangles` + `ComputeStats` for child boxes).
5. **Cost-curve overlay (2D)**: three polylines (X/Y/Z) of `costVector`
   (each 51 entries, t = k/50) drawn in screen space bottom-right; current
   (axis, t) marked; `bestSplit` marked gold; invalid/degenerate segments
   (cost = inf) skipped. Log-scale or normalized to [min, max] finite cost.
6. HUD: pose i/N, azimuth/elevation, axis+t sliders, active cost, sahCost,
   headroomPct, near-tie flag, views/s of last evaluation (debug).

### 3.3 Controls

| Key | Action |
|-----|--------|
| LEFT/RIGHT | previous/next orbit pose (triggers re-evaluation) |
| 1/2/3 | select axis X/Y/Z |
| ,/. or -/= | t down/up by 0.02 (plane preview only — cost curves are precomputed) |
| SPACE | jump to bestSplit of current pose (axis + t) |
| TAB | toggle ray-grid overlay |
| ESC | quit |

Note: moving t/axis does NOT re-evaluate (costVector already covers the full
sweep for the current pose) — instant feedback by construction.

## 4. CMake

```cmake
add_executable(nosp_evaluator_demo
    src/spatial/OptimalSliceEvaluatorDemo.cpp
    src/spatial/OptimalSliceEvaluator.cpp
    src/spatial/MeshSplitter.cpp
    src/camera/OrbitRig.cpp
    src/camera/ViewpointMetricProfiler.cpp
    src/spatial/TraversalKernel.cpp
    src/spatial/SplitConstrainedBuilder.cpp   # evaluator links it transitively — include explicitly
)
target_include_directories(nosp_evaluator_demo PRIVATE include external)
target_link_libraries(nosp_evaluator_demo PRIVATE raylib)
if(WIN32)
    target_link_libraries(nosp_evaluator_demo PRIVATE winmm)
endif()
```
(Exact source list resolved against the evaluator's real link needs at build time; the demo never adds sources to NOSP_CORE_SOURCES.)

## 5. Implementation steps

1. [x] Demo skeleton: window, synthetic scene, orbit poses, pose cycling.
2. [x] Per-pose evaluation with reused buffers (rays/hits/arena); HUD numbers.
3. [x] Plane quad + child-bounds wireframe for current (axis, t).
4. [x] Cost-curve overlay from costVector (3 series + markers).
5. [x] Ray-grid overlay toggle; controls table complete.
6. [x] CMake target + build; launch smoke (window opens, no crash, ESC exits).

## 6. Acceptance

- [x] `nosp_evaluator_demo` builds in the normal `cmake --build build` and is
      excluded from `nosp_app` (Demo filter).
- [x] Launches, renders all layers, cycles poses without leaks/crashes (eyeball,
      same bar as nosp_orbit_demo); ESC exits cleanly.
- [x] Pose change re-evaluates exactly once (HUD eval time printed); t/axis
      changes never re-evaluate.
- [x] Full CTest suite stays green (demo carries no tests; suite untouched).
- [x] Tracker `runnable-evaluator-demo` ticked.
