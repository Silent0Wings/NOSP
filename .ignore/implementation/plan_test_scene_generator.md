# Implementation Plan: Test Scene Generator (Deterministic Multi-Instance Scenes)

**Feature Name:** `test-scene-generator`
**Plan Status:** 🟡 Planned
**Target Files:**
- `include/nosp/benchmark/SceneGenerator.hpp` (new header contract)
- `src/benchmark/SceneGenerator.cpp` (new implementation)
- `tests/benchmark/test_scene_generator.cpp` (new test)
- `CMakeLists.txt` (test target registration; the `.cpp` joins `NOSP_CORE_SOURCES` via the existing glob)
**Architectural References:**
- Backlog entry: `test-scene-generator` in `.ignore/todo/todo.md` (line 278)
- `.agents/AGENTS.md` — "Fairness & Oracle Validation in Benchmarks" (every backend must be scored on identical, replayable inputs)

---

## 1. Problem Statement & Scope

### 1.1 Problem
Culling baselines, parity tests, and benchmarks need identical instance sets across runs, but scene generation is currently ad hoc: `src/render/InstancedRendererDemo.cpp` has an inline `BuildInstances` (mt19937 + uniform distributions + 8-corner AABBs), while `include/nosp/benchmark/Scenario.hpp` embeds its own `GenerateInstances`. There is no standalone module that turns a seed into a replayable scene file, so a benchmark can silently compare backends on different inputs.

### 1.2 Scope
- A reusable `SceneGenerator` module: instance transforms + world AABBs at controllable scale/distribution from one `uint64_t` seed.
- Four distribution modes (uniform box, Gaussian clusters, diagonal band, Y-stacked tower) and 1k/10k/100k scale presets.
- Binary scene save/load so benchmarks replay byte-identical inputs.

### 1.3 Non-Goals
- No camera trajectories (that is `Scenario`'s job; entry Depends-on `run-config-and-determinism` covers run config, and `mesh-asset-pipeline` is already DONE for mesh bounds).
- No changes to `Scenario` itself (scoped assumption: `benchmark-scenario-suite`, a separate pending entry, will decide whether `Scenario` delegates to `SceneGenerator`).
- No GPU/window involvement; no rendering code.

## 2. Architectural Principles & Golden Rules
- **Determinism is the product:** one seed ⇒ one scene, byte-for-byte; PRNG algorithm and draw order are part of the contract.
- **Portable determinism:** avoid implementation-defined `std::` distributions for the serialized path — map raw `std::mt19937_64` output explicitly so builds agree (scoped decision).
- **No allocation in hot loops:** buffers are reserved up front from the instance count; generation runs once, not per frame.
- **Namespace placement:** `nosp::benchmark`, mirroring `Scenario`.

## 3. Already-Implemented / Baseline State
- `include/nosp/benchmark/SceneGenerator.hpp` / `src/benchmark/SceneGenerator.cpp` do not exist — this entry is greenfield.
- `include/nosp/benchmark/Scenario.hpp` already ships nearly the same vocabulary: `DistributionType { UNIFORM_BOX, GAUSSIAN_CLUSTER, DIAGONAL_BAND, TOWER_STACK }` (exactly the entry's four modes), `ScenarioConfig{instanceCount, seed = 1337, sceneExtent}`, `GenerateInstances(const BoundingBox& meshLocalBounds)`, and binary IO with magic/version (`kTrajectoryMagic`, `kTrajectoryVersion = 1`) — the pattern to mirror for scene files.
- `src/render/InstancedRendererDemo.cpp` `BuildInstances` (line ~148) proves the recipe: seeded `mt19937`, transform = scale→rotate→translate, world AABB by transforming all 8 local corners.
- `tests/benchmark/test_scenario.cpp` covers `Scenario`'s determinism today; `tests/benchmark/` is the home for the new test.
- `assets/benchmarks/scenario_manifest.json` exists — the convention for generated benchmark inputs on disk.
- Mesh local bounds are available from the DONE `mesh-asset-pipeline` (bunny AABB per `.ignore/design_intent.md` §3).

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
- **Stage 1, Item 1 (`distribution-modes`, `scale-presets`):** Define in `SceneGenerator.hpp`: `enum class SceneDistribution { UNIFORM_BOX, GAUSSIAN_CLUSTER, DIAGONAL_BAND, TOWER_STACK }` (the four required modes), `struct SceneSpec { SceneDistribution distribution; std::uint64_t instanceCount; std::uint64_t seed; float extent; BoundingBox meshLocalBounds; }`, and named scale-preset constants `kScalePreset1k / 10k / 100k` (`distribution-modes`, `scale-presets`).
- **Stage 1, Item 2:** Declare `struct SceneInstance { Matrix transform; BoundingBox worldBounds; }` and `GenerateScene(const SceneSpec&)` returning a pre-reserved `std::vector<SceneInstance>` (`world-aabb-precompute` contract).
- **Stage 1, Item 3 (`scene-serialization`):** Declare `SaveSceneBinary(path, std::span<const SceneInstance>)` and `LoadSceneBinary(path)` with an 8-byte magic + format version + counts, mirroring `Scenario`'s trajectory IO pattern (`scene-serialization` contract).

### Stage 2: Core Algorithm & Implementation
- **Stage 2, Item 1 (`distribution-modes`):** Implement all four distributions driven by a single `std::mt19937_64` seeded from the spec's `uint64_t` seed, with an explicit in-repo bit→value mapping (no implementation-defined distributions), one documented draw order, and derived substreams per mode (`distribution-modes`).
- **Stage 2, Item 2 (`scale-presets`):** Preset helper returning a `SceneSpec` at 1k/10k/100k instances; all presets flow through the same seed path so a preset + seed fully determines the scene (`scale-presets`).
- **Stage 2, Item 3 (`world-aabb-precompute`):** Compute each instance's world AABB from the mesh's local AABB and its transform — use `nosp` transform-AABB (Arvo) once `core-geometry-math` provides it, otherwise the proven 8-corner transform used in `InstancedRendererDemo.cpp`; either way the result is deterministic and recorded in the file (`world-aabb-precompute`).
- **Stage 2, Item 4 (`scene-serialization`):** Binary writer/reader with fixed little-endian field layout (magic, version, counts, then `Matrix` + `BoundingBox` records); reject wrong magic/version loudly on load (`scene-serialization`).

### Stage 3: Verification
- **Stage 3, Item 1:** `tests/benchmark/test_scene_generator.cpp` registered with `add_test`: generate the same spec twice → serialize both → byte-identical files (hash compare); different seeds → different bytes; all four modes produce the requested instance count; save/load round-trips exactly.
- **Stage 3, Item 2:** Scale-preset check: 1k/10k/100k presets yield exactly those counts, and generation time/memory stays sane (100k reserved once, no per-instance reallocation).
- **Stage 3, Item 3:** Cross-run replay: generate → save → delete → regenerate from spec alone in a fresh run → byte-identical; full `ctest --output-on-failure` green.

## 5. Definite Acceptance Criteria
1. The same seed produces byte-identical scene files on two runs (its `Done when`) — verified by hash equality in the test suite.
2. All four distribution modes and all three scale presets exist and are exercised by tests.
3. Every instance carries a precomputed world AABB derived from the mesh local AABB and transform; `LoadSceneBinary` rejects wrong magic/version.
4. Determinism does not rely on implementation-defined `std::` distributions (raw `mt19937_64` mapping is part of the contract).
5. Full CTest suite passes; generation allocates once up front (no growth inside the generation loop).
