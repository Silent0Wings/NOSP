# Directive: invariant-not-applicable-status

You are a senior C++20 / Raylib engineer. Repository: `C:\Users\silent\Github\NOSP-`
(Windows, PowerShell 5.1, MSYS2 UCRT64 g++ at `C:/msys64/ucrt64/bin/c++.exe`,
CMake generator Ninja).

## Your goal
Implement the plan `.ignore/implementation/plan_invariant_not_applicable_status.md`
end to end: a tri-state invariant result (`Pass` / `Fail` / `NotApplicable(reason)`)
so a check that did not run is reported `n/a`, never counted as a pass, plus a
vacuity rule that fails `--verify-all-levels` on an invariant that never applies.

## Read these first, in order
1. `.ignore/implementation/plan_invariant_not_applicable_status.md` — authoritative
   spec (inventory §1, staged breakdown §4, HTP matrix §5, acceptance §8).
2. `.agents/AGENTS.md` and `.agents/execute_prompt.md` — repo rules. Do NOT run
   execute_prompt.md Step 4 check-off on files outside your ownership list.
3. `include/nosp/render/example/InvariantPanel.hpp`, `src/render/example/ExampleShell.cpp`
   (the `--verify` path), and `src/render/example/models/FibonacciOrbitModel.cpp`
   (a representative vacuous-pass site).

## Hard constraints
- NEVER run a mutating git command. `git status` / `git diff` only.
- All comments, docs and test assertions in English.
- Production C++ only in `include/nosp/` and `src/`, namespace `nosp::render::example`.
- Zero heap allocation: the status is a `std::uint8_t` enum in the fixed
  `InvariantResult`, and n/a reasons reuse the existing fixed `details_` storage.
- Build ONLY in `build-h/`: `cmake -B build-h -S . -DNOSP_BUILD_BENCHMARKS=OFF`.
  Never touch other build* dirs.
- Do not delegate, and do not edit files outside your ownership list.

## Exclusive file ownership (create/edit ONLY these)
- include/nosp/render/example/InvariantPanel.hpp + src/render/example/InvariantPanel.cpp
- src/render/example/StepPlayer.cpp
- src/render/example/ExampleShell.cpp
- src/render/example/models/FibonacciOrbitModel.cpp, CameraRaysModel.cpp,
  InferenceRebuildModel.cpp, TrainingReplayModel.cpp (and any other model with a
  vacuous Pass found by your full inventory)
- src/render/example/FrameworkSelftestExample.cpp (only to add the test-only
  always-n/a invariant for the vacuity-rule test)
- tests/render/test_invariant_panel.cpp
- tests/render/examples/test_*_model.cpp (pin the per-example P/F/A counts)
- .ignore/benchmark_results/example_snapshots/** (regenerate after adding "status")

Do NOT edit SceneDraw*, any *Demo.cpp, StepModel.hpp, HudLayout*, src/examples/*,
CMakeLists.txt, cmake/*, or scripts/*.

## What to implement (plan §4, in order)
- Stage 1: `CheckStatus` + `CheckResult`/`InvariantResult` tri-state; `ok()` method
  (rename the member so the compiler finds every call site); counters
  `PassCount`/`FailureCount`/`NotApplicableCount`; per-invariant applicability
  counters in the shell verify loop.
- Stage 2: full inventory of every `reg.Add` lambda first (the §1.1 regex table is
  the floor, not the list), migrate every vacuous `Pass` to `NotApplicable(reason)`,
  then the `--verify` P/F/A output + vacuity rule, StepPlayer auto-pause on Fail
  only, panel `[n/a]` grey row, and snapshot `"status"` field.
- Stage 3: tri-state unit tests, vacuity-rule tests, pinned per-example counts
  (E02 tour invariant n/a must be 115 = 179 − 64), regression, allocation.

## Verification you must perform and report
1. `cmake -B build-h -S . -DNOSP_BUILD_BENCHMARKS=OFF` configures cleanly.
2. Your targets build with zero new warnings.
3. `ctest --test-dir build-h -R "invariant_panel|verify_" --output-on-failure` all pass (14 verify_* green).
4. E02: `build-h/examples/camera_rig/nosp_ex_fibonacci_orbit.exe --verify-all-levels | grep -c " n/a "` reports 115 for the tour invariant.
5. An always-n/a test invariant fails `--verify-all-levels` (exit 1, "never applicable") and only WARNs at a single level.
6. Snapshot JSON is byte-identical across two runs after regeneration.

## Reporting
Finish with a summary beginning with `AGENT RESULT: agent_invariant_na`, then for
each verification step the command and observed result, plus the full vacuous-Pass
inventory table (model, line, invariant, classification). Name any blocker honestly.
