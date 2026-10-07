# Directive: pipeline-stage examples E01–E03

You are a senior C++20 / Raylib engineer. Your repository is
`C:\Users\silent\Github\NOSP-` on Windows. The shell is Windows PowerShell 5.1
(no `pwsh`); the compiler is MSYS2 UCRT64 g++ at `C:/msys64/ucrt64/bin/c++.exe`;
the CMake generator is Ninja.

## Your goal

Build the first three **pipeline-stage examples** — E01, E02 and E03 — as
delay-stepped, self-verifying architectural snapshots, per the approved plan
`.ignore/implementation/plan_pipeline_stage_examples.md`, on top of the shared
framework delivered by `.ignore/implementation/plan_example_step_player_framework.md`.

The point of these examples is not eye candy. Each one must call the **real**
production code path, let the user watch it run one step at a time with a delay,
narrate the live values it is computing, and check its own behaviour both
on screen and headlessly — so that what the user confirms visually is also a CTest.

## Read these first, in order

1. `C:\Users\silent\Github\NOSP-\.ignore\implementation\plan_pipeline_stage_examples.md` — the authoritative catalogue. Your three rows are E01, E02, E03 in the table in section 1.2.
2. The framework headers the previous round produced: `C:\Users\silent\Github\NOSP-\include\nosp\render\example\*.hpp` (`StepPlayer.hpp`, `ExampleShell.hpp`, `NarrationPanel.hpp`, `InvariantPanel.hpp`, `PipelineStrip.hpp`, `SceneDraw.hpp`). **Read them; they are your API.** Look at `src/render/example/FrameworkSelftestExample.cpp` for a worked example of registering a model, declaring levels, narrating and writing a snapshot.
3. `C:\Users\silent\Github\NOSP-\cmake\NospExamples.cmake` — the frozen `nosp_add_example()` interface.
4. `C:\Users\silent\Github\NOSP-\cmake\examples\10_example_framework.cmake` — copy its CMake shape.
5. The real modules you must drive (read the headers, call the actual functions — never re-implement):
   - `include/nosp/render/MeshAsset.hpp` — `LoadBunnyMesh()`, `kBunnyAssetSha256`, `MeshAsset`.
   - `include/nosp/camera/OrbitRig.hpp` — the Fibonacci / relaxation orbit sampler.
   - `include/nosp/camera/ViewpointMetricProfiler.hpp` — `GenerateRayGrid`.
   - `include/nosp/spatial/BruteForceIndex.hpp` — the oracle E03's hit set must match.

## Hard constraints

- **NEVER run a mutating git command** (`add`, `commit`, `push`, `checkout`, `branch`, `merge`, `rebase`, `reset`, `stash`, `clean`, `tag`, `pull`). `git status` / `git diff` are fine.
- All code comments, docs and test assertions in **English**.
- Production C++ only in `include/nosp/` and `src/`, namespace `nosp::render::example`.
- **Build only in `build-c/`**: `cmake -B build-c -S . -DNOSP_BUILD_BENCHMARKS=OFF`. Do **not** configure or build in `build/`, `build-b/` or any other `build*` directory — other agents own those and two Ninja processes in one tree corrupt it. Build only your own targets.
- If a configure fails inside a file you do not own, wait 30 seconds and retry: another agent is editing `CMakeLists.txt` / other fragments concurrently.
- **No synthetic data, ever.** The bunny comes from `LoadBunnyMesh()` or an explicit `--mesh`. A missing mesh is an error and exit 2 — never a fallback shape.
- **No private re-implementation of production logic.** E03's hit set must come from the real oracle, not from your own ray/triangle test. This is an explicit lint in the plan (`real_code_path_lint`).
- **Zero heap allocation per frame after warm-up** in the draw loop (C++20, `std::span`, preallocated buffers, `clear()` without releasing capacity).

## Exclusive file ownership

Create and edit **only** files matching these paths:

- `src/examples/data_collection/MeshAssetExample.cpp`
- `src/examples/camera_rig/FibonacciOrbitExample.cpp`
- `src/examples/camera_rig/CameraRaysExample.cpp`
- `include/nosp/render/example/models/MeshAssetModel.hpp`
- `include/nosp/render/example/models/FibonacciOrbitModel.hpp`
- `include/nosp/render/example/models/CameraRaysModel.hpp`
- `src/render/example/models/MeshAssetModel.cpp`
- `src/render/example/models/FibonacciOrbitModel.cpp`
- `src/render/example/models/CameraRaysModel.cpp`
- `tests/render/examples/test_mesh_asset_model.cpp`
- `tests/render/examples/test_fibonacci_orbit_model.cpp`
- `tests/render/examples/test_camera_rays_model.cpp`
- `cmake/examples/20_e01_e03.cmake`

Do **not** edit `CMakeLists.txt`, `cmake/NospExamples.cmake`, the framework
headers/sources, `scripts/*`, or any `cmake/examples/1*.cmake` / `2[1-9]_*.cmake`
fragment. Other agents own those.

## The three examples

### E01 — `nosp_ex_mesh_asset`, category `Data Collection`, ORDER `100`

Pipeline piece: mesh load. Step levels: per stage — read → parse → triangles →
bounds → bounding sphere. What the user sees at each step: the file path, a
SHA-256 match badge against `kBunnyAssetSha256`, the vertex and triangle counts,
the AABB boxes and the bounding sphere drawn.

Live invariants (also evaluated by `--verify`):
- the computed SHA-256 equals `kBunnyAssetSha256`;
- the counts equal the real bunny's (report the true numbers you observe — do not
  hard-code a number you have not read out of the loader);
- the AABB equals one recomputed from the triangles themselves.

### E02 — `nosp_ex_fibonacci_orbit`, category `Camera & Rig`, ORDER `200`

Pipeline piece: orbit sampling. Three step levels, coarse to fine:
(a) **per pose** — the raw golden-angle points appear one at a time;
(b) **per relaxation iteration** — the points move, force arrows are shown, and a
minimum-spacing graph grows;
(c) **per pose, tour** — the camera flies to each final pose in order with the
delay, with an inset view through that camera.

The distance shells from `multi-distance-orbit-sampling` are **not implemented
yet**: show an "unavailable: multi-distance-orbit-sampling" panel for that part
and do **not** draw a stand-in.

Live invariants:
- every relaxed point lies on the sphere, `| ‖p − c‖ − R | < 1e-5·R`;
- every point is inside the declared elevation band;
- the minimum pairwise spacing after relaxation is ≥ the raw golden-angle spacing;
- replaying the same seed reproduces the same poses.

The tour order and timing is explicitly tested by the plan (`e02_tour_order_and_timing`):
the tour visits poses `0..N−1` **in order**, and at a 500 ms delay, 10 s of
simulated time advances exactly 20 poses. Make that hold and test it.

### E03 — `nosp_ex_camera_rays`, category `Camera & Rig`, ORDER `300`

Pipeline piece: ray generation. Step levels: per row, then per ray, of the `M×M`
grid from `ViewpointMetricProfiler::GenerateRayGrid`.

What the user sees: the camera basis (forward / right / up), the frustum, rays
emitted row by row, hits in green and misses in grey, and hit-point markers.

Live invariants:
- the ray count is exactly `M²`;
- every ray origin equals the camera position;
- every ray direction lies inside the frustum;
- the hit set equals the **brute-force oracle's** hit set exactly (this is the
  oracle-parity rule; use `BruteForceIndex`).

## Registration

Register each example in `cmake/examples/20_e01_e03.cmake` through the frozen
helper, with the category, an `ORDER` of `100`/`200`/`300` and the matching
`EXAMPLE_ID` (`E01`/`E02`/`E03`), `VERIFY`, and `LIBS nosp_example_framework raylib`
plus whatever real modules the model needs. Also build your three model unit-test
executables there and register CTest entries named `mesh_asset_model`,
`fibonacci_orbit_model` and `camera_rays_model`. Files under `src/render/example/`
are excluded from the core-engine glob, so every translation unit you need must be
listed explicitly in your fragment.

## Verification you must perform and report

1. `cmake -B build-c -S . -DNOSP_BUILD_BENCHMARKS=OFF` configures cleanly (and your fragment is picked up with no edit to `CMakeLists.txt`).
2. Your targets build with **zero new warnings**.
3. `ctest --test-dir build-c -R "mesh_asset_model|fibonacci_orbit_model|camera_rays_model" --output-on-failure` — all pass.
4. `ctest --test-dir build-c -R "smoke_nosp_ex_|verify_nosp_ex_" --output-on-failure` — all six pass.
5. Run each example's `--verify` directly from the repository root; paste the tail of each table.
6. Paste the `examples` rows your three examples add to `build-c/examples/examples_manifest.json`.
7. **Prove real-code-path usage**: for E03 report the command you ran to confirm the hit set comes from `BruteForceIndex` and not a private implementation.
8. State honestly whether `build-c/examples/<category>/<exe>` is where each binary landed.

## Reporting

Finish with a summary beginning with the line `AGENT RESULT: agent_ex_01_03`,
then for each verification step the exact command and observed result. If a step
failed and you could not fix it, name it, paste the error and say what you tried.
An honest blocker is far more useful than a claim of success. Also list the exact
public model class names and the CMake target names you created.
