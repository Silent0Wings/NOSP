# Implementation Plan: NOSPNeuralIndexDemo on bunny instances (retire the 500 random boxes)

**Feature Name:** `neural-index-demo-bunny-instances`
**Plan Status:** 🟢 Completed (tick re-derived 2026-10-07 by `followup-backlog-tick-correction`: all rows re-run green, HTP `E` closed by `neural-index-demo-frame-time-evidence` — see the todo.md Result)
**Opened:** 2026-10-07. This is a residual from the audit remediation: `NOSPNeuralIndexDemo` is the last demo that builds its scene from synthetic geometry. It is split out of `neural-index-real-predictor` → `demo-on-bunny-instances`, so the scene fix can land as soon as `test-scene-generator` exists, without waiting for the predictor, the instance labeler or `runtime-inference-replay-runner`.

**Target Files:**
- `src/spatial/NOSPNeuralIndexDemo.cpp`: delete `BuildSyntheticScene`, and build the scene from `GenerateScene` + `LoadDemoBunnyNormalized`/`LoadBunnyMesh`.
- `CMakeLists.txt`: link `SceneGenerator.cpp` and `MeshAsset.cpp` into `nosp_neural_index_demo`.
- `tests/spatial/test_neural_index_demo_scene.cpp` (new): the scene-construction and parity logic, extracted into a window-free function.
- `tests/lint/test_examples_real_code_path.py`, or the `placeholder-elimination-guard` lint: drop this demo's allowlist row.

**Architectural References:**
- `.ignore/architectural_solution.md` §3.4 (spatial partitioning comparison suite: oracle parity against `BruteForceIndex`) and §3.5 (rendering).
- `.ignore/design_intent.md` §3 (canonical bunny asset).
- `.ignore/implementation/plan_test_scene_generator.md` Stage 1, Items 1–2 (`SceneSpec`, `SceneInstance`, `GenerateScene`).
- `.ignore/implementation/plan_neural_index_real_predictor.md` step 5 (the demo with a predictor switch). This plan delivers the scene half of that step.

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07 from source)
- `NOSPNeuralIndexDemo.cpp:35-50`: `BuildSyntheticScene()` creates 500 `mt19937`-seeded random AABBs in a 20³ volume. These are not bunny instances, and nothing on screen says so.
- The demo is titled "NOSP Neural Index Demo", but `NOSPNeuralIndex::SetView` is a dominant-axis heuristic with no network (todo.md finding F8). The HUD does not state this.
- The parity check (`NOSPNeuralIndexDemo.cpp`, about 40 lines after `Query`) compares the two sorted index lists element by element after a size check. This undercounts mismatches when the sets differ by a shifted element, because it is not a set difference.
- This is the only `src/**/*Demo.cpp` that still defines `BuildSyntheticScene`. A `grep` on 2026-10-07 found it here and nowhere else, after the eight bunny loaders were removed by `bunny-loader-duplication-in-demos`.

### 1.2 Scope
1. Build the scene from `test-scene-generator`: bunny instances with world AABBs (`GenerateScene(SceneSpec{ distribution, count, seed, extent, bunnyLocalBounds })`), with a selectable distribution (UNIFORM_BOX, GAUSSIAN_CLUSTER, DIAGONAL_BAND, TOWER_STACK) and count (1k default, 10k optional).
2. Draw the actual bunny at each visible instance (instanced `DrawMesh` or `DrawModelEx` per visible instance, capped and labelled when capped), with the AABB wireframes as an optional overlay.
3. Honest HUD labelling: "partitioner: dominant-axis heuristic (no network: see neural-index-real-predictor)".
4. A correct parity metric: the symmetric difference of the visible sets against `BruteForceIndex`, shown as `parity: |A △ B| = 0`.
5. Fail loudly when the bunny is missing: print the message and return 2, as the other eight demos do.

### 1.3 Non-Goals
- The predictor injection, the `DominantAxisIndex` rename and the instance labeler, all of which stay in `neural-index-real-predictor`.
- A predictor switch in the demo. It is added when `neural-index-real-predictor` lands.
- Benchmark scenarios (`bunny_instances_10k` belongs to `neural-index-real-predictor`).

## 2. Architectural Principles & Golden Rules
1. **Real data only:** the scene is the canonical bunny × generated transforms. No random boxes and no fallback.
2. **Oracle parity:** every frame compares against `BruteForceIndex` with a set-exact metric.
3. **Zero per-frame allocation:** the visible-set buffers, the sort scratch and the draw list are reserved to the instance count once.
4. **RAII:** the bunny model is held in a `ModelHandle`.
5. **Determinism:** the scene is a pure function of `(SceneSpec, mesh SHA)`, and the same seed gives the same instances.

## 3. Already-Implemented / Baseline State
- `NOSPNeuralIndex` (`include/nosp/spatial/NOSPNeuralIndex.hpp:36`) exposes `Build(std::vector<BoundingBox>)`, `SetView(Camera3D)`, `Query(Frustum, out)`, near/far and left/right bounds, and `SetViewDepthEnabled/T`.
- `BruteForceIndex` is available and used as the oracle in the demo.
- `test-scene-generator` is **not implemented**: there is no `SceneGenerator.hpp` in `include/nosp/benchmark/`. `Scenario.hpp` has `GenerateInstances(const BoundingBox& meshLocalBounds)`, but `plan_test_scene_generator.md` replaces it with the standalone module, so this plan depends on that entry.
- `LoadDemoBunnyNormalized()` / `LoadBunnyMesh()` are in `MeshAsset.hpp` (added 2026-10-07).
- `smoke_nosp_neural_index_demo` exists and passes on the random-box scene.

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
**Stage 1, Item 1: Window-free scene builder** (in the demo translation unit, exposed for the test through a small internal header `src/spatial/NeuralIndexDemoScene.hpp`)
```cpp
namespace nosp::spatial::demo {
struct DemoScene {
    std::vector<nosp::benchmark::SceneInstance> instances;  // transform + world AABB
    std::vector<BoundingBox> worldBounds;                   // what the indices are built from
    BoundingBox sceneBounds{};
    std::string meshSha256;
};
/// Empty `instances` + `error` filled when the bunny is unavailable. Never substitutes geometry.
[[nodiscard]] DemoScene BuildBunnyInstanceScene(const nosp::benchmark::SceneSpec& spec, std::string& error);

struct ParityResult { std::size_t onlyIndex = 0, onlyOracle = 0; [[nodiscard]] bool Exact() const { return onlyIndex == 0 && onlyOracle == 0; } };
/// Set-exact comparison of two sorted index lists (std::set_difference both ways, no allocation: counts only).
[[nodiscard]] ParityResult CompareVisibleSets(std::span<const std::size_t> sortedIndex, std::span<const std::size_t> sortedOracle) noexcept;
}
```

### Stage 2: Core Algorithm & Implementation
**Stage 2, Item 1:** Delete `BuildSyntheticScene`.
- `main` calls `BuildBunnyInstanceScene` with `{ GAUSSIAN_CLUSTER, 1000, kSeed, extent 20 }`, using the bunny's local AABB scaled to the instance scale.
- If `instances` is empty: `fprintf(stderr, ...)`, `CloseWindow()`, `return 2`.

**Stage 2, Item 2:** Keys.
- `D`: cycle the distribution.
- `C`: 1k ↔ 10k instances.

Both rebuild both indices through the same scene builder. Keep the existing view-depth keys.

**Stage 2, Item 3:** Draw path.
- Bunny meshes are drawn for the instances `NOSPNeuralIndex` reports visible, up to a cap of 2,000 draws. Beyond the cap, the HUD reports "drawing 2,000 of N visible".
- Culled instances are drawn as dim AABBs only when `W` (wireframe) is on.

**Stage 2, Item 4:** HUD.
- Instance count, distribution and seed.
- The visible count from the index vs the oracle, and `parity |A△B|`.
- "partitioner: dominant-axis heuristic (no network)".
- The mesh SHA prefix.

**Stage 2, Item 5:** `CompareVisibleSets` replaces the element-wise loop.

### Stage 3: Verification, Parity & Benchmarking
**Stage 3, Item 1: `test_neural_index_demo_scene.cpp`.**
- `BuildBunnyInstanceScene` over the 4 distributions × {1k, 10k} × 3 seeds:
  - the instance count equals the spec;
  - every world AABB contains the transformed bunny vertices of its instance, checked exhaustively on 64 instances per scene;
  - two builds with the same spec are byte-identical;
  - different seeds give different transforms.
- **Missing mesh:** run the builder from a working directory with no `external/3d/bunny.obj.txt` ancestor. It must return empty instances and a non-empty error, and never produce geometry.

**Stage 3, Item 2: Parity metric.**
- `CompareVisibleSets` on crafted lists: equal; disjoint; one shifted element (the case the old loop miscounts); empty against non-empty.
- Then `NOSPNeuralIndex` vs `BruteForceIndex` on 1k and 10k instances × 64 Fibonacci camera frusta × view-depth on/off. The assertion is `Exact()` in every case. A failure here is a real index bug, to be filed as such, not tuned away.

**Stage 3, Item 3: Smoke.**
- `smoke_nosp_neural_index_demo` passes on the new scene.
- From a directory without the asset, the demo exits 2 with the message.

**Stage 3, Item 4: Lint.** `grep BuildSyntheticScene src/` finds nothing, and this demo's placeholder allowlist row, if one exists, is removed. The lint passes.

**Stage 3, Item 5: Allocation.** `NOSP_EXPECT_NO_ALLOC` around 300 iterations of query + compare + draw-list fill after warm-up: 0 allocations.

## 5. HTP Test Matrix
| Cat | Test | Exact assertion |
|---|---|---|
| U | scene builder | 4 distributions × 2 sizes × 3 seeds: counts, AABB containment on 64 instances each, same-seed byte equality |
| U | `CompareVisibleSets` | 4 crafted cases, including the shifted element |
| I | oracle parity | 2 sizes × 64 frusta × 2 view-depth modes: `|A△B| == 0` |
| N | missing mesh | builder returns empty + error; the demo exits 2; no window geometry |
| G | lint | 0 `BuildSyntheticScene` in `src/`; the HUD names the heuristic as having no network |
| D | determinism | same spec gives byte-identical `worldBounds` |
| V | `smoke_nosp_neural_index_demo` | passes |
| E | `.ignore/benchmark_results/neural_index_demo_bunny_instances.md` | the parity table and a screenshot, with commands |

## 6. Risks
1. **Draw cost at 10k bunnies × 4,968 triangles.** The draw cap keeps the demo interactive. Measure the frame time at 1k and 10k and record it, rather than assuming it.
2. **Oracle parity may expose a `NOSPNeuralIndex` bug on clustered bunny scenes** that the random boxes hid. That is the purpose of the test: fix it in the index under its own entry.
3. **The `test-scene-generator` API may differ from its plan when it lands.** Re-read its header before starting.

## 7. Verification Commands
```bash
export PATH="/c/msys64/ucrt64/bin:$PATH"
cmake --build build                                                       # exit 0
ctest --test-dir build -C Release -R "neural_index_demo|smoke_nosp_neural_index_demo" --output-on-failure
grep -rn "BuildSyntheticScene" src/                                       # expect no output
```

## 8. Definite Acceptance Criteria
- The demo shows the canonical bunny instanced from `test-scene-generator`, and no random boxes remain.
- The HUD states that the partitioner is a heuristic without a network.
- Set-exact oracle parity holds on every tested frustum, with `|A△B| = 0`.
- A missing mesh exits 2 with a message.
- All CTests are green, with 0 allocations in the query/draw loop after warm-up.
