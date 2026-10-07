# Directive: demo-scenedraw-helper-migration

You are a senior C++20 / Raylib engineer. Repository: `C:\Users\silent\Github\NOSP-`
(Windows, PowerShell 5.1, MSYS2 UCRT64 g++ at `C:/msys64/ucrt64/bin/c++.exe`,
CMake generator Ninja).

## Your goal
Implement the plan `.ignore/implementation/plan_demo_scenedraw_helper_migration.md`
end to end: hoist the 12 legacy demos' private orbit / model / plane / frustum
helpers onto `SceneDraw`/`SceneDrawMath`, preserve the legacy mouse feel exactly
(proven by a parity test against a verbatim copy of the legacy code), delete every
private copy, and add a no-duplicate-helper lint.

## Read these first, in order
1. `.ignore/implementation/plan_demo_scenedraw_helper_migration.md` — your
   authoritative spec (inventory §1, staged breakdown §4, HTP matrix §5,
   acceptance §8). Follow its stages in order.
2. `.agents/AGENTS.md` and `.agents/execute_prompt.md` — repo rules (namespace,
   zero-allocation, RAII). Follow them, but do NOT run execute_prompt.md Step 4
   (todo/plan check-off) on files outside your ownership list below.
3. `include/nosp/render/example/SceneDrawMath.hpp` and `SceneDraw.hpp` (the API
   you extend), and `src/spatial/MeshSplitterDemo.cpp` (a representative legacy
   helper copy). Re-grep the inventory before starting, as the plan says.

## Hard constraints
- NEVER run a mutating git command (add/commit/push/checkout/branch/merge/rebase/
  reset/stash/clean/tag/pull). `git status` / `git diff` are fine.
- All comments, docs and test assertions in English.
- Production C++ only in `include/nosp/` and `src/`, namespace `nosp::render::example`.
- Zero heap allocation in per-frame hot paths (C++20, `std::span`, preallocated buffers).
- Build ONLY in `build-g/`: `cmake -B build-g -S . -DNOSP_BUILD_BENCHMARKS=OFF`.
  Never configure or build in `build/`, `build-b`..`build-f`, or any other build* dir.
- If a configure/build fails inside a file you do not own, wait 30 s and retry:
  another agent may be editing CMakeLists.txt concurrently.
- Do not delegate, and do not edit files outside your ownership list.

## Exclusive file ownership (create/edit ONLY these)
- include/nosp/render/example/SceneDrawMath.hpp + src/render/example/SceneDrawMath.cpp
- include/nosp/render/example/SceneDraw.hpp + src/render/example/SceneDraw.cpp
- The 12 demos: src/benchmark/BenchmarkGuiDemo.cpp, src/camera/OrbitRigDemo.cpp,
  src/camera/ViewpointProfilerDemo.cpp, src/neural/NeuralRuntimeDemo.cpp,
  src/render/InstancedRendererDemo.cpp, src/render/PartitionGizmoDemo.cpp,
  src/render/TelemetryHudDemo.cpp, src/render/ViewerPresetsDemo.cpp,
  src/spatial/MeshSplitterDemo.cpp, src/spatial/OptimalSliceEvaluatorDemo.cpp,
  src/spatial/OrientedSplitDemo.cpp, src/spatial/TinyBVHDemo.cpp
- CMakeLists.txt: ONLY the `nosp_add_example(...)` SOURCES blocks for those 12 demo
  targets (add the SceneDraw sources / link the framework library as the plan says).
- tests/render/test_scene_draw_math.cpp (add the §4 Stage 3 Item 1–2 parity/round-trip cases)
- tests/lint/test_demo_helper_duplication.py (new) + tests/lint/demo_helper_allowlist.txt (new)

Do NOT edit ExampleShell.*, InvariantPanel.*, StepPlayer.cpp, StepModel.hpp,
src/render/example/models/*, src/examples/*, cmake/NospExamples.cmake,
cmake/examples/*, scripts/*, or src/spatial/NOSPNeuralIndexDemo.cpp.

## What to implement (plan §4, in order)
- Stage 1: pure `ApplyOrbitInput` + `OrbitInputProfile` (`kLegacyDemoProfile`),
  the `OrbitStateFromCamera`/`HandleMouseOrbit(Camera3D&)` bridge, the filled
  `DrawPlaneQuad` overload and `DrawFrustumWireframe(OrbitPose)`, and the
  `--smoke-shot <png>` hook — add the hook BEFORE migrating so baseline images
  come from unmigrated code.
- Stage 2: migrate one demo at a time in the plan's order, each followed by its
  smoke test and pixel check.
- Stage 3: parity grid + round-trip tests (verbatim legacy oracle), pixel parity
  12/12 (or root-cause every diff), the duplication lint with a seeded-violation
  test, and the allocation guard.

## Verification you must perform and report
1. `cmake -B build-g -S . -DNOSP_BUILD_BENCHMARKS=OFF` configures cleanly.
2. Your targets build with zero new warnings.
3. `ctest --test-dir build-g -R "scene_draw_math|demo_helper_duplication|smoke_" --output-on-failure` all pass.
4. `grep -nE "^(static |inline |\[\[nodiscard\]\] )*[A-Za-z_:<>]+ +(DrawPlaneQuad|HandleMouseOrbit|BuildModelFromTriangles|DrawFrustum[A-Za-z]*)\(" src/*/*Demo.cpp` returns no output.
5. No `UnloadModel` remains in a migrated demo.
6. Per-demo pixel parity: byte-identical, or report max channel delta + differing-pixel count + root cause.

## Reporting
Finish with a summary beginning with `AGENT RESULT: agent_scenedraw_migration`,
then for each verification step the exact command and observed result. Name any
blocker honestly with the exact error.
