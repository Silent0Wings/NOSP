# Implementation Plan: Minimal CI workflow (benchmarks-OFF on every push, benchmarks-ON on schedule)

**Feature Name:** `ci-workflow-minimal`
**Plan Status:** 🟡 Planned
**Opened:** 2026-10-10 from the open finding `no-ci-workflow` (2026-10-06): the repo has no `.github/workflows/`, so every defect found by `benchmark-build-path-verification` reached the tree.
**Target Files:**
- `.github/workflows/build.yml` (new: configure + build + headless CTest, benchmarks OFF)
- `.github/workflows/benchmarks.yml` (new: scheduled / label-triggered, benchmarks ON, build + short headless run)
- `CMakeLists.txt`: a `gui` CTest label on every test that opens a window (demo smoke/shot tests), so CI can exclude them with `-LE gui` instead of a hand-maintained list
- `scripts/README.md` (how to reproduce the CI invocation locally)

**Architectural References:** `.agents/AGENTS.md` §7 (canonical build via `cmake --preset release`; GCC MSYS2 UCRT64 is the verified toolchain); `.ignore/todo/todo.md` `warnings-as-errors-gate` (MSVC `/W4` branch unverified; GCC is the proven path).

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-10)
- No `.github/` directory exists. Verification of build paths is done by hand and recorded in the backlog.
- The benchmarks-ON path had four latent compile errors for weeks because nothing exercised it.
- Several CTests open a Raylib window (`neural_index_demo_bench_smoke`, `neural_index_demo_bench_shot_parity`, the demo `smoke_*` tests, `verify_*` examples that render), which a headless runner cannot run; today they are indistinguishable by label from the headless suites (labels present: `bench`, `smoke`, `lint`, `verify`; no `gui`).

### 1.2 Scope
1. **Job A (every push / PR):** Windows runner, MSYS2 UCRT64 GCC (the toolchain the repo verifies against), `cmake --preset release -DNOSP_BUILD_BENCHMARKS=OFF`, build `nosp_app` + all test targets, run `ctest -LE "gui|perf|pipeline_e2e"` with `--output-on-failure` and a global timeout.
2. **Job B (nightly schedule + `benchmarks` label):** same toolchain, `-DNOSP_BUILD_BENCHMARKS=ON`, build `nosp_benchmark`, run `--benchmark_list_tests` and a `--benchmark_min_time=0.05s` headless pass; upload the JSON as an artifact. Numbers are **not** gated (shared runners are noisy); only exit codes are.
3. **Label the GUI tests** so exclusion is mechanical and documented.

### 1.3 Non-Goals
- Performance regression gating in CI (runner noise; the `perf` label is owned by `perf-budget-tests-serial`).
- MSVC jobs (the `/W4` branch is unverified locally; adding it blind would produce red for reasons unrelated to the code).
- Running `pipeline_e2e` in CI (needs the venv + minutes of training; owned by `pipeline-e2e-acceptance-suite`).

## 2. Golden Rules
1. **CI runs what the backlog claims is verified, with the same toolchain.** No new compiler is introduced by CI.
2. **Exclusion is by label, never by name list.** Every excluded test carries a label with a one-line reason in `CMakeLists.txt`.
3. **No numbers are gated on shared runners.** Benchmarks must build and run; their timings are artifacts.
4. **A red job must name the failing test or compile error in the summary**, so a reviewer never has to open raw logs for the headline.

## 3. Baseline State (verified 2026-10-10)
- Presets: `release`, `debug`, `tracy`, `warnings-noerror` (`CMakePresets.json`); `base` sets `NOSP_BUILD_BENCHMARKS=ON`.
- ONNX Runtime is optional (`NOSP_HAVE_ONNXRUNTIME`); CI job A runs without it first, so the ORT-dependent tests must either be labelled `onnx` or skip cleanly when ORT is absent (verify which by configuring without ORT and running `ctest -N`).
- The bunny asset `external/3d/bunny.obj.txt` is required by most spatial tests; confirm it is tracked by git (`git ls-files external/3d/bunny.obj.txt`) before relying on it in CI.
- Python lint tests (`examples_manifest_lint`, `playground_rule9_lint`, ...) need `Python3`; the runner must install it.

## 4. Staged Implementation Breakdown

### Stage 1: Labels and local reproduction
- **Stage 1, Item 1:** add `LABELS gui` to every CTest that calls into a windowed executable (grep `add_test` targets that link raylib windowing and call `InitWindow`; cross-check by running the full suite once with no display: `ctest -N` + a dry run on a session with `DISPLAY` unset is not applicable on Windows, so the list is built from the `InitWindow` grep and verified by Stage 3, Item 1).
- **Stage 1, Item 2:** a documented local command that reproduces job A exactly (`scripts/README.md`): `cmake --preset release -DNOSP_BUILD_BENCHMARKS=OFF && cmake --build build && ctest --test-dir build -C Release -LE "gui|perf|pipeline_e2e" --output-on-failure`.

### Stage 2: Workflows
- **Stage 2, Item 1:** `build.yml`: `windows-latest`, `msys2/setup-msys2` with `ucrt64` and the packages the repo's `scripts/setup_dependencies.*` install (mirror that list; do not invent one), `actions/setup-python`, then the Stage 1, Item 2 command. Cache `build/_deps` and the MSYS2 package cache. Timeout 45 min.
- **Stage 2, Item 2:** `benchmarks.yml`: `schedule: cron nightly` + `pull_request: types [labeled]` filtered on label `benchmarks`; ON configure in `build-variants/ci-bench` (the repo's build-tree rule), build `nosp_benchmark`, run the short pass with `--benchmark_out=bench.json`, upload the artifact. Timeout 60 min.
- **Stage 2, Item 3:** both jobs print a one-line summary to `$GITHUB_STEP_SUMMARY`: toolchain versions, test counts (passed/failed/excluded by label), and the failing test names.

### Stage 3: Verification
- **Stage 3, Item 1:** first run on the current `master`: record which tests fail on the runner. Each failure is classified as (a) needs `gui` label (a window), (b) needs an asset or tool the runner lacks (fix the runner setup, not the test), or (c) a real defect (filed as its own backlog entry). No test is excluded for reason (c).
- **Stage 3, Item 2:** negative proof: a branch with a deliberate compile error in `src/benchmark/BenchmarkMain.cpp` makes job B red while job A stays green; a deliberate `int main()` probe in `src/spatial/` makes job A red at configure (the entry-point guard). Record both run URLs in the entry.
- **Stage 3, Item 3:** three consecutive green runs of job A on unchanged `master` (runner-flake check).

## 5. HTP Test Matrix
| Cat | Check | Exact assertion |
|---|---|---|
| G | labels | every test excluded in CI carries `gui`, `perf` or `pipeline_e2e`; `ctest -N -LE "gui|perf|pipeline_e2e"` lists ≥ the count of headless suites recorded in the entry |
| N | job B red | the deliberate benchmark compile error turns job B red and job A stays green |
| N | job A red | the `int main()` probe fails job A at configure with the guard's message |
| D | stability | 3 consecutive green job A runs on an unchanged commit |
| E | summary | each run's step summary lists toolchain, counts and failing names |

## 6. Risks & Mitigations
- **Runner noise on timing tests:** excluded by the `perf` label (owned by `perf-budget-tests-serial`); until that lands, the known wall-clock budgets remain inside correctness tests and may flake on the runner. Record any such flake against that entry rather than relaxing budgets here.
- **MSYS2 package drift:** pin the MSYS2 snapshot via the action's `release` input and record the GCC version in the summary.

## 7. Verification Commands
```
cmake --preset release -DNOSP_BUILD_BENCHMARKS=OFF && cmake --build build && ctest --test-dir build -C Release -LE "gui|perf|pipeline_e2e" --output-on-failure
ctest --test-dir build -C Release -N -L gui
```

## 8. Definite Acceptance Criteria
- Job A is green three times on `master` and red on the two negative probes.
- Job B builds and runs `nosp_benchmark` headlessly on schedule and on label, uploading JSON, gating nothing but exit codes.
- Every CI-excluded test carries a documented label.
