# Implementation Plan: `--check-mesh` Regression Gate for `nosp_datagen`

**Feature Name:** `datagen-check-mesh-regression-gate`
**Plan Status:** 🟡 Planned
**Target Files:**
- `tests/spatial/test_batch_data_collector.cpp` (T7 cli-smoke block, `main()`)
- `CMakeLists.txt` (batch_data_collector / nosp_datagen wiring, only if locator or deps need changes)
**Architectural References:**
- Backlog entry: `datagen-check-mesh-regression-gate` in `.ignore/todo/todo.md` (line 1491)
- Related Done-when being gated: `mesh-asset-pipeline` (cited in `src/spatial/DatagenMain.cpp` lines 169-172)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The `mesh-asset-pipeline` Done-when — "`nosp_datagen` loads the bunny and reports the triangle count and bounds with no window created" — is checkable by hand but asserted by no test. `src/spatial/DatagenMain.cpp` implements `--check-mesh` (prints `vertices`, `triangles`, `rejectedFaces`, `aabb min/max/center`, `radius`, `window        none (headless)`, returns 0), yet no test executes that mode. If the flag regresses (wrong counts, wrong bounds, a window appearing, nonzero exit), the suite stays green.

### 1.2 Scope
- Extend the existing datagen CLI smoke coverage in `tests/spatial/test_batch_data_collector.cpp` to run `nosp_datagen --check-mesh` and assert exit 0, the canonical vertex/triangle counts, the reported bounds, and the headless marker.
- Ensure the smoke harness actually locates the binary when CTest invokes it (today's locator may silently skip).

### 1.3 Non-Goals
- No change to `--check-mesh` semantics or output format in `src/spatial/DatagenMain.cpp`.
- No changes to the bunny asset, `MeshAsset` loader, or dataset collection logic.
- No new test executable — this extends the existing `nosp_collector_tests` suite only.

## 2. Architectural Principles & Golden Rules
- **A gate must be reachable:** a check that can silently skip (`cli-smoke: skipped`) is not a gate; verify the binary is found under CTest before trusting the assertion.
- **Assert exact canonical values:** vertex/triangle counts and bounds are compared against recorded constants, not merely "some number printed".
- **Headless means headless:** the assertion includes the `window        none (headless)` line and exit 0 with no `--out` argument.
- **Tolerant-locator convention preserved:** the suite's documented skip-on-missing-binary behavior stays; only its reachability is fixed.
- **Reference hygiene:** never write a path into the test or plan that does not exist.

## 3. Already-Implemented / Baseline State
- `src/spatial/DatagenMain.cpp` lines 155-156 parse `--check-mesh`; lines 173-204 run it: resolves `kBunnyAssetRelativePath`, loads the OBJ, prints `mesh/vertices/triangles/rejectedFaces/aabb min/aabb max/aabb center/radius/window`, returns 0 (returns 2 on missing/unreadable asset). It exits before the `--out` requirement and before any window could be created.
- `tests/spatial/test_batch_data_collector.cpp` `TestCliSmoke()` (lines 567-627) runs the happy path (`--views 4 --threads 2 --out`) and an unknown-flag path only. Grep confirms no test anywhere runs `--check-mesh`.
- Locator risk: `TestCliSmoke` searches `nosp_datagen.exe`, `.\nosp_datagen.exe`, `nosp_datagen`, `./nosp_datagen` in the CWD, but `CMakeLists.txt` line 1051 sets `CMAKE_RUNTIME_OUTPUT_DIRECTORY` to `${CMAKE_BINARY_DIR}/bin`, and `add_test(NAME batch_data_collector ...)` (line 1240) sets no `WORKING_DIRECTORY`. If CTest's CWD is the build root, the locator misses `bin/` and the whole smoke block prints `cli-smoke: skipped` — the gate would be a no-op.
- `CMakeLists.txt` lines 1241-1244 already `add_dependencies(nosp_collector_tests nosp_datagen)`.
- Canonical geometry constants are NOT yet recorded anywhere in the test; they must be captured from a real `--check-mesh` run during Stage 1.

## 4. Staged Implementation Breakdown

### Stage 1: Reachability Audit & Canonical Fixture Capture
- **Stage 1, Item 1:** Run `ctest --test-dir build -C Release -R batch_data_collector -V` and inspect whether T7 executes or prints `cli-smoke: skipped`. If skipped, extend the candidate list with the `bin/`-relative spellings (e.g. `bin/nosp_datagen.exe`, `.\bin\nosp_datagen.exe`) or set a CTest `WORKING_DIRECTORY`, in `CMakeLists.txt` or the test — whichever matches how the suite actually resolves the binary today.
- **Stage 1, Item 2:** Run `build/bin/nosp_datagen.exe --check-mesh` once, record exit code and the full output block (vertices, triangles, rejectedFaces, aabb min/max/center, radius) as the canonical fixture values to embed in the test, with a comment naming the source run and the bunny asset path.

### Stage 2: The Gate Itself
- **Stage 2, Item 1:** Add a `TestCheckMeshCli()` step (or a `--check-mesh` section inside `TestCliSmoke()`) that invokes the located binary with `--check-mesh` and no `--out`, using the existing `shellCmd`/`quote` helpers for the cmd.exe quote-stripping pitfall.
- **Stage 2, Item 2:** Assert: exit code `0`; stdout contains `vertices      <canonical>` and `triangles     <canonical>` exactly; the `aabb min`/`aabb max`/`aabb center`/`radius` lines match the recorded values to the printed precision; and `window        none (headless)` is present (the no-window claim).
- **Stage 2, Item 3:** Call the new step from `main()` beside `TestCliSmoke()` and keep the same missing-binary skip semantics so the suite behaves consistently when `nosp_datagen` is not configured.

### Stage 3: Verification & Negative-Gate Proof
- **Stage 3, Item 1:** `ctest --test-dir build -C Release -R batch_data_collector` passes with the new assertions actually executed (output shows the check-mesh step, not `skipped`).
- **Stage 3, Item 2:** Prove the gate bites: temporarily alter one expected constant locally, confirm the suite FAILS with a readable diagnostic, then revert (no committed change).
- **Stage 3, Item 3:** Full `ctest --test-dir build -C Release` sweep stays green (57/57 plus the extended suite), zero new warnings.

## 5. Definite Acceptance Criteria
1. A CTest run executes `nosp_datagen --check-mesh` and asserts the canonical vertex count, triangle count, and bounds — the entry's `assert-check-mesh-output` sub-task is complete.
2. Changing any reported `--check-mesh` value (or making it create a window / exit nonzero) turns `batch_data_collector` red — the entry's Done-when ("a CTest suite fails if `--check-mesh` stops reporting the canonical geometry") is demonstrably true via the Stage 3 negative proof.
3. The check-mesh step is observed running under CTest (never reported as `skipped` on a tree where `nosp_datagen` builds).
4. No behavior of `nosp_datagen` itself changes; only the test gains assertions.

## Execution Status (2026-10-16)

- Done: T7 asserts --check-mesh output (exit 0, counts, bounds, radius, headless). Locator reached the binary (NOSP_DATAGEN_EXE). Negative proof: 4969 triangles expected -> FAIL with the missing line.
