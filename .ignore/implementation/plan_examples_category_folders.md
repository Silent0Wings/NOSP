# Implementation Plan: Example Executables in Category Sub-Folders (manifest-driven dashboard)

**Feature Name:** `examples-category-folders`
**Plan Status:** 🟡 Planned
**Target Files:**
- `CMakeLists.txt` (new `nosp_add_example()` helper; per-target output directories; DLL copy per category folder; manifest generation)
- `cmake/NospExamples.cmake` (new: the helper + manifest writer)
- `scripts/dashboard_server.ps1` (resolve the launch path through the manifest)
- `scripts/dashboard.html` (category filters incl. the 2 new ones; cards loaded from the manifest; counts computed, not hand-typed)
- `tests/lint/test_examples_manifest.py` (new: manifest ↔ binaries ↔ dashboard consistency)

**Architectural References:**
- `.ignore/architectural_solution.md` §4 (Directory Structure & Responsibilities: demos as standalone executables) and §3.5 (Raylib rendering pipeline).
- `.ignore/todo/todo.md` "Runnable Interactive Demo Rule" (every major stage has a runnable interactive demo target).
- `.agents/AGENTS.md` (repository invariants).

**User decision (2026-10-06):** keep the dashboard's 5 categories and add 2 pipeline categories, giving 7 folders.

| Category (dashboard `data-category`) | Folder under `build/examples/` |
|---|---|
| Camera & Rig | `camera_rig/` |
| Spatial Indexing | `spatial_indexing/` |
| Render Engine | `render_engine/` |
| Neural Runtime | `neural_runtime/` |
| Benchmark | `benchmark/` |
| **Data Collection** (new) | `data_collection/` |
| **Training & Evaluation** (new) | `training_evaluation/` |

---

## 1. Problem Statement & Scope

### 1.1 Problem
- All 16 demo executables are emitted flat into `build/examples/`: `CMakeLists.txt:696-698` sets one `CMAKE_RUNTIME_OUTPUT_DIRECTORY` for the whole demo block.
- The category of each demo lives only in hand-written HTML (`scripts/dashboard.html`, `data-category` on 16 cards), and the filter counts are already stale: "All (13)" for 16 cards; "Spatial (3)" while 5 cards are tagged Spatial Indexing.
- `dashboard_server.ps1` launches `build\examples\<name>.exe` from the flat folder (lines 8, 27-33), so moving binaries would silently break launching.
- New pipeline examples (`pipeline-stage-examples`) need homes in two categories that do not exist yet.

### 1.2 Scope
1. A CMake helper `nosp_add_example(<target> CATEGORY <cat> TITLE "<title>" SUMMARY "<text>" KEYS "<controls>" SOURCES ...)`. It:
   - creates the executable (raylib, winmm on Windows, includes, as today);
   - sets the target's `RUNTIME_OUTPUT_DIRECTORY[_<CONFIG>]` to `build/examples/<folder>/`;
   - appends a manifest row;
   - registers the `--smoke 30` CTest (replacing the hand-maintained `NOSP_DEMO_SMOKE_TESTS` list).
2. **Migrate all 16 existing demos** to the helper, with the category from their current dashboard card:
   - Camera & Rig: orbit, trajectory_smoother, viewpoint_profiler, viewpoint_radar;
   - Spatial Indexing: evaluator, oriented_split, slice, neural_index, tinybvh;
   - Render Engine: instanced_renderer, partition_gizmo, telemetry_hud, viewer_presets;
   - Neural Runtime: neural_runtime;
   - Benchmark: benchmark_gui, headroom_evaluator.
   Recategorize only with a recorded reason (e.g. `headroom_evaluator` → Training & Evaluation, since it scores predictions against ground truth). The plan proposes that move; the implementer applies it and records it in the manifest's `moved_from`.
3. **The manifest** `build/examples/examples_manifest.json` is generated at configure time: a list of `{target, exe, category, folder, title, summary, keys, smoke}`.
4. **ONNX Runtime DLL:** copied into every category folder, extending the existing `file(COPY ...)` loop at `CMakeLists.txt:159-172`. MinGW runtimes are already statically linked (`mingw-runtime-dll-shadowing`).
5. **Dashboard:** `dashboard.html` fetches `/manifest` (served by `dashboard_server.ps1`) and renders cards, filter buttons and counts from it. The 2 new filter buttons appear automatically. `/launch?app=<target>` resolves the exe through the manifest (no path guessing) and starts it with the **repo root** as working directory, the same cwd the smoke tests use, so asset resolution is identical.
6. **Back-compat for one release:** a `build/examples/README.txt` (generated) lists where each old flat exe moved.

### 1.3 Non-Goals
- No source-file moves under `src/` (only build-output layout changes; a source reshuffle is a separate entry if wanted).
- No new examples here (that is `pipeline-stage-examples`).

## 2. Architectural Principles & Golden Rules
1. **Single source of truth:** a demo's category is declared once, in `nosp_add_example`. The dashboard, launcher, folder and smoke test all derive from it.
2. **No silent breakage:** the launcher refuses unknown targets with an HTTP 404 naming the manifest; it never probes paths.
3. **Smoke coverage is structural:** every example created through the helper gets a smoke test; a demo target created without the helper fails the lint.
4. Existing RAII/smoke conventions are unchanged (`--smoke <frames>` prints `SMOKE OK` after teardown).

## 3. Already-Implemented / Baseline State
- 16 `add_executable(nosp_*_demo ...)` blocks between `CMakeLists.txt:696` and the smoke block at about `:1035-1066`.
- The smoke list `NOSP_DEMO_SMOKE_TESTS` (16 names) runs `--smoke 30` from the source root with `PASS_REGULAR_EXPRESSION "SMOKE OK"`.
- `scripts/dashboard.html` (16 cards, 5 categories, stale counts) and `scripts/dashboard_server.ps1` (HTTP listener, `/launch`).

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
- **Stage 1, Item 1:** `cmake/NospExamples.cmake`: `nosp_example_category_folder(<cat> <outvar>)` (closed mapping table above; an unknown category is a `FATAL_ERROR`), `nosp_add_example(...)`, and `nosp_write_examples_manifest()` (called once at the end of `CMakeLists.txt`).
- **Stage 1, Item 2:** manifest JSON schema v1 `{ "version": 1, "examples": [ {target, exe, category, folder, title, summary, keys, smoke, moved_from} ] }`.

### Stage 2: Core Algorithm & Implementation
- **Stage 2, Item 1:** migrate the 16 demo blocks to `nosp_add_example` (sources and link libs unchanged); delete the hand list `NOSP_DEMO_SMOKE_TESTS`.
- **Stage 2, Item 2:** extend the DLL copy loop to all 7 category folders.
- **Stage 2, Item 3:** `dashboard_server.ps1`: `/manifest` endpoint; `/launch` resolved via the manifest; cwd = repo root.
- **Stage 2, Item 4:** `dashboard.html`: render cards from the manifest, plus filter buttons for the 7 categories with computed counts; remove the 16 hard-coded cards (their text moves into the `TITLE` / `SUMMARY` / `KEYS` arguments).

### Stage 3: Verification, Parity & Benchmarking
- **Stage 3, Item 1:** `tests/lint/test_examples_manifest.py` (CTest label `lint`). Required checks:
  - every manifest exe exists after build in its folder;
  - every `nosp_*_demo` target in the build appears in the manifest;
  - no exe remains in the flat `build/examples/` root;
  - every category folder holding an exe also holds `onnxruntime.dll` (when ORT is configured);
  - the dashboard renders exactly the manifest's rows (served-page count check);
  - every category has a filter button whose count equals its manifest rows.
- **Stage 3, Item 2:** all 16 `smoke_*` CTests stay green from their new folders.
- **Stage 3, Item 3:** launch test: start `dashboard_server.ps1` on a test port, request `/launch?app=nosp_orbit_demo` with `--smoke 5` passthrough (or a dry-run flag) and assert the process exits 0 with `SMOKE OK`; an unknown app → 404.

#### Heightened Test Protocol
| HTP | Test | Exact assertion |
|---|---|---|
| U | `category_mapping_closed` | an unknown CATEGORY → CMake configure `FATAL_ERROR` naming the category |
| I | `manifest_matches_binaries` | every row's exe exists; no orphan exe in any folder; no exe in the flat root |
| I | `dashboard_renders_manifest` | card count == manifest rows; per-category button counts == rows per category (fixes the stale 13 / 3 / 4 counts) |
| N | `unknown_launch_404` | `/launch?app=does_not_exist` → 404 with "not in examples_manifest.json" |
| G | `no_demo_without_helper` | a static scan of `CMakeLists.txt`: no `add_executable(nosp_*_demo` outside `nosp_add_example` |
| G | `every_example_smoked` | the number of `smoke_*` tests == manifest rows with `smoke: true` == all rows |
| V | `smoke_*` (×16, later ×N) | `SMOKE OK`, exit 0, from the category folders |
| D | `manifest_deterministic` | reconfigure twice → byte-identical manifest |
| E | `build/examples/README.txt` | old flat path → new path table |

## 5. Definite Acceptance Criteria
- `build/examples/` contains only the 7 category folders, the manifest and the README; every demo launches from the dashboard by category; all smoke tests pass; the lint passes; 0 new warnings.
