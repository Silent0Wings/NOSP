# Plan: smoke-flag-coverage-across-demos

Backlog entry: `smoke-flag-coverage-across-demos` (`.ignore/todo/todo.md`,
`.ignore/todo/todo_spatial_splitting.md`).

**Status:** Completed

**Goal:** Every demo executable has a `--smoke <frames>` path and a CTest entry
that runs it under a timeout. One convention, not several: `--smoke <frames>`
printing `SMOKE OK`, as `src/render/ViewpointRadarDemo.cpp` defines it.

## The shared convention (canonical source: `src/render/ViewpointRadarDemo.cpp`)

```cpp
// Parse (in main(int argc, char** argv)):
int smokeFrames = -1;
for (int i = 1; i < argc; ++i) {
    if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
        const long v = std::strtol(argv[++i], nullptr, 10);
        smokeFrames = (v > 0) ? static_cast<int>(v) : 1;
    }
}

// Loop bound (end of the main frame loop body):
++frameIdx;
if (smokeFrames > 0 && frameIdx >= smokeFrames) break;

// Marker (AFTER all teardown, e.g. after CloseWindow):
if (smokeFrames > 0) {
    std::printf("SMOKE OK\n");
    std::fflush(stdout);
}
```

Termination invariant: the frame index increments exactly once per iteration of
the outer main loop, before the break test. A `continue` must never skip the
increment (this is the defect class found in `TinyBVHDemo`: a smoke loop that
cannot terminate).

## Stage 1 — Audit (`audit-demo-smoke-coverage`)

State BEFORE this work (16 `*Demo.cpp` files under `src/`):

| Demo file | CMake target | Smoke state before |
|---|---|---|
| `src/render/ViewpointRadarDemo.cpp` | `nosp_viewpoint_radar_demo` | Canonical: `--smoke <frames>` (strtol), prints `SMOKE OK` |
| `src/render/ViewerPresetsDemo.cpp` | `nosp_viewer_presets_demo` | Same shape; clamps to >= 3 frames so every preset is reached |
| `src/render/InstancedRendererDemo.cpp` | `nosp_instanced_renderer_demo` | Same shape (`long` sentinel `>= 0`), prints `SMOKE OK` |
| `src/spatial/HeadroomEvaluatorDemo.cpp` | `nosp_headroom_evaluator_demo` | Same shape (atoi), prints `SMOKE OK` |
| `src/spatial/NOSPNeuralIndexDemo.cpp` | `nosp_neural_index_demo` | Same shape (atoi), prints `SMOKE OK` |
| `src/spatial/TinyBVHDemo.cpp` | `nosp_tinybvh_demo` | DIFFERENT shape: `--smoke [N]` (value optional), marker `SMOKE OK: ...` not `SMOKE OK`. Loop is bounded now (frame counter incremented first), windowless smoke path |
| `src/camera/OrbitRigDemo.cpp` | `nosp_orbit_demo` | NONE |
| `src/camera/TrajectorySmootherDemo.cpp` | `nosp_trajectory_smoother_demo` | NONE |
| `src/camera/ViewpointProfilerDemo.cpp` | `nosp_viewpoint_profiler_demo` | NONE |
| `src/spatial/MeshSplitterDemo.cpp` | `nosp_slice_demo` | NONE |
| `src/spatial/OptimalSliceEvaluatorDemo.cpp` | `nosp_evaluator_demo` | NONE |
| `src/spatial/OrientedSplitDemo.cpp` | `nosp_oriented_split_demo` | NONE |
| `src/render/PartitionGizmoDemo.cpp` | `nosp_partition_gizmo_demo` | NONE |
| `src/render/TelemetryHudDemo.cpp` | `nosp_telemetry_hud_demo` | NONE |
| `src/neural/NeuralRuntimeDemo.cpp` | `nosp_neural_runtime_demo` | NONE (covered by "every demo executable" Done-when; not in the entry's named list) |
| `src/benchmark/BenchmarkGuiDemo.cpp` | `nosp_benchmark_gui_demo` | NONE; has an unrelated `--selftest` flag |

## Stage 2 — Add / normalize smoke paths (`add-missing-smoke-paths`)

- [x] Add the shared convention to the 8 named demos (camera x3, spatial x3,
      render x2).
- [x] Add it to `NeuralRuntimeDemo.cpp` and `BenchmarkGuiDemo.cpp` as well —
      the Done-when says *every* demo executable. (`--selftest` coexistence
      preserved: it returns from `main` before `RunGui(smokeFrames)`.)
- [x] Normalize `TinyBVHDemo.cpp` to the shared parse shape and `SMOKE OK`
      marker (kept its windowless loop; kept its diagnostic line before the
      marker, with a prefix that no longer collides with the marker).

## Stage 3 — CTest coverage (`ctest-smoke-tests`)

- [x] One `add_test` per demo target: `--smoke 30`, `TIMEOUT 120`,
      `WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}` (so
      `external/3d/bunny.obj.txt` resolves), `PASS_REGULAR_EXPRESSION "SMOKE OK"`
      (the marker is printed after teardown, so a crash/early exit fails).
- [x] Build (`cmake --build build`) and run `ctest`, all smoke tests green:
      16/16 passed in 24.95 s (`ctest -R smoke_`).

## Stage 4 — Backlog sync

- [x] Check off the entry in `.ignore/todo/todo.md` and
      `.ignore/todo/todo_spatial_splitting.md`.
