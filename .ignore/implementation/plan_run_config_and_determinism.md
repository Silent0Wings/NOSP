# Implementation Plan: Run Config & Determinism (Typed Config, Seeding, Provenance Manifests)

**Feature Name:** `run-config-and-determinism`
**Plan Status:** 🟡 Planned
**Target Files:**
- `include/nosp/Config.hpp` (new: `DatasetGenConfig` authority, `BenchmarkConfig`, manifest types)
- `src/Config.cpp` (new: JSON load/save + manifest writer)
- `src/spatial/DatagenMain.cpp` (add `--config file.json` + `--key=value` overrides)
- `CMakeLists.txt` (configure-time git-SHA header; new sources join `NOSP_CORE_SOURCES` via the existing glob)
- `tests/spatial/test_run_config.cpp` (new test; registered with `add_test`)
**Architectural References:**
- Backlog entry: `run-config-and-determinism` in `.ignore/todo/todo.md` (line 289)

---

## 1. Problem Statement & Scope

### 1.1 Problem
Offline tools trace their configuration only through hand-parsed CLI flags: `src/spatial/DatagenMain.cpp` maps `--views/--rays/--steps/--seed/...` 1:1 onto a struct, but no file-based config exists, no output carries a provenance record, and no build information (git SHA, compiler) is captured anywhere — `CMakeLists.txt` has no configure-time git step at all. A dataset cannot be regenerated from what it was, only from what someone remembers typing.

### 1.2 Scope
- One typed config authority in `include/nosp/Config.hpp`: `DatasetGenConfig` (superset) and `BenchmarkConfig`.
- `--config file.json` plus `--key=value` overrides for the offline CLIs, precedence: defaults < config file < explicit overrides.
- `manifest.json` written next to every output: config echo, git SHA (via a CMake-configured header), timestamp, compiler, record count.
- The mesh-asset-pipeline's deferred note (mesh normalization transform belongs in the dataset manifest) is absorbed here.

### 1.3 Non-Goals
- No changes to the Python training pipeline; no dataset format changes (schema stays as-is; the manifest is a sidecar).
- No GUI/runtime config — offline tools only.
- The `json-dependency` sub-task is already DONE (baseline), not re-done.

## 2. Architectural Principles & Golden Rules
- **Manifest-first determinism:** the manifest is the regeneration contract — if it cannot reproduce the run, it is incomplete.
- **Read-only git at configure time:** SHA capture uses a read-only `git rev-parse` inside CMake with an offline/`unknown` fallback; never a mutating git operation.
- **One JSON library:** `external/nlohmann/json.hpp` (vendored, already used by `src/camera/PoseSerializer.cpp` and `src/benchmark/Scenario.cpp`).
- **Source compatibility over renames:** existing call sites of `nosp::spatial::DatasetGenConfig` keep compiling during the move (alias, not fork).

## 3. Already-Implemented / Baseline State
- `include/nosp/Config.hpp` / `src/Config.cpp` do not exist.
- `nosp::spatial::DatasetGenConfig` already exists in `include/nosp/spatial/BatchDataCollector.hpp` (line 17): `viewCount, gridSteps, orbitRadius, fovyDeg, aspectRatio, rayGrid, threadCount, checkpointEvery, outputPath, resume, seed = 1337` — with the comment "no JSON config in this milestone (run-config-and-determinism is a later task)". The entry's idealized field list (mesh, N, distance multiplier, Ct/Ci, offset step) is a strict superset of some and disjoint from others — reconcile, do not duplicate.
- `BenchmarkConfig` appears nowhere in `include/` — greenfield.
- `external/nlohmann/json.hpp` is vendored; `src/camera/PoseSerializer.cpp` and `src/benchmark/Scenario.cpp` already serialize JSON (scenario manifest at `assets/benchmarks/scenario_manifest.json` is the existing precedent).
- `src/spatial/DatagenMain.cpp` hand-parses flags (incl. `--seed S`, default 1337) with strict usage/exit-code discipline — the CLI surface `--config` must extend without breaking.
- `CMakeLists.txt` has no `configure_file`/git-SHA wiring (grep verified) — `provenance-manifest` has no build-side support yet.
- `CollectStats` already reports `recordsWritten` and `crc32` — ready-made manifest fields for record count and integrity.

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
- **Stage 1, Item 1 (`config-structs`):** Create `include/nosp/Config.hpp` with the authoritative `DatasetGenConfig` — the existing fields plus the entry's missing ones (mesh path, distance multiplier, Ct/Ci, offset step) — defined under `namespace nosp`, with `namespace nosp::spatial { using DatasetGenConfig = nosp::DatasetGenConfig; }` preserving every current call site (scoped assumption: alias keeps `tests/spatial/test_batch_data_collector.cpp` and `DatagenMain` compiling unchanged) (`config-structs`).
- **Stage 1, Item 2 (`config-structs`):** Add `BenchmarkConfig` and a `RunManifest` struct: config echo, git SHA, ISO timestamp, compiler identification, seed, record count, output CRC32, mesh normalization transform (from `mesh-asset-pipeline`, when present) (`config-structs`).
- **Stage 1, Item 3:** Declare in `Config.hpp` / implement in `src/Config.cpp`: load a config from JSON, save a config/manifest to JSON via nlohmann, and a merged-override primitive (defaults < file < CLI overrides) (`cli-overrides` contract).

### Stage 2: Wiring & Provenance
- **Stage 2, Item 1 (`provenance-manifest`):** CMake configure-time build-info header: run read-only `git rev-parse HEAD` (fallback `unknown` when git/offline is unavailable), emit a configured header consumed by `Config.cpp`; add `src/Config.cpp` to the build (picked up automatically by the `NOSP_CORE_SOURCES` glob) (`provenance-manifest`).
- **Stage 2, Item 2 (`cli-overrides`):** Extend `nosp_datagen` parsing with `--config PATH` and `--key=value` overrides; map existing flag names 1:1 onto config fields; keep usage text, exit codes, and `--check-mesh` behavior intact (`cli-overrides`).
- **Stage 2, Item 3 (`provenance-manifest`):** Write `manifest.json` next to every output (`out/dataset.nospds` → `out/manifest.json`); when multiple outputs share a directory, suffix with the output stem (scoped assumption) — containing config echo, SHA, timestamp, compiler, record count, CRC32 (`provenance-manifest`).

### Stage 3: Verification
- **Stage 3, Item 1:** Bit-identical regeneration: run `nosp_datagen` → delete the dataset → regenerate driven ONLY by `manifest.json` → byte-identical file (same CRC32, same record count). This is the entry's `Done when`.
- **Stage 3, Item 2:** `tests/spatial/test_run_config.cpp` registered with `add_test`: JSON round-trip of both config types, override precedence (file beats default, `--key=value` beats file), malformed-config error path, manifest field completeness.
- **Stage 3, Item 3:** Run the other offline surfaces (`nosp_benchmark`, and `nosp_eval` if built) with the manifest path available; confirm `NOSP_BUILD_TESTS` suite stays green and no window is ever created by config/manifest code.

## 5. Definite Acceptance Criteria
1. Any dataset can be regenerated bit-identically from its manifest alone (its `Done when`) — demonstrated by the delete-and-regenerate hash/CRC comparison.
2. `include/nosp/Config.hpp` defines `DatasetGenConfig`, `BenchmarkConfig`, and `RunManifest` with one JSON authority; no second config dialect appears.
3. `--config file.json` + `--key=value` overrides work with the documented precedence, and existing CLI flags/exit codes are unchanged.
4. Every output directory carries a `manifest.json` with config echo, git SHA (or explicit `unknown`), timestamp, compiler, record count, and CRC32.
5. Full CTest green; config/manifest code paths are headless (no window, no GL).
