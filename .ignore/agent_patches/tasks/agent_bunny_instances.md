# Directive: test-scene-generator + neural-index-demo-bunny-instances

You are a senior C++20 / Raylib engineer. Repository: `C:\Users\silent\Github\NOSP-`
(Windows, PowerShell 5.1, MSYS2 UCRT64 g++ at `C:/msys64/ucrt64/bin/c++.exe`,
CMake generator Ninja).

## Your goal
Implement two dependent plans in order: first
`.ignore/implementation/plan_test_scene_generator.md` (the standalone
`test-scene-generator` module), then
`.ignore/implementation/plan_neural_index_demo_bunny_instances.md` (which consumes
it to retire `NOSPNeuralIndexDemo`'s 500 random boxes). Plan 4 is blocked on
plan_test_scene_generator, so you deliver both.

## Read these first, in order
1. `.ignore/implementation/plan_test_scene_generator.md` — implement its Stage 1,
   Items 1–2 first (`SceneSpec`, `SceneInstance`, `GenerateScene`).
2. `.ignore/implementation/plan_neural_index_demo_bunny_instances.md` — authoritative
   spec for the demo half (§1 inventory, §4 stages, §5 HTP matrix, §8 acceptance).
3. `.agents/AGENTS.md` and `.agents/execute_prompt.md` — repo rules. Do NOT run
   execute_prompt.md Step 4 check-off on files outside your ownership list.
4. `include/nosp/benchmark/Scenario.hpp` (the old `GenerateInstances` being replaced),
   `src/spatial/NOSPNeuralIndexDemo.cpp` (current synthetic scene + parity loop),
   and `include/nosp/render/MeshAsset.hpp` (`LoadBunnyMesh`/`LoadDemoBunnyNormalized`).

## Hard constraints
- NEVER run a mutating git command. `git status` / `git diff` only.
- All comments, docs and test assertions in English.
- Production C++ only in `include/nosp/` and `src/`, namespaces `nosp::benchmark`
  (scene generator) and `nosp::spatial` / `nosp::spatial::demo` (demo scene).
- Real data only: the scene is the canonical bunny × generated transforms. No
  random boxes, no fallback. A missing mesh exits 2 with a message.
- Zero heap allocation in the query/compare/draw-list hot path (pre-reserve buffers).
- Build ONLY in `build-i/`: `cmake -B build-i -S . -DNOSP_BUILD_BENCHMARKS=OFF`.
- If a configure/build fails in a file you do not own, wait 30 s and retry.
- Do not delegate, and do not edit files outside your ownership list.

## Exclusive file ownership (create/edit ONLY these)
- include/nosp/benchmark/SceneGenerator.hpp + src/benchmark/SceneGenerator.cpp (new)
- src/spatial/NOSPNeuralIndexDemo.cpp
- src/spatial/NeuralIndexDemoScene.hpp (new, the window-free `BuildBunnyInstanceScene`
  and `CompareVisibleSets` the plan specifies)
- tests/spatial/test_neural_index_demo_scene.cpp (new) and tests/benchmark/
  test_scene_generator.cpp (new, if the scene-generator plan calls for one)
- CMakeLists.txt: ONLY the `nosp_add_example(nosp_neural_index_demo ...)` SOURCES
  block (add SceneGenerator.cpp + MeshAsset.cpp) and any SceneGenerator source
  registration the plans require.
- A new auto-included fragment `cmake/examples/24_scene_generator.cmake` for your
  new test targets (fragments under cmake/examples/ are globbed in automatically).
- tests/lint: drop this demo's placeholder allowlist row if one exists.

Do NOT edit SceneDraw*, ExampleShell.*, InvariantPanel.*, StepPlayer.cpp,
StepModel.hpp, src/render/example/models/*, src/examples/*, cmake/NospExamples.cmake,
cmake/examples/1*.cmake / 2[0-3]_*.cmake, or scripts/*.

## What to implement (in order)
1. `test-scene-generator`: `SceneSpec`, `SceneInstance`, `GenerateScene` (4
   distributions UNIFORM_BOX / GAUSSIAN_CLUSTER / DIAGONAL_BAND / TOWER_STACK),
   deterministic per seed, per the scene-generator plan.
2. `BuildBunnyInstanceScene` + `CompareVisibleSets` (set-exact `|A △ B|`, no
   allocation, counts only) in `NeuralIndexDemoScene.hpp`.
3. Delete `BuildSyntheticScene`; build the demo scene from `GenerateScene` + the
   bunny (GAUSSIAN_CLUSTER, 1000 default / 10k optional), draw the real bunny per
   visible instance (capped at 2000, labelled), honest HUD ("dominant-axis
   heuristic, no network"), and set-exact oracle parity against `BruteForceIndex`.

## Verification you must perform and report
1. `cmake -B build-i -S . -DNOSP_BUILD_BENCHMARKS=OFF` configures cleanly.
2. Your targets build with zero new warnings.
3. `ctest --test-dir build-i -R "scene_generator|neural_index_demo|smoke_nosp_neural_index_demo" --output-on-failure` all pass.
4. Scene builder: 4 distributions × {1k,10k} × 3 seeds — counts, AABB containment, same-seed byte equality.
5. `CompareVisibleSets`: equal / disjoint / one-shifted-element / empty-vs-nonempty.
6. `grep -rn "BuildSyntheticScene" src/` returns no output.
7. Missing mesh: the demo exits 2 with a message from a directory without the asset.

## Reporting
Finish with a summary beginning with `AGENT RESULT: agent_bunny_instances`, then
for each verification step the command and observed result, plus the parity table.
Name any blocker honestly with the exact error.
