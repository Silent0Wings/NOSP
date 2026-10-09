# Directive: strict-warning-flags-enforcement

You are a senior C++20 / CMake / Raylib engineer. Repository:
`C:\Users\silent\Github\NOSP-` (Windows, PowerShell 5.1, MSYS2 UCRT64 g++ at
`C:/msys64/ucrt64/bin/c++.exe`, CMake generator Ninja).

## Your goal

Implement the plan `.ignore/implementation/plan_strict_warning_flags_enforcement.md`
end to end. Today the build sets NO warning flags at all, so the repo's
"zero warnings under MSVC /W4 and Clang -Wall -Wextra" acceptance criterion is
neither enforced nor verified. You will:

1. **Stage 1 — flags per toolchain:** create an `nosp_warnings` INTERFACE
   library in `CMakeLists.txt` (declared early, before any first-party target)
   that carries `/W4 /permissive-` for MSVC and `-Wall -Wextra` for Clang/GCC,
   and link it PRIVATE into EVERY first-party target: `nosp_app`,
   `nosp_benchmark`, every `nosp_*_tests` executable, every tool target, and
   every example (attach it inside `cmake/NospExamples.cmake`'s
   `nosp_add_example()` so `cmake/examples/*.cmake` fragments inherit it for
   free — the helper's parameter interface is FROZEN, do not change it).
2. **Stage 1 — SYSTEM audit:** audit every `target_include_directories` on
   first-party targets; any vendored/third-party include path that is not
   already SYSTEM must become SYSTEM so third-party diagnostics never enter
   the warning budget (e.g. `external/nlohmann` is vendored nlohmann/json).
3. **Stage 1 — policy doc:** add a comment block in `CMakeLists.txt` stating
   which flags, which scope, why third-party is exempt, and how the Stage 3
   gate is toggled.
4. **Stage 2 — warning-clean sweep:** configure and build ALL first-party
   targets with the new flags, collect every warning, and fix them across
   `src/`, `include/nosp/`, and `tests/` with REAL, behavior-preserving fixes
   (cast fixes, unused-parameter removal/`[[maybe_unused]]`, sign fixes,
   initialization order, etc.). A suppression (`#pragma` or `-Wno-`) is allowed
   only with a comment naming the exact warning and the reason.
5. **Stage 3 — warnings-as-errors gate:** add a CMake option
   `NOSP_WARNINGS_AS_ERRORS` (default ON) that adds `/WX` (MSVC) or `-Werror`
   (Clang/GCC) to the `nosp_warnings` interface target, with the OFF escape
   hatch documented. Fetched dependencies (raylib, Google Benchmark, Tracy)
   and all SYSTEM includes must remain untouched by the gate.
6. Rebuild everything with the gate ON and prove the build log is warning-free
   and error-free; then prove the full CTest suite stays green.

## Read these first, in order

1. `.ignore/implementation/plan_strict_warning_flags_enforcement.md` —
   authoritative spec (staged breakdown section 4, acceptance criteria
   section 5).
2. `.agents/AGENTS.md` and `.agents/execute_prompt.md` — repo rules.
3. `CMakeLists.txt` in full (about 1,537 lines) — enumerate every first-party
   target so none is missed.
4. `cmake/NospExamples.cmake` — the FROZEN `nosp_add_example()` interface.

## Hard constraints

- NEVER run a mutating git command. `git status` / `git diff` only.
- All comments, docs and test assertions in English.
- Per-target attachment only: no directory-scope `add_compile_options`, and
  the flags must never reach fetched subprojects (raylib, Google Benchmark,
  Tracy) or any SYSTEM-included vendored header.
- Warning fixes must be behavior-preserving. Do not refactor, rename, or
  restructure beyond what a warning fix requires.
- Build in a FRESH directory `build-warnflags/` so no stale cache masks
  anything:
  `cmake -B build-warnflags -S . -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=C:/msys64/ucrt64/bin/gcc.exe -DCMAKE_CXX_COMPILER=C:/msys64/ucrt64/bin/g++.exe -DNOSP_BUILD_BENCHMARKS=OFF`
  (`NOSP_BUILD_BENCHMARKS=OFF` avoids the network FetchContent of Google
  Benchmark; the nosp_benchmark target shares NOSP_CORE_SOURCES with nosp_app,
  so its sources are still covered by the sweep — say so in your report).
- Then run `ctest --test-dir build-warnflags --output-on-failure` and make
  sure every test passes.
- Also configure once with `-DNOSP_WARNINGS_AS_ERRORS=OFF` to prove the escape
  hatch still builds.

## Exclusive file ownership (create/edit ONLY these)

- `CMakeLists.txt`
- `cmake/NospExamples.cmake` (attach inside `nosp_add_example()` only — do not
  change its parameter interface)
- `cmake/examples/*.cmake` (only if strictly needed for flag coverage)
- `include/nosp/**`, `src/**`, `tests/**` (warning-fix fallout only)
- `.ignore/implementation/plan_strict_warning_flags_enforcement.md` (update
  Plan Status to `🟢 Completed` and tick its stage items `[x]` with evidence)
- Do NOT touch `.ignore/todo/*.md` — the orchestrator owns backlog sync.
- Do NOT touch `external/` (vendored code).

## Deliverables and evidence

For each item below, state the evidence or the exact blocker:

1. `nosp_warnings` INTERFACE target exists, MSVC and Clang/GCC branches, and
   every first-party target links it (list the targets you attached).
2. The SYSTEM include audit result (which paths you converted, which were
   already SYSTEM).
3. The policy comment block in `CMakeLists.txt`.
4. The full list of warnings the sweep surfaced and the fix for each
   (file:line + one-line fix description).
5. The `NOSP_WARNINGS_AS_ERRORS` gate works both ON (default, build clean) and
   OFF (escape hatch builds).
6. The fresh `build-warnflags/` build log with the gate ON contains ZERO
   warnings and zero errors for first-party TUs, and `ctest` is fully green
   (paste the test summary counts).

Print a final summary that begins with the line
`AGENT RESULT: agent_warning_flags`.
