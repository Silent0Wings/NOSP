# Audit: Strict Warning Flags Enforcement (`strict-warning-flags-enforcement`)

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)**
>   - *Action*: Core code is safe and operational. Review non-blocking suggestions in *Needs Work* or *Out of Scope* only if user requests polish.
> - **Case 3: Verdict MEDIUM / NEEDS WORK (Gaps or Bugs Present)**
>   - *Action*: Functional gaps or bugs exist. Execute the numbered steps in **Prioritized Action List** in order, re-run tests, and update the audit.
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)**
>   - *Action*: Implementation contradicts spec or has critical flaws. **Halt dependent work.** Resolve critical items in **Prioritized Action List** immediately.
> - **Case 5: Verification Blocked / Incomplete (Environment / Tool Limit)**
>   - *Action*: Static read complete but runtime unverified. Inspect **Assumptions & Limits**, resolve build/test environment, execute verification, and re-audit.

- **Date:** 2026-10-08 22:27:41 (local, system clock)
- **Scope:** `CMakeLists.txt` (warning policy + gate + attachment sweep), `cmake/NospExamples.cmake` (`nosp_add_example`), warning-fix sites in `src/`, `include/nosp/`, `tests/`, `tools/bench/view_depth_ab.cpp` (collateral repair), backlog bookkeeping in `.ignore/todo/todo.md:303-314` and `.ignore/implementation/plan_strict_warning_flags_enforcement.md`, and the claimed evidence artifacts in `build-wo/` (`gate_build.log`, `gate_build_k0.log`, `sweep_build.log`, `ctest_run.log`, `unique_warnings.txt`, `compile_commands.json`).
- **Target/Oracle:** backlog entry `strict-warning-flags-enforcement` (`.ignore/todo/todo.md:303-313`, quoted verbatim in the directive `.ignore/agent_patches/tasks/audit_warning_flags.md`) plus the authoritative plan `.ignore/implementation/plan_strict_warning_flags_enforcement.md` sections 2, 4, 5 (its section 6 Completion Evidence treated as claims to verify, not as truth).
- **Method:** static read + execution. Fresh gate-ON configure/build in a new tree `build-audit-wf/` (Release, MSYS2 UCRT64 gcc/g++, Ninja, `NOSP_BUILD_BENCHMARKS=OFF` to mirror `build-wo/CMakeCache.txt`); `compile_commands.json` inspection of both trees (595 TUs each); full `ctest` on the fresh tree; gate-OFF rebuild of the same tree to exercise the escape hatch; `git status`/`git diff` read-only.
- **Overall verdict:** MEDIUM
- **Alignment score:** 88% (13 met, 2 partial, 1 missed of 16)

## Summary

The enforcement mechanism is real and verified by execution: `nosp_warnings` (`CMakeLists.txt:72-84`) plus per-target attachment (`cmake/NospExamples.cmake:202`, `CMakeLists.txt:2025-2048`) puts `-Wall -Wextra -Werror` on all 568 first-party translation units and on none of the 27 raylib/glfw TUs, and a fresh gate-ON build (698 steps) is warning-free with 120/120 CTest tests green. All 30 swept warning sites are fixed behavior-preservingly and the `nosp_add_example()` interface stayed frozen. Two real gaps remain: one vendored include path (`external/Octree/include`) is consumed as a plain `-I` by `nosp_benchmark_gui_demo` (`CMakeLists.txt:1078-1079`), so upstream diagnostics can still enter the budget there; and the Completion Evidence materially misrepresents its own artifacts — both "gate ON, zero warnings, zero errors" logs are **failed** builds (69 error lines each) that predate the 21:35 `view_depth_ab.cpp` repair, and the "gate OFF exit 0" log is a pre-fix warning-collection run. The code earns MEDIUM; the evidence trail needs repair before this entry can be trusted as closed.

## Requirements Traceability

| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | `/W4` (MSVC) and `-Wall -Wextra` (Clang and GCC) applied to first-party sources | Goal sub-task `warning-flags-per-toolchain` [explicit] | GOOD | `CMakeLists.txt:72-84`; `build-wo/compile_commands.json`, `build-audit-wf/compile_commands.json`: 568/568 first-party TUs carry `-Wall -Wextra` | MSVC branch present (`CMakeLists.txt:73-74`) but unexercised — no `cl.exe` on PATH |
| R2 | Fix every warning the flags surface across `src/`, `include/nosp/`, `tests/` | Goal sub-task `warning-clean-sweep` [explicit] | GOOD | `build-wo/unique_warnings.txt` (exactly 30 sites) and current sources: `= {0}` gone repo-wide; `[[maybe_unused]]` at `src/render/PartitionGizmoVisualizer.cpp:148,216,298`, `src/render/PartitionGizmoDemo.cpp:100`, `src/spatial/OptimalSliceEvaluatorDemo.cpp:148`; `allTuned` removed from `tests/spatial/test_bunny_view_depth_headroom.cpp`; sign-compare `== 0u`→`== 0` (git diff `tests/spatial/test_hierarchical_labeler.cpp:335`); `src/benchmark/RenderDocHook.cpp:86` casts `GetProcAddress` through `void*`; `include/nosp/benchmark/Scenario.hpp:30-31` default member initializers; `src/examples/training_evaluation/HeadroomAuditExample.cpp:81-85` unused locals discharged | 30/30 sites verified; `build-audit-wf/build-audit-wf-build.log` confirms nothing remains |
| R3 | Promote to `-Werror` (Clang/GCC) / `/WX` (MSVC) once clean | Goal sub-task `warnings-as-errors-gate` [explicit] | GOOD | `CMakeLists.txt:78-84`; both build trees: 568/568 first-party TUs carry bare `-Werror` | Gate default ON (`CMakeLists.txt:35`) |
| R4 | Exclude third-party headers; vendored warnings never enter the budget | Goal targeted goal 2 [explicit] | MEDIUM (partial) | ✓ 0/27 third-party TUs carry the policy (raylib/glfw keep only upstream flags: `rcore.c` `-Werror=implicit-function-declaration`, glfw `-Wall`) ✗ 10 TUs of `nosp_benchmark_gui_demo` compile with plain `-I external/Octree/include` (`CMakeLists.txt:1078-1079`) | See W2 |
| R5 | "Done when": the project builds with zero warnings under the named flag sets and the flags are enforced in the build | Goal `Done when` [explicit] | GOOD (Verified) | Fresh gate-ON build `build-audit-wf/build-audit-wf-build.log`: 698 steps, `warning:` = 0, `error:` = 0, `FAILED` = 0, exit 0 | The recorded `build-wo/` logs do not show this (see W1) |
| R6 | First-party-only attachment; no fetched subproject inherits the flags | plan §2, §5.3 [explicit] | GOOD | `CMakeLists.txt:2025-2048` (sweep over this directory's `BUILDSYSTEM_TARGETS` only; skips `::` and non-source targets); `cmake/NospExamples.cmake:196-202` (PRIVATE link) | Empirically confirmed: 0/27 raylib/glfw TUs affected |
| R7 | Every vendored include dir is `SYSTEM` ("system means silent") | plan §2, §5.3 [explicit] | MEDIUM (partial) | ✗ `CMakeLists.txt:1078-1079` (`INCLUDE_DIRS` with `external/Octree/include`) ✓ correct pattern elsewhere: `CMakeLists.txt:1458-1461`, `cmake/NospExamples.cmake:174-185` | See W2 |
| R8 | Warnings-as-errors ON by default; documented `NOSP_WARNINGS_AS_ERRORS=OFF` escape hatch | plan §5.2 [explicit] | GOOD (Verified) | `CMakeLists.txt:30-35`, `78-84`; gate-OFF reconfigure + full rebuild: exit 0, `warning:` = 0, `error:` = 0; flag flip confirmed (0 TUs with `-Werror`, 568 still `-Wall -Wextra`) — `build-audit-wf/build-audit-wf-gateoff-*.log` | The cited `sweep_build.log` does not demonstrate this (see W1) |
| R9 | The sweep changed no behavior: full CTest suite passes | plan §5.4 [explicit] | GOOD | `build-audit-wf/build-audit-wf-ctest.log:243`: "100% tests passed out of 120"; `build-wo/ctest_run.log:256`: 119/120 with `dashboard_launcher` failing (`:271`) on PowerShell endpoint/args lint (`:92-104`, no C++) — attribution to the concurrent dashboard workstream verified, and the test passes at audit time | |
| R10 | The clean-compilation criterion is mechanically verifiable from one build log | plan §5.5 [explicit] | GOOD | One log suffices: `build-audit-wf/build-audit-wf-build.log` shows zero `-W*` diagnostics tree-wide | |
| R11 | Warning policy documented in a `CMakeLists.txt` comment block | plan Stage 1, Item 3 [explicit] | GOOD | `CMakeLists.txt:37-71` (FLAGS / SCOPE / THIRD-PARTY IS EXEMPT / GATE TOGGLE) | One wording defect at `:50` (see W3) |
| R12 | `nosp_add_example()` links `nosp_warnings` PRIVATE; parameter interface unchanged (FROZEN) | directive work item 2, plan Stage 1, Item 1 [explicit] | GOOD | `cmake/NospExamples.cmake:136-142` (interface unchanged — `git diff HEAD` adds only the comment and the link line), `:202` | |
| R13 | Fixes are behavior-preserving; suppressions only with a written reason | plan §2, §4 Stage 2, Item 2 [explicit] | GOOD | No `-Wno-*`/`/wd` in `CMakeLists.txt`/`cmake/*`; no new `#pragma` shields (all 8 shields exist in git HEAD); `build-audit-wf/build-audit-wf-ctest.log:243` 120/120 | |
| R14 | Backlog bookkeeping: plan marked Completed with Completion Evidence; todo entry and its three sub-tasks ticked with evidence citations | directive work item 5 [inferred] | GOOD | `plan_strict_warning_flags_enforcement.md:4` (🟢 Completed), `:68-115` (Completion Evidence); `.ignore/todo/todo.md:303` (`[x]` entry), `:309-311` (`[x]` × 3 with citations) | `plan:9` cites "todo.md (line 300)" — the entry is at line 303 (see W3) |
| R15 | Claimed verification evidence substantiates the claims | directive work item 6 [inferred] | MISSED | `build-wo/gate_build.log:83` `FAILED ... CMakeFiles/nosp_view_depth_ab.dir/tools/bench/view_depth_ab.cpp.obj`, `:337` "ninja: build stopped: subcommand failed." (69 `error:` lines) and `build-wo/gate_build_k0.log:21` same failure, `:833` "ninja: build stopped: cannot make progress due to previous errors.", `:834` `BUILD_EXIT=0` — both cited as "670 build steps, zero warnings, zero errors"; `build-wo/sweep_build.log` (1023 lines, 260 `warning:` lines, no configure output, ends `[643/644]`) cited as "gate OFF configure + full build … exit 0" | See W1 |
| R16 | Collateral repair: `tools/bench/view_depth_ab.cpp` includes `<windows.h>` before `raylib.h` with `WIN32_LEAN_AND_MEAN + NOGDI + NOUSER` | directive work item 4 [inferred] | GOOD (Verified) | `tools/bench/view_depth_ab.cpp:40-83`; compiled clean in `build-audit-wf` (target `nosp_view_depth_ab`) | Untracked concurrent-workstream file; repair landed 21:35:07, i.e. after both cited gate logs failed on it |

Score: (13 met + 0.5 × 2 partial) / 16 = 87.5% ≈ **88%**.

## Findings

### Bugs

None found. The delivered enforcement code (flags, gate, sweep, helper attachment) is correct in every traced path, and the full suite passes.

### Needs Work

#### W1 [High] Completion Evidence cites failed builds as green — `.ignore/implementation/plan_strict_warning_flags_enforcement.md:96-107`, `.ignore/todo/todo.md:310-311` — Verified
- **Gap:** The claims "Gate ON: full tree, 670 build steps … zero warnings, zero errors (`build-wo/gate_build_k0.log`)" and "Gate OFF … completed exit 0 (`build-wo/sweep_build.log`)" are not supported by the cited artifacts.
  - `build-wo/gate_build.log` (the 670-step run) stops at step 88: `FAILED: [code=1] CMakeFiles/nosp_view_depth_ab.dir/tools/bench/view_depth_ab.cpp.obj` (`:83`) with 69 `error:` lines (the raylib `Rectangle`/`CloseWindow`/`ShowCursor` clash at `external/raylib/src/raylib.h:261` etc.) and `ninja: build stopped: subcommand failed.` (`:337`).
  - `build-wo/gate_build_k0.log` (586 steps) fails the same TU (`:21`), ends `ninja: build stopped: cannot make progress due to previous errors.` (`:833`), and then records `BUILD_EXIT=0` (`:834`) — the runner captured a wrong exit code (likely `$?` after a `tee` pipeline), which is how a failed build was recorded as successful.
  - `build-wo/sweep_build.log` is the pre-fix warning-collection build (260 `warning:` lines matching `unique_warnings.txt`'s 30 sites, no configure section, no exit marker, ends `[643/644]`), not a post-fix escape-hatch verification.
  - Both gate logs predate the `view_depth_ab.cpp` repair (file mtime 2026-10-08 21:35:07), so they cannot evidence the repaired state they are cited for.
  - The cherry-picked greps (`grep -c 'warning:'` → 0, `grep -cE 'error: .+\[-W'` → 0) are literally true but omit the 69 hard `error:` lines and the failed build status.
- **Work required:** 1. Re-record a green gate-ON build log from the current tree (e.g. `build-audit-wf/build-audit-wf-build.log`, 698 steps, zero diagnostics) and cite it in `plan:97-100` and `todo.md:310-311`. 2. Re-record (or drop) the gate-OFF claim; the escape hatch is genuinely verified by `build-audit-wf/build-audit-wf-gateoff-build.log`. 3. Fix the build runner's exit-code capture so `BUILD_EXIT` reflects ninja's status.

#### W2 [Medium] Vendored `external/Octree/include` consumed as a non-SYSTEM include — `CMakeLists.txt:1078-1079` — Verified
- **Gap:** `nosp_benchmark_gui_demo` passes `${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include` via `INCLUDE_DIRS` (plain `-I`), so the vendored OrthoTree headers compile as first-party code under `-Wall -Wextra -Werror`. Verified in both trees' `compile_commands.json`: exactly 10 TUs (all `nosp_benchmark_gui_demo` sources) carry plain `-I C:/Users/silent/Github/NOSP-/external/Octree/include`. This violates plan §5.3 ("vendored headers are `SYSTEM`-included and contribute no diagnostics") and the goal's targeted goal 2, and it contradicts the plan's own claim (`plan:79-82`, "the audit found no first-party target including third-party headers without `SYSTEM`") and the todo note (`todo.md:314`). The helper already supports the correct channel (`SYSTEM_INCLUDE_DIRS` → `-isystem`, `cmake/NospExamples.cmake:181-185`), used correctly at `CMakeLists.txt:1458-1461`.
- **Trigger/Impact:** Any warning inside OrthoTree headers (they are warning-prone enough that `src/spatial/OctreeIndex.cpp:61-66` wraps its include in a diagnostic shield) becomes a repo error the moment a header is included through this path — exactly the budget leak the entry exists to prevent. Currently latent: the tree builds clean.
- **Fix:** Move the path to the `SYSTEM_INCLUDE_DIRS` argument at `CMakeLists.txt:1078-1079` (delete it from `INCLUDE_DIRS`), and correct `plan:79-82` and `todo.md:314` to state the one gap that existed.

#### W3 [Low] Documentation drift and an inaccurate enforcement claim — `CMakeLists.txt:50`, `.ignore/implementation/plan_strict_warning_flags_enforcement.md:9` — Static
- **Gap:** (a) The policy block says the sweep "fails configuration if one is ever left unattached" (`CMakeLists.txt:50`); the sweep (`:2037-2048`) silently auto-attaches and never fails — nothing guards against a target escaping the enumeration (e.g. a first-party `add_subdirectory` target). (b) `plan:9` cites the backlog entry at "todo.md (line 300)"; it is at line 303 (drift from concurrent edits).
- **Work required:** 1. Reword `CMakeLists.txt:50` to describe auto-attachment (or add a real post-condition check). 2. Refresh the plan's line reference.

### Out of Scope / Misaligned

#### M1 [Low] Pre-existing `-Wall`/`-Wextra` pragma shields that also cover first-party headers — `src/render/ViewerPresetsDemo.cpp:41-49`, `src/render/ViewpointRadarDemo.cpp:35-43` — Static
- **Why misaligned:** These shields wrap first-party headers (`nosp/render/ViewerPresets.hpp`, `nosp/render/example/SceneDraw.hpp`) in wholesale `-Wall`/`-Wextra` ignores, so first-party header diagnostics are invisible in those TUs. All 8 pragma shields in `src/` exist in git HEAD and predate this feature (verified with `git show HEAD:<file>`), so they belong to the demo/index workstreams and are **not counted** against `strict-warning-flags-enforcement`; per the audit directive they are noted as out-of-scope context only.
- **Action:** FIX (narrow the shields to the vendored includes they are documented to protect).
- **Details:** The other six shields correctly cover only vendored includes and carry written reasons, consistent with plan §2.

### Good

- Enforcement is end-to-end real, not cosmetic: `nosp_warnings` (`CMakeLists.txt:72-84`) → helper link (`cmake/NospExamples.cmake:202`) → end-of-file sweep (`CMakeLists.txt:2025-2048`, correctly skipping `::`/non-source targets and never reaching fetched subprojects). Verified on 595 TUs in two independently configured trees.
- Third-party isolation is empirically clean: 0/27 raylib/glfw TUs carry `-Wall -Wextra -Werror`; raylib's `-Werror=implicit-function-declaration -Werror=pointer-arith` are upstream's own flags (`external/raylib` CMake).
- The warning-clean sweep was executed, recorded (`build-wo/unique_warnings.txt`, exactly 30 unique sites) and all 30 fixes are present and behavior-preserving — including the diff-verified sign-compare fix and the removal of the dead `allTuned` summary.
- FROZEN interface respected: `git diff HEAD -- cmake/NospExamples.cmake` adds only a comment and the PRIVATE `nosp_warnings` link; no parameter was added, renamed, or removed.
- Backlog bookkeeping is complete and unusually detailed (plan status + Completion Evidence; todo entry and all three sub-tasks ticked with citations).
- The `dashboard_launcher` failure claim is accurate: `build-wo/ctest_run.log:92-104` shows PowerShell endpoint/args lint (404s), no C++ involvement; the test passes at audit time (fixed by the concurrent workstream).

## Prioritized Action List

1. **W1** — Re-record a green gate-ON build log from the current tree and cite it in `plan_strict_warning_flags_enforcement.md:96-107` and `.ignore/todo/todo.md:310-311`; replace or drop the `sweep_build.log` gate-OFF claim; fix the runner's exit-code capture (`build-wo/gate_build_k0.log:834` reports `BUILD_EXIT=0` after a failed ninja).
2. **W2** — Move `external/Octree/include` from `INCLUDE_DIRS` to `SYSTEM_INCLUDE_DIRS` at `CMakeLists.txt:1078-1079`; then correct the plan's Stage 1 SYSTEM-audit claim (`plan:79-82`) and the `todo.md:314` note.
3. **W3** — Reword `CMakeLists.txt:50` ("fails configuration" is not what the sweep does) and refresh the plan's `todo.md` line reference (`plan:9`).

## Assumptions & Limits

- **MSVC branch unverified (as claimed):** no `cl.exe` on PATH (checked). The `/W4 /permissive-` + `/WX` code path (`CMakeLists.txt:73-83`) was reviewed statically only; the claim that cross-toolchain verification remains with `msvc-mingw-demo-compile-verification` is consistent with the plan (`plan:113-115`).
- **Concurrent workstreams:** the tree carries 141 modified files plus untracked `tools/bench/` from parallel work (neural demo, headroom tools, dashboard, training). Per the audit directive, defects in files outside *THE WORK UNDER AUDIT* are not counted against this feature. Evidence logs in `build-wo/` may also have been overwritten by later runs (mtimes 20:16–21:39); the artifacts were graded as they exist at audit time.
- **Build configuration:** my fresh tree mirrors `build-wo/CMakeCache.txt` (Release, MSYS2 UCRT64 gcc/g++, Ninja, `NOSP_BUILD_BENCHMARKS=ON→OFF` per cache, `NOSP_ENABLE_TRACY=OFF`, tests ON). The Google Benchmark / Tracy fetch paths were therefore not exercised.
- **Third-party pragma shields** (git HEAD) were reviewed only enough to establish provenance; they are not part of this entry.
- **Runtime verification performed:** fresh gate-ON build (698 steps, exit 0, zero diagnostics), full CTest (120/120), gate-OFF rebuild (exit 0, zero diagnostics, `-Werror` correctly removed). `build-wo/` was not rebuilt or modified; `git` used read-only (`status`, `diff`, `show`, `log`).

---

## Remediation Addendum (2026-10-08, by the audited workstream — Case 3 response)

All three prioritized action items were executed after this audit was written.

- **W1 (evidence trail):** replaced the misleading citations in
  `plan_strict_warning_flags_enforcement.md` and `.ignore/todo/todo.md`.
  The authoritative gate-ON artifact is now `build-wo/gate_final.log` — a
  full clean rebuild of the whole tree after the remediation edits:
  698/698 build steps, exit code captured directly (`BUILD_EXIT=0`, no
  pipeline distortion), 0 `warning:` lines, 0 `error:` lines. The gate-OFF
  claim now cites `build-warnflags-noerr/` and this audit's own
  `build-audit-wf/build-audit-wf-gateoff-build.log`. The earlier
  `gate_build.log` / `gate_build_k0.log` / `sweep_build.log` runs are
  explicitly marked as not-green evidence (they predate the
  `view_depth_ab.cpp` repair / are pre-fix warning-collection runs).
- **W2 (Octree non-SYSTEM include):** `external/Octree/include` moved from
  `INCLUDE_DIRS` to `SYSTEM_INCLUDE_DIRS` on `nosp_benchmark_gui_demo`
  (`CMakeLists.txt`, benchmark-gui declaration). The post-remediation clean
  rebuild recompiled the target and the full tree stayed warning-free.
- **W3 (documentation):** the policy comment now says the sweep "links the
  policy into every remaining first-party target automatically, so none can
  escape the budget" (it no longer claims a configure-time failure), and the
  plan's backlog reference reads `todo.md (line 303)`.
- **Re-verification (Case 3 "re-run tests"):** full clean gate-ON rebuild →
  `build-wo/gate_final.log` (698/698, `BUILD_EXIT=0`, zero diagnostics);
  full CTest → `build-wo/ctest_final.log` (**120/120 pass, 100%**,
  `CTEST_EXIT=0`), including `dashboard_launcher`.

With W1-W3 closed and both verification runs green, the open items from
this audit are resolved; R4/R7/R15 should now grade GOOD against the
remediated tree.
