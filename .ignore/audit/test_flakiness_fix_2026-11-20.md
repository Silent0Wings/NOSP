# Test flakiness fix (todo `test-suite-load-flakiness`), 2026-11-20

Owner decision: "Tests only". Only the two test files changed. No engine source, CMake file or build folder was touched. Nothing was built and ctest was not run.

## 1. `tests/spatial/test_split_constrained_builder.cpp` (fault A: wall-clock assertion)

Case: smoke limit, not a real requirement. Evidence:
- The 350 ms value (`kBudgetMs`) times 153 `BuildWithSplit` calls on a synthetic 1500-triangle fixture (seeded, no bunny). The todo's plan audit says it "characterises a fixture, not the target mesh; it must not be quoted as an engine latency".
- The tracker's done-when moves latency to Google Benchmark (`nosp_benchmark` `BM_ForcedSplitSweep153_Bunny`).
- The file already said `budget [informational]` and asserted nothing on time.

State found: the wall-clock check was already removed in the committed file (HEAD). The todo's line 973 reference is stale: that line is now in `TestConfigEdge`. The leftover problems were comments only:

- Before (line 92): `constexpr double kBudgetMs = 350.0;  // tracker done-when: 153 builds budget (relaxed for CI load)`
- After: `... // smoke reference only: printed, never asserted (see TestBudget)`
- Before (section 9 header): "must total < 150 ms" (a second, different and also stale figure).
- After: the header says the time is timed and reported (median of 3 samples), and that only the counted quantities are asserted.
- Added `#include <algorithm>` for `std::sort` used in `TestBudget` (it was only reached through a transitive include).

Counted checks kept, unchanged: `built == kCandidateCount` (153) and `accNodes > 0` (`TestBudget`, around lines 956-957).

Still proves: the 153 candidate builds run and each produces a non-empty tree. The timing line is still printed to the log.

## 2. `tests/spatial/test_batch_data_collector.cpp` (fault B: cwd-relative path)

No wall-clock assertion exists in this file (its only `<chrono>` use is an include). The flaky part is the `nosp_datagen` subprocess (`TestCliSmoke`).

CMake already passes `NOSP_DATAGEN_EXE=$<TARGET_FILE:nosp_datagen>` through `ENVIRONMENT` (CMakeLists.txt, batch_data_collector, around line 3900). So ctest is unaffected by this change.

Before (`TestCliSmoke`, around lines 576-602): a candidate list of cwd-relative names (`nosp_datagen.exe`, `.\nosp_datagen.exe`, `bin/nosp_datagen.exe`, ...) probed with `fs::exists` from the current directory. The env var was used first, but the fallback depended on where the test was started.

After:
1. `NOSP_DATAGEN_EXE` (set by CMake) if non-empty; fail if it does not exist.
2. Otherwise the sibling of the test binary: `g_selfPath` (argv[0], set in `main`, now `int main(int argc, char** argv)`) parent directory plus `nosp_datagen.exe` or `nosp_datagen`.
3. Otherwise the same behaviour as before: fail when `NOSP_DATAGEN_EXPECTED` is defined, skip otherwise. The message no longer prints the cwd.

The local error-code variable is named `exeEc` to avoid shadowing the later `ec` (MSVC `/W4` C4456).

Caveat: if argv[0] is a bare name with no directory, `fs::absolute` resolves it from the cwd. CTest always passes the full path, so this only affects hand runs.

Still proves: the CLI happy path (`--views 4`, schema-valid output, provenance) and the unknown-flag failure. Unchanged.

## Checks done (no build)

- MinGW g++ syntax-only (`-std=c++20 -fsyntax-only -Wall -Wextra -Wshadow`, include paths from `build/compile_commands.json`, `-DNOSP_DATAGEN_EXPECTED=1` for the collector): both files exit 0. No warning points into either test file. Warnings from raylib/raymath headers are pre-existing and not from these files.
- MSVC syntax-only (`/Zs /W4 /WX`, the configured compiler) was NOT run: the shell has no MSVC environment (`INCLUDE` unset), and Git Bash rewrote the flags. To be run at a quiet moment.

## Verification to run later (owner or main session)

1. Build the three targets: `cmake --build build --config Release --target nosp_builder_tests nosp_collector_tests nosp_datagen`
2. Run the two tests alone: `ctest --test-dir build -C Release -R "^(split_constrained_builder|batch_data_collector)$" --output-on-failure`
3. Check the CLI path from another directory: `cd /c && "<repo>/build/bin/nosp_collector_tests.exe"` (datagen must sit beside it in `build/bin`). The `cli-smoke` line must show `exit=0` and not skip.
4. Run the full suite in parallel once: `ctest --test-dir build -C Release -LE perf -j8`

## Todo text for the main session

`test-suite-load-flakiness`: the budget assertion was already report-only in HEAD; comments corrected and `<algorithm>` added (split builder). The batch collector CLI probe no longer uses cwd-relative names (argv[0] sibling fallback; CMake env var unchanged). Compile and ctest pending the owner's word.

## 3. Follow-up: `test_batch_data_collector.cpp` data paths independent of the current directory

Problem: run from a folder other than the repository root, the test reported `Checks: 258, Failures: 31` (bunny not found). `nosp::render::ResolveBunnyAssetPath` / `LoadBunnyMesh` / `ResolveAssetPath` walk up from the current directory when no start directory is given.

Fix (test file only): new `RepoRootDir()` derives the repository root from `__FILE__` (three levels up), accepted only if the bunny resolves from it; otherwise empty, which keeps the old walk-up from the current directory. It is passed as the start directory to every resolver call (4 sites). `shellCmd` in `TestCliSmoke` now prefixes `cd /d <root> &&`, so `nosp_datagen` (which also walks up from its cwd) finds its default mesh. No assertion changed. CMake untouched.

Verified: build exit 0; ctest `batch_data_collector` passed (55.06 s); from `/c` with `NOSP_DATAGEN_EXE` set: `Checks: 370, Failures: 0`.
