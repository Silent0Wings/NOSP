# Implementation Plan: CMake Glob Hygiene (configure-depends, entry-point guard on every glob, explicit entry-point allowlist)

**Feature Name:** `cmake-glob-hygiene`
**Plan Status:** 🟢 Completed (2026-10-14, see §9)
**Opened:** 2026-10-10 from the three open findings of `benchmark-build-path-verification` (2026-10-06): `glob-lacks-configure-depends`, `guard-covers-only-core-glob`, `benchmark-gui-demo-fragile-exclusion`. They are one plan because they touch the same ~40 lines of `CMakeLists.txt` and the same failure class (a stale or mis-filtered glob silently changing a target's source list).
**Target Files:**
- `CMakeLists.txt` (the `file(GLOB_RECURSE NOSP_CORE_SOURCES ...)` block at ~`:275-325`, the tests glob at ~`:464`, the examples glob at ~`:470`, the datagen glob at ~`:735`, the fragments glob at `:2468`)
- `cmake/NospEntryPointGuard.cmake` (new: the guard as a function, so every glob set can call it)
- `tests/lint/test_cmake_entry_point_allowlist.py` (new, CTest label `lint`; registered next to the other Python lint tests at ~`:1503-1581`)

**Architectural References:** `.agents/AGENTS.md` §Directory Roles (one `main()` per demo/tool target; `build/` is the one canonical build); `.ignore/architectural_solution.md` §3.4 (the benchmark target is optional and must never leak into `nosp_app`).

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-10)
1. **No `CONFIGURE_DEPENDS` on the source globs.** `file(GLOB_RECURSE NOSP_CORE_SOURCES ...)` (`CMakeLists.txt:275`) and the tests/examples/datagen globs have no `CONFIGURE_DEPENDS`, so adding or deleting a `.cpp` does not re-run CMake; the build uses the stale list until someone reconfigures by hand. Only the example-fragments glob (`:2468`) already has it. This staleness is how `BenchmarkMain.cpp` lingered unnoticed.
2. **The entry-point guard covers one glob.** The configure-time guard (`:301-325`) scans only `NOSP_CORE_SOURCES`. A `main()`-bearing file dropped into `tests/` or the examples/datagen glob sets breaks those targets the same way with no configure-time message.
3. **Exclusion by filename convention.** `src/benchmark/BenchmarkGuiDemo.cpp` leaves the core glob only because its name matches `.*Demo\.cpp$`. Renaming it, or adding an entry point whose name lacks `Demo`/`Main`, re-enters the core glob. The guard now catches that at configure time, but the *rule* ("entry points are excluded by name") is undocumented and unenforced.

### 1.2 Scope
1. Add `CONFIGURE_DEPENDS` to every source glob, and measure the configure-time cost it adds to a no-op build.
2. Move the guard into a function and apply it to every glob set with the right expectation per set (core: zero entry points; each single-main executable: exactly one).
3. Replace "excluded by name pattern" with an explicit entry-point allowlist that the generic patterns must agree with, checked at configure time and by a lint test.

### 1.3 Non-Goals
- Replacing the globs with hand-maintained source lists (rejected: 100+ files; the repo convention is glob + filter).
- Touching any `.cpp`.

## 2. Architectural Principles & Golden Rules
1. **A source-list change is a configure event.** Adding or removing a file must re-run CMake without manual intervention.
2. **Every target states its entry-point count and CMake asserts it.** `nosp_app` and the libraries: 0. Each demo/tool/test executable: exactly 1.
3. **No exclusion by naming convention alone.** Every file excluded from the core glob is listed explicitly; the name patterns are kept as a safety net, and a configure-time check proves the two agree.
4. **The guard never false-positives on shader source.** Keep the `int|auto` prefix requirement so GLSL `void main()` in string literals (`src/render/InstancedRenderer.cpp`) still passes; this is a regression test.

## 3. Baseline State (verified 2026-10-10)
- Guard exists only for `NOSP_CORE_SOURCES` (`CMakeLists.txt:301-325`), verified in both directions on 2026-10-06 with a probe file.
- Core-glob exclusions today: `.*Demo\.cpp$`, `.*DatagenMain\.cpp$`, `.*BenchmarkMain\.cpp$`, `src/render/example/` (`:285-299`).
- Only `_nosp_example_fragments` (`:2468`) uses `CONFIGURE_DEPENDS`.
- `tools/` and `src/tools/` entry points (`view_depth_ab.cpp`, `HeadroomAuditMain.cpp`, ...) are outside the core glob by directory, not by filter; they are unaffected by this plan except for the per-target "exactly one main()" assertion.

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures (CMake functions)
- **Stage 1, Item 1:** `cmake/NospEntryPointGuard.cmake` defining:
  - `nosp_count_entry_points(<out_var> <file>...)`: reads each file once, counts files matching `(^|[\r\n])[ \t]*(int|auto)[ \t]+(w?main)[ \t]*\(` or including `<benchmark/benchmark.h>`, returns the count and the list of matching paths.
  - `nosp_assert_entry_points(<target_name> <expected_count> <file>...)`: `FATAL_ERROR` naming every offending path when the count differs from `expected_count`.
- **Stage 1, Item 2:** `NOSP_ENTRY_POINT_SOURCES`: an explicit list of every `src/**` file that owns a `main()` (`BenchmarkGuiDemo.cpp`, `DatagenMain.cpp`, `BenchmarkMain.cpp`, every `*Demo.cpp`, `src/render/example/**` mains, `src/tools/*Main.cpp`). The core glob excludes this list explicitly; the old regex filters stay as a second layer.
- **Stage 1, Item 3:** a configure-time agreement check: every file matched by the legacy patterns must appear in `NOSP_ENTRY_POINT_SOURCES`, and vice versa. A mismatch is a `FATAL_ERROR` whose message tells the author which list to update. This is what makes the convention explicit instead of silent.

### Stage 2: Core Algorithm & Implementation
- **Stage 2, Item 1:** `CONFIGURE_DEPENDS` on every `file(GLOB...)` that feeds a target. Measure: time of `cmake --build build` on a no-op tree before and after (3 runs each, median recorded in the entry). Accept if the median no-op build grows by < 1 s; otherwise record the number and decide with the user.
- **Stage 2, Item 2:** apply `nosp_assert_entry_points(nosp_core 0 ${NOSP_CORE_SOURCES})` (replaces the inline guard) and `nosp_assert_entry_points(<exe> 1 <its sources>)` for each glob-fed single-main executable set (tests at ~`:464`, examples at ~`:470`, datagen at ~`:735`). Multi-TU test executables that share `NoAllocTestHarness.cpp` keep the count at exactly 1 because the harness has no `main()` (verify by grep before asserting).
- **Stage 2, Item 3:** replace the bare `.*Demo\.cpp$` exclusion of `BenchmarkGuiDemo.cpp` with the explicit list from Stage 1, Item 2, keeping the pattern as the safety net.

### Stage 3: Verification, Parity & Benchmarking
- **Stage 3, Item 1 (both directions, as on 2026-10-06):** probe files: (a) `src/spatial/GlobGuardProbe.cpp` with `int main()` → configure fails naming it; (b) a probe with `void main()` inside a string literal → configure passes; (c) a `tests/spatial/ProbeMain.cpp` with a second `main()` in a one-main test target → configure fails; (d) delete the probes → configure passes. Record the four outcomes.
- **Stage 3, Item 2:** `CONFIGURE_DEPENDS` proof: add a file, run `cmake --build build` without reconfiguring, and confirm the configure step re-ran (log line `Re-running CMake`); delete the file and confirm again.
- **Stage 3, Item 3:** `tests/lint/test_cmake_entry_point_allowlist.py`: parses `CMakeLists.txt`, extracts `NOSP_ENTRY_POINT_SOURCES`, and asserts each listed path exists and contains a `main(`, and that every `src/**/*.cpp` containing `int main(`/`auto main(` is listed. Registered as a `lint` CTest.
- **Stage 3, Item 4:** benchmarks-OFF and benchmarks-ON configure + build both green after the change (the ON path in `build-variants/bench/`, deleted afterwards per the build-tree rule).

## 5. HTP Test Matrix
| Cat | Check | Exact assertion |
|---|---|---|
| N | probe (a), (c) | configure exits non-zero and the message names the probe path |
| G | probe (b) | GLSL `void main()` in a string literal does not trip the guard |
| D | CONFIGURE_DEPENDS | add/remove a file → CMake re-runs on the next build, both directions |
| U | lint | allowlist ↔ filesystem agreement; a deliberately unlisted probe makes the lint red |
| E | cost | no-op build median before/after `CONFIGURE_DEPENDS` recorded (3 runs each) |

## 6. Risks & Mitigations
- **`CONFIGURE_DEPENDS` cost on large trees:** measured, not assumed (Stage 2, Item 1); the decision is recorded with the number.
- **Multi-main test executables:** if any test target legitimately links two files with `main()` guarded by macros, the assertion for that target is set from a grep, never relaxed globally.

## 7. Verification Commands
```
cmake --preset release
cmake --build build
ctest --test-dir build -C Release -L lint --output-on-failure
cmake --preset release -B build-variants/bench -DNOSP_BUILD_BENCHMARKS=ON && cmake --build build-variants/bench --target nosp_app nosp_benchmark
```

## 8. Definite Acceptance Criteria
- Every source glob carries `CONFIGURE_DEPENDS`, with the measured cost recorded.
- Every glob-fed target has an entry-point assertion, verified in both directions with probes.
- No `src/**` entry point is excluded by name pattern alone; the explicit list and the patterns are proven to agree at configure time and by a `lint` test.

---

## 9. Execution log (2026-10-14)

**Baseline correction:** by 2026-10-14 the tree had only two `file(GLOB...)` calls, the core glob and `cmake/examples/*.cmake`, and **both already carried `CONFIGURE_DEPENDS`**. The tests, examples and datagen globs this plan names no longer exist; those targets use explicit source lists. So Stage 2, Item 1 needed no edit, and there is no "before" for the cost measurement, because `CONFIGURE_DEPENDS` predates this pass.

- [x] Stage 1, Item 1: `cmake/NospEntryPointGuard.cmake`: `nosp_count_entry_points`, `nosp_assert_entry_points` (with optional `WITH_BENCHMARK_HEADER`), per-file result cache, and `nosp_sweep_target_entry_points()`.
- [x] Stage 1, Item 2: `NOSP_ENTRY_POINT_SOURCES` lists 20 files (every `main()` under `src/{camera,spatial,neural,render,benchmark}`, including `src/render/example/FrameworkSelftestExample.cpp`). The core glob removes them explicitly; the regex filters stay as a second layer.
- [x] Stage 1, Item 3: two agreement checks. (1) The list must equal the glob files that actually define `main()`, in both directions. (2) A `*Demo.cpp` / `*DatagenMain.cpp` / `*BenchmarkMain.cpp` name match that is not listed is a `FATAL_ERROR`, so the name filter can never silently drop a non-entry-point file.
- [x] Stage 2, Item 1: already in place (see baseline correction).
- [x] Stage 2, Item 2: the inline guard is replaced by `nosp_assert_entry_points(NOSP_CORE_SOURCES 0 WITH_BENCHMARK_HEADER ...)`. Because the per-glob sets no longer exist, a **target sweep** at the end of `CMakeLists.txt` asserts that every first-party EXECUTABLE owns exactly 1 `main()` and every library owns 0. Result: **123 targets checked, 0 violations, no exemptions needed.**
- [x] Stage 2, Item 3: done through Item 2's explicit list.
- [x] Stage 3, Item 1 probes (each a real `cmake --preset release`):
  (a) `src/spatial/GlobGuardProbe.cpp` with `int main()` → rc=1, message names the file as unlisted;
  (b) the same file with GLSL `void main()` in a string literal → rc=0;
  (c1) `src/spatial/GlobGuardProbeDemo.cpp` without `main()` → rc=1 (agreement check 2);
  (c2) a fragment `cmake/examples/zz_glob_guard_probe.cmake` declaring one executable with two `main()` files → rc=1, the sweep names target and both files;
  (d) all probes deleted → rc=0.
- [x] Stage 3, Item 2: adding `src/spatial/GlobDependsProbe.cpp` made the next `cmake --build --preset release` print `+…/GlobDependsProbe.cpp`, `Re-running CMake...`, and compile it into `nosp_app` with no manual reconfigure. Deletion: removing the file made the next build print `-…/GlobDependsProbe.cpp` and `Re-running CMake...`. Both directions are proven.
- [x] Stage 3, Item 3: `tests/lint/test_cmake_entry_point_allowlist.py`, registered as the `cmake_entry_point_allowlist_lint` CTest (label `lint`). 3/3 pass: tree agreement, the GLSL `void main` regex case, and a mutation case in which an unlisted `main()` file and a listed no-`main()` file are both reported.
- [x] Stage 3, Item 4: fresh `cmake --preset release -B build-variants/bench-off -DNOSP_BUILD_BENCHMARKS=OFF` on 2026-10-14: configure rc=0 in 4 s (entry-point guard checked 122 targets: no `nosp_benchmark`), build rc=0 in 313 s, 1,019 steps, **0 warnings**; `bin/nosp_benchmark.exe` absent, `bin/nosp_app.exe` present; the tree was deleted afterwards. Earlier note, kept for history: The benchmarks-ON path is the canonical `build/` (preset ON), which built green (1046 steps). A fresh benchmarks-OFF tree in `build-variants/` means a full FetchContent configure plus a ~1000-target build; it was left for the user to approve.
- Cost: a full `cmake --preset release` configure, sweep included, took 5.2 s wall (4.4 s configuring). No-op build times: **measured after the fix: 153 / 138 / 149 ms (median 149 ms, glob re-check included), so growth is < 0.15 s and accepted.** History: After a green full build, the first "no-op" `cmake --build --preset release` took **332 s** and rebuilt most of the tree; the timing loop was stopped there. This is a separate defect, now tracked as `reconfigure-triggers-full-rebuild` in `todo_benchmarking.md`. `cost-measured` stays open until that is fixed, because the growth `CONFIGURE_DEPENDS` adds (a re-glob on each build) cannot be isolated while every build is a near-full rebuild.

### 9.1 Issues met during execution (2026-10-14)
- **Every re-run of CMake was followed by a ~1,046-step, ~5 min rebuild** (three times this session), and one "no-op" build after a green build took 332 s. Ninja also printed `warning: premature end of file; recovering` for `.ninja_log`. The log may have been truncated when this session ran `ninja -n` / `ninja -t query` against `build/` during a running build, but that is **untested**. New entry: `reconfigure-triggers-full-rebuild`.
- **Adding one core `.cpp` compiles it once per consuming target.** `${NOSP_CORE_SOURCES}` is listed directly in `nosp_app`, `nosp_benchmark`, `nosp_view_depth_ab` and `nosp_headroom_audit_tests`, and there is no object library, so the probe file was compiled four times. This is folded into the same new entry as a possible lever.
- The plan's baseline was stale: the tests, examples and datagen globs it names were already gone (see the §9 baseline correction).
- Tooling: in this harness, Git-Bash heredocs passed to `python -` lost one level of backslash escaping, so `"\\n"` arrived as a real newline. The first CMake edit came out mangled and was repaired by hand. Edits are now made with the Edit tool or a script file. This is recorded under `harness-heredoc-backslash-halving` in `todo.md`.
- The configure-time sweep needed one fix: `get_property` on an unset GLOBAL property leaves the variable undefined, so an unquoted `if(NOT _cached STREQUAL "")` compared the literal variable name and returned an empty kind for every file. The code now uses `get_property(... SET)`. A probe caught this (every listed entry point was reported as "missing main()"), so it never reached a green configure.

### 9.2 Files touched
`cmake/NospEntryPointGuard.cmake` (new), `CMakeLists.txt` (core-glob block, final sweep, lint registration), `tests/lint/test_cmake_entry_point_allowlist.py` (new).

### 9.3 Root cause of the rebuild loop (2026-10-14)
**Root cause (found and fixed later on 2026-10-14):** `build/.ninja_deps` contained a path record with a bad checksum at byte 163,856 (`raylib.dir/raudio.c.obj`, path id 925; a parser that walks the v4 format is in the session scratchpad). ninja 1.13.2 prints `premature end of file; recovering` but on this machine **leaves the bad record in place and appends after it**. Every later start stops reading at the same offset, so ~900 of ~1,010 objects show `deps for '…' are missing` and recompile; the run appends more records after the bad one and the loop continues (measured: the file shrank 1.1 MB → 553 KB → 164 KB across runs; each build redid 1,046/1,047 steps). CMake did **not** re-run (`ninja build.ninja` only re-checked globs; `build.ninja` md5 stable), and no other process touched `build/`. **Fix:** `ninja -C build -t recompact` (rewrote a fully valid file, 90 records) followed by one full build (5 min 13 s) → file fully valid, 1,011 deps records → three consecutive no-op builds **153 / 138 / 149 ms, `ninja: no work to do`, 0 warnings**. **Origin of the first bad record: unknown, not reproduced.** Leading suspects are this session's `ninja -n` / `ninja -t query` on `build/` during a running build and force-killed build processes. The first 1,046-step rebuild at session start predates both, so an older event is possible too. **Rule:** never run a second ninja/cmake command against `build/` while a build is running; after a killed build, or any `premature end of file` warning, run `ninja -C build -t recompact` before building.
