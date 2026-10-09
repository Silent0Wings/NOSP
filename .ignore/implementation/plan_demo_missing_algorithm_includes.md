# Implementation Plan: Direct `<algorithm>` Includes in the Three Demos That Lack Them

**Feature Name:** `demo-missing-algorithm-includes`
**Plan Status:** 🟢 Completed
**Target Files:**
- `src/camera/OrbitRigDemo.cpp`
- `src/spatial/OrientedSplitDemo.cpp`
- `src/render/PartitionGizmoDemo.cpp`
**Architectural References:**
- Backlog entry: `demo-missing-algorithm-includes` — `.ignore/todo/todo.md` line 613

---

## 1. Problem Statement & Scope

### 1.1 Problem
`src/camera/OrbitRigDemo.cpp`, `src/spatial/OrientedSplitDemo.cpp` and `src/render/PartitionGizmoDemo.cpp` use `std::clamp` / `std::fill` / `std::min` / `std::max` (including the initializer-list overload `std::max({...})`) but never `#include <algorithm>`. They compile only through transitive includes pulled in by raylib/std headers, so any header cleanup anywhere breaks them. The other 13 `*Demo.cpp` files include it directly — 16 demo translation units, two conventions.

### 1.2 Scope
- `add-algorithm-include`: add `#include <algorithm>` to the three files, in alphabetical position matching each file's existing standard-header include block.

### 1.3 Non-Goals
- No other include hygiene (IWYU) sweep, no reordering beyond inserting the one line, no changes to the 13 demos that already comply.
- No behavior, build-system, or test changes — this is a pure include addition.

## 2. Architectural Principles & Golden Rules
- **Include what you use:** a translation unit names every standard header whose facilities it calls; no reliance on transitive includes.
- **Convention uniformity:** all 16 `src/**/*Demo.cpp` files end up with the same direct `<algorithm>` include.
- **Minimal, surgical diff:** exactly one added line per file, placed alphabetically (`<algorithm>` first in the std block, before `<cmath>`), after the raylib headers.
- **Verification is mechanical:** the Done-when is a grep census plus a warning-free build.

## 3. Already-Implemented / Baseline State
- Census (verified): exactly 16 files match `src/**/*Demo.cpp`; 13 already contain `#include <algorithm>` (HeadroomEvaluator, MeshSplitter, BenchmarkGui, NeuralRuntime, NOSPNeuralIndex, OptimalSliceEvaluator, TrajectorySmoother, InstancedRenderer, ViewerPresets, TelemetryHud, ViewpointProfiler, TinyBVH, ViewpointRadar).
- The three offenders and their algorithm usage: `OrbitRigDemo.cpp` (`std::min`/`std::max` incl. `std::max({...})`, `std::clamp` in mouse-orbit code); `OrientedSplitDemo.cpp` (`std::min`/`std::max` incl. initializer-list form, `std::clamp`, `std::fill` on `visibleFlag`); `PartitionGizmoDemo.cpp` (`std::min`/`std::max` incl. initializer-list form, `std::clamp`).
- Insertion points (each file's std block is alphabetical, starting with `<cmath>`): `OrbitRigDemo.cpp` std block begins after `raymath.h`; `OrientedSplitDemo.cpp` std block begins after `raymath.h`; `PartitionGizmoDemo.cpp` std block begins after `raymath.h` — `<algorithm>` sorts before `<cmath>` in all three.
- All three demos build today and have working `--smoke` paths registered in the `NOSP_DEMO_SMOKE_TESTS` CTest loop (`smoke_nosp_orbit_demo`, `smoke_nosp_oriented_split_demo`, `smoke_nosp_partition_gizmo_demo`).

## 4. Staged Implementation Breakdown

### Stage 1: Include Audit
- **Stage 1, Item 1:** Re-run the census: list every `src/**/*Demo.cpp` with/without `#include <algorithm>` and with its algorithm-call sites, confirming the 13/3 split before touching anything.
- **Stage 1, Item 2:** Pin the exact insertion line per file: the first line of the standard-header block (immediately before `#include <cmath>`), keeping the existing blank-line grouping around the raylib headers intact.

### Stage 2: Add the Includes
- **Stage 2, Item 1:** `add-algorithm-include`: insert `#include <algorithm>` at the pinned position in `src/camera/OrbitRigDemo.cpp`.
- **Stage 2, Item 2:** `add-algorithm-include`: insert `#include <algorithm>` at the pinned position in `src/spatial/OrientedSplitDemo.cpp`.
- **Stage 2, Item 3:** `add-algorithm-include`: insert `#include <algorithm>` at the pinned position in `src/render/PartitionGizmoDemo.cpp`.

### Stage 3: Verification
- **Stage 3, Item 1:** Grep census: count of `src/**/*Demo.cpp` files containing a direct `#include <algorithm>` line = 16, with the three newly added files in the result set.
- **Stage 3, Item 2:** Rebuild the three demo targets with zero warnings (all 16 if a full build is cheap).
- **Stage 3, Item 3:** Run `ctest -R "smoke_nosp_orbit_demo|smoke_nosp_oriented_split_demo|smoke_nosp_partition_gizmo_demo"` — all green (exit 0, `SMOKE OK`, within timeout).

## 5. Definite Acceptance Criteria
1. The three demos compile with zero warnings — Done-when clause 1.
2. Grep shows all 16 `*Demo.cpp` files include `<algorithm>` directly (16/16 census, up from 13/16) — Done-when clause 2.
3. Each addition sits alphabetically at the head of its standard-header block; no other line in the three files changes.
4. The three demos' smoke CTests pass unchanged.

---

## 5. Completion Record (2026-10-08)

- **Census:** 17/17 `src/**/*Demo.cpp` files contain a direct `#include <algorithm>` (plan census of 16 plus `MeshViewerDemo.cpp`, added after planning).
- **Warning-free compile:** all three TUs compiled with the exact `build/compile_commands.json` flags — exit 0, zero diagnostics from `src/`/`include/nosp/`. A stricter `-Wall -Wextra` probe shows only pre-existing `external/raymath.h` `-Wmissing-field-initializers` diagnostics plus one pre-existing `-Wunused-function` (`DrawSceneGeometry`, `PartitionGizmoDemo.cpp:100`), which acceptance criterion 3 explicitly leaves untouched.
- **Smoke CTests:** `smoke_nosp_orbit_demo`, `smoke_nosp_partition_gizmo_demo`, `smoke_nosp_oriented_split_demo` — 3/3 passed (100%).
- **Diff:** exactly one added `#include <algorithm>` line per target file; no other line changed by this task.
