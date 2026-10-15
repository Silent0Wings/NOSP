# Implementation Plan: One intended default for `NOSP_BUILD_BENCHMARKS`

**Feature Name:** `benchmark-option-default-alignment`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Opened:** 2026-10-10 from the open finding `benchmark-option-default-mismatch` (2026-10-06).
**Target Files:**
- `CMakeLists.txt:26` (`option(NOSP_BUILD_BENCHMARKS ... ON)`) and the FetchContent block at ~`:380-390`
- `CMakePresets.json` (`base` preset sets `NOSP_BUILD_BENCHMARKS=ON`)
- `scripts/build.bat:14` (passes `OFF`), `scripts/build.ps1:19` (defaults `OFF`, `-EnableBenchmarks` turns it on)
- `scripts/setup_dependencies.*`, `README.md`, `scripts/README.md`
- `tests/lint/test_build_entry_points_agree.py` (new, CTest label `lint`)

**Architectural References:** `.agents/AGENTS.md` §6 (`build/` is the ONE canonical build via `cmake --preset release`); `.ignore/architectural_solution.md` §3.4.

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-10)
| Entry point | Benchmarks |
|---|---|
| `option()` default (`CMakeLists.txt:26`) | ON |
| `CMakePresets.json` `base` → `release`/`debug`/`tracy`/`warnings-noerror` | ON |
| `scripts/build.bat` | OFF (hard-coded) |
| `scripts/build.ps1` | OFF unless `-EnableBenchmarks` |

So the canonical path (`cmake --preset release`, per AGENTS.md) and a plain `cmake -B build -S .` both fetch and build google/benchmark, while both project scripts skip it. Two people following two documented paths get two different `build/` trees, and `nosp_benchmark` existence depends on which one was used. google/benchmark is fetched at configure time, so the ON default also makes an offline configure fail.

### 1.2 Scope
1. Decide the one intended default and apply it everywhere (option, presets, scripts, README).
2. Make the scripts delegate to the preset so there is one source of truth (recommended), or make them pass the same value explicitly.
3. Make the offline case fail with a clear message pointing at `-DNOSP_BUILD_BENCHMARKS=OFF`, instead of a raw FetchContent error.
4. A lint test that keeps the three entry points in agreement.

### 1.3 Non-Goals
- Changing what `nosp_benchmark` measures.

## 2. Golden Rules
1. **One source of truth.** The preset decides; scripts call the preset.
2. **No silent divergence.** A lint test fails if any script passes a `NOSP_BUILD_BENCHMARKS` value different from the preset's.
3. **Offline must be explicit, never a crash.** FetchContent failure → `FATAL_ERROR` with the exact flag to pass.

## 3. Baseline State (verified 2026-10-10)
- Benchmarks-ON configure/build/run was verified green on 2026-10-06 (`benchmark-build-path-verification`), and `BENCHMARK_ENABLE_WERROR OFF` is already forced.
- The `nosp_view_depth_ab` target is deliberately independent of the option (`CMakeLists.txt:424-428`), so it is not affected.

## 4. Staged Implementation Breakdown

### Stage 1: Decision (recorded in the backlog entry before any edit)
- **Stage 1, Item 1:** choose the default. **Recommendation: ON**, because the preset (the canonical path per AGENTS.md) already says ON, the ON path is verified green, and the Tracy preset and the comparison harness assume the benchmark target exists. OFF stays the documented offline/fast path.
- **Stage 1, Item 2:** list every place that documents or sets the value (grep `NOSP_BUILD_BENCHMARKS` across `scripts/`, `README*`, `docs/`, `.agents/`, `CMakePresets.json`), recorded as a table in the entry.

### Stage 2: Alignment
- **Stage 2, Item 1:** `scripts/build.bat` and `scripts/build.ps1` call `cmake --preset release` (and `--preset debug` for the debug flag) instead of hand-assembling `-D` flags; `-EnableBenchmarks` in `build.ps1` becomes `-NoBenchmarks` (passes `-DNOSP_BUILD_BENCHMARKS=OFF` on top of the preset). Help text updated.
- **Stage 2, Item 2:** in `CMakeLists.txt`, wrap the google/benchmark `FetchContent_MakeAvailable` so a fetch failure produces `FATAL_ERROR "google/benchmark could not be fetched (offline?). Configure with -DNOSP_BUILD_BENCHMARKS=OFF or populate external/benchmark."`. Also honour a pre-populated `external/benchmark/` via `FETCHCONTENT_SOURCE_DIR_BENCHMARK` so offline ON builds are possible.
- **Stage 2, Item 3:** README and `scripts/README.md`: one paragraph stating the default, the offline flag, and that `build/` is always produced by the preset.

### Stage 3: Verification
- **Stage 3, Item 1:** `tests/lint/test_build_entry_points_agree.py`: parses `CMakePresets.json` (`base.cacheVariables.NOSP_BUILD_BENCHMARKS`), `CMakeLists.txt` `option()` default, and both scripts; asserts the scripts do not hard-code a conflicting value and that the option default equals the preset value. Registered as a `lint` CTest.
- **Stage 3, Item 2:** fresh trees: `scripts\build.bat`, `scripts\build.ps1`, and `cmake --preset release` each produce the same `nosp_benchmark` presence in `build/bin`. Record the three results.
- **Stage 3, Item 3:** offline simulation: configure with `-DFETCHCONTENT_FULLY_DISCONNECTED=ON` on an empty `_deps`; the message from Stage 2, Item 2 appears and the exit code is non-zero; with `-DNOSP_BUILD_BENCHMARKS=OFF` the same configure passes.

## 5. HTP Test Matrix
| Cat | Check | Exact assertion |
|---|---|---|
| U | lint | option default == preset value; scripts carry no conflicting literal |
| N | offline | disconnected configure with ON → non-zero exit and the named message; with OFF → exit 0 |
| D | three entry points | identical `nosp_benchmark` presence from bat, ps1 and preset |
| E | entry table | the Stage 1, Item 2 table with every location updated |

## 6. Risks
- **Scripts used by playground `run_all.bat` flows.** Grep `playground/**/run_all.bat` and `scripts/*.bat` for calls into `build.bat` before changing its flags; the playground rules require `build/bin` from the preset, which this plan reinforces.

## 7. Verification Commands
```
ctest --test-dir build -C Release -L lint --output-on-failure
cmake --preset release -B build-variants/offline-check -DFETCHCONTENT_FULLY_DISCONNECTED=ON   # expected: FATAL_ERROR with the named message
cmake --preset release -B build-variants/offline-check -DFETCHCONTENT_FULLY_DISCONNECTED=ON -DNOSP_BUILD_BENCHMARKS=OFF   # expected: exit 0
```

## 8. Definite Acceptance Criteria
- One recorded default, identical across option, presets, scripts and README.
- A `lint` CTest guards the agreement.
- Offline configure with benchmarks ON fails with the named message; with OFF it passes.

- **2026-10-15 execution:** verified option/preset/scripts all ON-by-default via the preset; fixed `run_benchmarks.{bat,ps1}` passing the removed `-EnableBenchmarks` (silently ignored, no `[CmdletBinding()]`); lint extended with an undeclared-switch check (non-vacuous: flags the HEAD scripts); offline configure ON rc 1 with the named message, OFF rc 0. Online three-path identity is by construction (same preset call), not a fresh build.
