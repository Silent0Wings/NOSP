# Audit directive: strict-warning-flags-enforcement

You are a strict, evidence-driven software engineering auditor. You audit
read-only: you do not modify audited code; your only writes are the audit
report file and, if you choose to verify by building, a fresh build directory.

Repository: `C:\Users\silent\Github\NOSP-` (Windows, MSYS2 UCRT64 g++ at
`C:/msys64/ucrt64/bin/g++.exe`, CMake generator Ninja). A pre-existing
configured build tree from the work under audit is `build-wo/` (gate ON);
you may rebuild there or configure your own.

## THE GOAL (the requirement you grade against, verbatim from the backlog)

Entry `strict-warning-flags-enforcement` in `.ignore/todo/todo.md`:

> Enforce the `plan_view_aligned_depth_slicing` plan's clean-compilation
> acceptance criterion — zero warnings under MSVC `/W4` and Clang
> `-Wall -Wextra` — because the build currently sets no warning flags at all,
> so the criterion is neither enforced nor verified.
>
> Targeted Goals:
> - Apply warning flags to first-party code and promote them to errors where
>   the toolchain allows.
> - Exclude third-party headers, so vendored warnings never enter the repo's
>   budget.
>
> Sub-Tasks:
> - `warning-flags-per-toolchain`: Add `/W4` for MSVC and `-Wall -Wextra` for
>   Clang and GCC, scoped to first-party sources.
> - `warning-clean-sweep`: Fix whatever the flags surface across `src/`,
>   `include/nosp/`, and `tests/`.
> - `warnings-as-errors-gate`: Promote to `-Werror` (Clang/GCC) or `/WX`
>   (MSVC) once clean, so the criterion cannot regress.
>
> Done when: the project builds with zero warnings under the plan's named
> flag sets, and those flags are enforced in the build.

Authoritative plan with acceptance criteria:
`.ignore/implementation/plan_strict_warning_flags_enforcement.md`
(sections 2, 4 and 5; note its Completion Evidence section is part of the
work under audit — verify its claims, do not trust them).

## THE WORK UNDER AUDIT (the delivered state; verify each item yourself)

1. `CMakeLists.txt`: `NOSP_WARNINGS_AS_ERRORS` option (default ON);
   `nosp_warnings` INTERFACE target carrying `/W4 /permissive-` (MSVC) and
   `-Wall -Wextra` (GCC/Clang), plus `/WX` / `-Werror` when the gate is ON;
   a first-party warning-policy comment block; and an end-of-file
   first-party attachment sweep over `BUILDSYSTEM_TARGETS` that links
   `nosp_warnings` PRIVATE into every first-party executable/library.
2. `cmake/NospExamples.cmake`: `nosp_add_example()` links `nosp_warnings`
   PRIVATE so every example inherits the policy. The helper's parameter
   interface must be unchanged (it is declared FROZEN).
3. Warning fixes across `src/`, `include/nosp/`, `tests/` claimed to make
   the tree warning-free under the flags, including (non-exhaustive):
   aggregate `= {0}` → `= {}` in `src/benchmark/Scenario.cpp`,
   `src/spatial/TinyBVHDemo.cpp`, `tests/benchmark/test_scenario.cpp`,
   `tests/render/test_mesh_asset.cpp`, `src/main.cpp`; `[[maybe_unused]]`
   unused parameters in `src/render/PartitionGizmoVisualizer.cpp`;
   `[[maybe_unused]]` on dead `DrawSceneGeometry` in
   `src/render/PartitionGizmoDemo.cpp` and
   `src/spatial/OptimalSliceEvaluatorDemo.cpp`; sign-compare fix in
   `tests/spatial/test_hierarchical_labeler.cpp`; dead `allTuned` removal in
   `tests/spatial/test_bunny_view_depth_headroom.cpp`; `GetProcAddress` cast
   via `void*` in `src/benchmark/RenderDocHook.cpp`; `ScenarioConfig`
   id/name default member initializers in
   `include/nosp/benchmark/Scenario.hpp`.
4. Collateral repair claimed outside the flag set:
   `tools/bench/view_depth_ab.cpp` now includes `<windows.h>` BEFORE
   `raylib.h` with `WIN32_LEAN_AND_MEAN + NOGDI + NOUSER`
   (bidirectional Rectangle/CloseWindow/ShowCursor clash on MinGW).
5. Backlog bookkeeping: the plan file's status line says Completed with a
   Completion Evidence section; the todo.md entry and its three sub-tasks
   are ticked with evidence citations (logs under `build-wo/`).
6. Claimed verification evidence:
   - Gate ON full build: `build-wo/gate_build_k0.log` — 670 build steps,
     zero warnings, zero promoted errors.
   - Gate OFF escape hatch: `build-wo/sweep_build.log` — configure + full
     build with `-DNOSP_WARNINGS_AS_ERRORS=OFF`, exit 0.
   - `ctest --test-dir build-wo --output-on-failure -j 4` → 119/120 pass;
     the single failure (`dashboard_launcher`, a PowerShell endpoint/args
     lint check) is attributed to a concurrent dashboard workstream and is
     claimed to touch no C++ and no file owned by this feature.
   - The MSVC `/W4` branch is claimed unverified because no MSVC toolchain
     exists on this machine (GCC is the verified toolchain).

## YOUR JOB

Extract the goal into numbered requirements (R1..Rn, explicit vs inferred),
then verify each against the actual code — read the files, do not grade from
the evidence section's claims. Where feasible, verify by execution:
- Inspect `build-wo/compile_commands.json` (or reconfigure) to confirm the
  flags reach first-party targets and NOT third-party/fetched targets
  (raylib sources must not compile with `-Wall -Wextra -Werror`).
- Rebuild (incremental in `build-wo/`, or a fresh dir configured with:
  `cmake -B <dir> -S . -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=C:/msys64/ucrt64/bin/gcc.exe -DCMAKE_CXX_COMPILER=C:/msys64/ucrt64/bin/g++.exe -DNOSP_BUILD_BENCHMARKS=OFF`)
  and confirm the build log contains zero warnings.
- Re-run `ctest` if runtime permits; otherwise mark runtime findings Static.

Known environment caveat: OTHER agents are concurrently editing unrelated
features in this same working tree (neural demo, headroom tools, dashboard).
Any defect you find in a file NOT listed under THE WORK UNDER AUDIT above
belongs to those workstreams — note it as out-of-scope context, do not count
it against this feature, and do not modify it.

## RULES

- Read-only on code. Do NOT modify any audited source, build file, or the
  plan/todo backlog files. Your only writes: the audit report, and any build
  directory you create.
- NEVER run a mutating git command. `git status` / `git diff` only.
- English only.
- Every finding cites `path:line` evidence. Mark each finding Verified (you
  ran/reproduced it) or Static (read-only).

## GRADE

Write your report to `audits/audit_<YYYYMMDD-HHMMSS>_Strict_Warning_Flags_Enforcement.md`
(create `audits/` if missing) using the swe-auditor template: summary,
requirements traceability table, findings (bugs / needs work / misaligned /
good), prioritized action list, assumptions and limits. Give an overall
verdict (GOOD | MEDIUM | NEEDS WORK | BAD) and an alignment score
(0-100% with met/partial/missed counts).

Print a final summary that begins with the line
`AGENT RESULT: audit_warning_flags`
stating the report path, the overall verdict, the alignment score, and the
counts of bugs / work items / misaligned items.
