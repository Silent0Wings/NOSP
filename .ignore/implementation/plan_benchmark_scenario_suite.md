# Implementation Plan: Benchmark Scenario Suite (Versioned Matrix, Bit-Identical Replay)

**Feature Name:** `benchmark-scenario-suite`
**Plan Status:** 🟡 Planned
**Target Files:**
- `include/nosp/benchmark/Scenario.hpp`, `src/benchmark/Scenario.cpp`
- `assets/benchmarks/scenario_manifest.json`
- `tests/benchmark/test_scenario.cpp`
**Architectural References:**
- Backlog entry: `benchmark-scenario-suite` in `.ignore/todo/todo.md`
- `.ignore/architectural_solution.md` §3.4 (Spatial Partitioning Comparison Suite — the suite this matrix feeds)

## 1. Problem Statement & Scope

### 1.1 Problem
Most of the entry is implemented: `Scenario` covers the five-trajectory set, four distributions, seeded generation, binary trajectory save/load with magic + version, and manifest load/save; `assets/benchmarks/scenario_manifest.json` stores a version-1 matrix with seeds. What the Done-when demands — the matrix "is versioned and **replays bit-identically**" — is not asserted anywhere: `TestBinaryTrajectoryRoundTrip` compares poses with `CHECK_NEAR(..., 1e-6f)` (tolerance, not identity), no test regenerates a trajectory twice to prove seed determinism, and no test reads the shipped manifest (only a temp round-trip of `GetStandardPresets`), so drift between the presets, the shipped manifest, and the five required trajectory types would go unnoticed.

### 1.2 Scope
- Harden replay identity: exact-equality round-trip and repeat-generation determinism tests.
- Test the shipped manifest: version, seed presence, coverage of all five trajectory types, agreement with `GetStandardPresets`.
- Close any small coverage gaps found in the Stage 1 audit (e.g. random-walk seeding confirmation).

### 1.3 Non-Goals
- No new scenes/scales beyond the shipped matrix — **scoped assumption:** the fixed matrix is the five manifest scenarios (bunny mesh × five trajectories × {1k, 10k, 100k} instances); extending it is a separate entry.
- No comparison-harness work (its `orbit-playback-runner` consumes this suite; it has its own plan).
- No changes to `src/benchmark/BenchmarkMain.cpp` fixture behavior.

## 2. Architectural Principles & Golden Rules
- **Determinism by seed:** every trajectory/instance draw flows from `ScenarioConfig::seed` through `std::mt19937_64` — same seed, same bytes, no wall-clock or locale input.
- **Bit-identity means bits:** replay identity is asserted with exact equality (or `memcmp` over the binary form), never a tolerance.
- **The manifest is the contract:** `assets/benchmarks/scenario_manifest.json` is the single versioned record of the matrix; tests read the shipped file, not only temp copies.
- **Versioned formats on disk:** keep the `NOSPTRAJ` magic + `kTrajectoryVersion` and the manifest `version` field as the forward-compatibility gates.
- **Headless tests only:** scenario suites run without windowing (AGENTS.md benchmark rules).

## 3. Already-Implemented / Baseline State
- `include/nosp/benchmark/Scenario.hpp`: `DistributionType` (4), `TrajectoryType` (`FULL_SPHERE_ORBIT`, `EQUATORIAL_ORBIT`, `POLAR_CAP_HOLDOUT`, `DOLLY_ZOOM`, `FLY_THROUGH`), `ScenarioConfig` (meshPath, instanceCount, seed, sceneExtent, frameCount), `GenerateInstances`, `GenerateTrajectory`, `SaveTrajectoryBinary`/`LoadTrajectoryBinary` (magic `NOSPTRAJ`, version 1), `LoadManifest`/`SaveManifest`, `GetStandardPresets`.
- `src/benchmark/Scenario.cpp`: instance generation from seeded `mt19937_64` (line 97); `FLY_THROUGH` implemented as a seeded random-walk flythrough (line 234); five standard presets with distinct seeds (1337/4242/9999/7777/5555).
- `assets/benchmarks/scenario_manifest.json`: `version: 1`, five scenarios covering all five trajectory types at 1,000/10,000/100,000 instances, each with an explicit seed.
- `tests/benchmark/test_scenario.cpp`: trajectory generation (finite poses, all five types), binary round-trip with `CHECK_NEAR 1e-6f`, corrupt-magic rejection, temp manifest round-trip — green, but no bit-identity and no shipped-manifest test.
- `src/benchmark/BenchmarkMain.cpp` consumes `Scenario::GenerateInstances` (line 256); no production code loads the shipped manifest.

## 4. Staged Implementation Breakdown

### Stage 1: Matrix Audit & Gap List
- **Stage 1, Item 1:** Cross-check the three sub-tasks against the code and record the result in this plan's Execution Status: `trajectory-set` (five types present — confirm `FLY_THROUGH` is seeded random-walk), `scenario-manifest` (JSON with seeds present), `recorded-trajectory-io` (binary save/load present).
- **Stage 1, Item 2:** Enumerate the identity gaps: tolerance-based round-trip comparison, absent repeat-generation determinism test, shipped manifest never loaded by a test. Confirm `GetStandardPresets` field-by-field matches `scenario_manifest.json` (manual diff now; automated in Stage 2).

### Stage 2: Bit-Identity & Manifest Gates
- **Stage 2, Item 1 (`scenario-manifest` + `trajectory-set`):** Add a test that loads `assets/benchmarks/scenario_manifest.json` and asserts: `version == 1`; every scenario has a non-zero `seed`, `frameCount`, `instanceCount`; all five `TrajectoryType` values appear at least once; each entry equals the corresponding `GetStandardPresets()` record (id, trajectory, seed, scale).
- **Stage 2, Item 2 (`recorded-trajectory-io`, identity):** Replace the tolerance comparison in `TestBinaryTrajectoryRoundTrip` with exact per-field equality on every `Camera3D` member; add a byte-identity assertion (save → load → save produces a file identical to the first).
- **Stage 2, Item 3 (determinism):** Add a repeat-generation test: constructing the same `Scenario` twice with identical config yields exactly equal pose vectors (all five trajectory types), proving seed-determined replay independent of file IO.
- **Stage 2, Item 4 (manifest IO hardening):** If absent after Stage 1, add a corrupt-manifest case (invalid JSON / missing required field) asserting `LoadManifest` fails cleanly instead of emitting garbage configs.

### Stage 3: Verification
- **Stage 3, Item 1:** Run the full benchmark test suite (`tests/benchmark/test_scenario.cpp` and neighbors) under CTest — all green, no production code changed.
- **Stage 3, Item 2:** Re-run the Stage 1 preset-vs-manifest diff after any edit; the two must remain field-identical.
- **Stage 3, Item 3:** `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` report 0 (test edits cite the manifest path).

## 5. Definite Acceptance Criteria
1. A test loads the shipped `assets/benchmarks/scenario_manifest.json` and proves it is versioned (version 1), carries seeds for every scenario, and covers all five trajectory types (entry `scenario-manifest`).
2. Bit-identical replay is asserted, not assumed (entry Done-when): binary round-trip is exact per-field, save→load→save is byte-identical, and repeat `GenerateTrajectory` runs with the same seed are exactly equal for all five trajectory types.
3. Presets and shipped manifest are proven field-identical by test — drift fails CI.
4. The corrupt-manifest path fails cleanly (bad magic analog for JSON).
5. Full CTest green with no changes to `Scenario` production behavior beyond bug fixes the tests expose.
