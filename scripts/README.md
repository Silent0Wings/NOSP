# NOSP Engine Helper Scripts (`scripts/`)

This directory provides utility scripts for building, executing, and benchmarking the NOSP Raylib & C++20 engine. Both PowerShell (`.ps1`) and Windows Command Prompt / Explorer Batch (`.bat`) scripts are provided for every workflow.

The scripts are grouped by job into one subfolder per domain. The `scripts/` root keeps a thin wrapper under each original name, so every documented path (`.\scripts\build.ps1`, `scripts\run_app.bat`, the examples in the root `README.md`) keeps working.

---

## Directory Index

Paths below are the real locations. The **Root wrapper** column is the old path, which still works.

### `build/`: build lifecycle

| Script | Purpose | Usage (real path) | Root wrapper |
|---|---|---|---|
| **`build`** (`build.ps1`, `build.bat`) | Compiles C++20 targets via CMake and Ninja | `.\scripts\build\build.ps1 -BuildType Release` or `scripts\build\build.bat` | `scripts\build.ps1`, `scripts\build.bat` |
| **`clean`** (`clean.ps1`, `clean.bat`) | Cleans build directory and temporary cache artifacts | `.\scripts\build\clean.ps1` or `scripts\build\clean.bat` | `scripts\clean.ps1`, `scripts\clean.bat` |

### `setup/`: environment

| Script | Purpose | Usage (real path) | Root wrapper |
|---|---|---|---|
| **`setup_dependencies`** (`setup_dependencies.ps1`, `setup_dependencies.bat`) | Verifies toolchain and fetches C++20 spatial libraries (`Octree`, `sparse_spatial_hash`, `bvh`, `Indexicon-Spatial-Library-main`, `tinybvh`) at pinned commits; raylib is not fetched here (CMake FetchContent gets it, see `external/dependency.md`) | `.\scripts\setup\setup_dependencies.ps1` or `scripts\setup\setup_dependencies.bat` | `scripts\setup_dependencies.ps1`, `scripts\setup_dependencies.bat` |

### `run/`: execution

| Script | Purpose | Usage (real path) | Root wrapper |
|---|---|---|---|
| **`run_app`** (`run_app.ps1`, `run_app.bat`) | Automatically builds (if needed) and launches the interactive Raylib 3D application | `.\scripts\run\run_app.ps1` or double-click `scripts\run\run_app.bat` | `scripts\run_app.ps1`, `scripts\run_app.bat` |
| **`run_benchmarks`** (`run_benchmarks.ps1`, `run_benchmarks.bat`) | Builds and runs headless Google Benchmark microbenchmarks, exporting JSON metrics | `.\scripts\run\run_benchmarks.ps1` or `scripts\run\run_benchmarks.bat` | `scripts\run_benchmarks.ps1`, `scripts\run_benchmarks.bat` |

`run/run_cross_gpu.ps1` (no `.bat`, no root wrapper) is the cross-GPU transfer benchmark runner. It repeats the `nosp_neural_index_demo` bench on this machine, writes `.ignore/benchmark_results/cross_gpu/<Machine>.md`, opens a window for every run and refuses to start without `-Approved`. It does not build. Usage: `.\scripts\run\run_cross_gpu.ps1 -Machine <id> -Approved` (see its header for `-ExpectGpu`).

### `dashboard/`: demonstrator dashboard

| Script / file | Purpose | Usage (real path) | Root wrapper |
|---|---|---|---|
| **`dashboard`** (`dashboard.ps1`, `dashboard.bat`) | One-press launcher: starts `dashboard_server.ps1` | `.\scripts\dashboard\dashboard.ps1` or `scripts\dashboard\dashboard.bat` | `scripts\dashboard.ps1`, `scripts\dashboard.bat` |
| **`dasjboard`** (`dasjboard.ps1`, `dasjboard.bat`) | Same launcher as `dashboard.*` under a typo'd name, kept as moved | `.\scripts\dashboard\dasjboard.ps1` or `scripts\dashboard\dasjboard.bat` | `scripts\dasjboard.ps1`, `scripts\dasjboard.bat` |
| **`dashboard_server`** (`dashboard_server.ps1`) | Local server: serves `dashboard.html` at `/`, the examples manifest at `/manifest`, and launches examples on `POST /launch` | `.\scripts\dashboard\dashboard_server.ps1 -Port 8231 -NoBrowser` | `scripts\dashboard_server.ps1` |
| `dashboard.html` | The page the server serves; cards and counts come from the manifest, not from literals | Served by `dashboard_server.ps1` (open `http://127.0.0.1:8123/`) | `scripts\dashboard.html` (redirect page) |
| `dashboard.hta` | Legacy HTA: opens `dashboard.html` directly. It does not start the server, so use `dashboard.bat` for the working dashboard | Double-click `scripts\dashboard\dashboard.hta` | none (not referenced by path) |

### `ml/`: ML training

| Script | Purpose | Usage (real path) | Root wrapper |
|---|---|---|---|
| **`train_models`** (`train_models.ps1`, `train_models.bat`) | DEPRECATED: forwards to `nosp_pipeline -Stages train,export -RunDir <run> -Resume`; exits non-zero without a run directory (it used to print "finished" and exit 0) | `.\scripts\ml\train_models.ps1 -RunDir <run>` | `scripts\train_models.ps1`, `scripts\train_models.bat` |
| `verify_pose_import.py` | Reads C++-exported pose files back in Python and checks numeric divergence (< 1e-6) for binary, CSV and JSON round-trips | `python scripts\ml\verify_pose_import.py` | `scripts\verify_pose_import.py` (shim) |

### Kept at the `scripts/` root

These scripts stay at the root. They are not in a domain folder, and two are referenced by path from elsewhere in the repo.

| Script | Purpose | Usage | Why it stays |
|---|---|---|---|
| **`nosp_pipeline`** (`nosp_pipeline.ps1`, `nosp_pipeline.bat`) | The research pipeline end to end: 10 hash-chained stages (see below), resume by fingerprint, manifest per run | `.\scripts\nosp_pipeline.ps1 -Views 32 -Rays 16` or `scripts\nosp_pipeline.bat` | Entry point of the pipeline; documented at root |
| **`run_tests`** (`run_tests.ps1`, `run_tests.bat`) | Runs CTest by suite (`correctness`, `headless`, `perf`, `gui`, `all`); finds ctest on PATH or in the VS-bundled CMake and loads vcvars64 for an MSVC tree | `.\scripts\run_tests.ps1 -Suite correctness` or `scripts\run_tests.bat -Suite headless` | Documented at root |
| `viewer.bat` | Review viewer on 127.0.0.1:8130 (see the Review viewer section below) | `scripts\viewer.bat` | Documented at root |
| `play_sound.bat` | Plays one of 10 standard Windows system sounds, selected by parameter (1-10) | `scripts\play_sound.bat 3` | Referenced by path from `.agents/plan_prompt.md` |
| `generate_test_meshes.py` | Deterministic generator for the contrasting test meshes in `assets/models/` | `python scripts/generate_test_meshes.py` | Referenced by path from the `mesh-asset-pipeline` tracker record |
| `fetch_dragon.py` | Fetches the Stanford Dragon and writes it as OBJ meshes under `external/3d/` | `python scripts/fetch_dragon.py [--levels 3 4] [--tarball PATH]` | Python tool, run from anywhere |
| `cross_mesh_model.py` | Cross-mesh conditioning model and evaluator (neural spatial partition predictor) | `python scripts/cross_mesh_model.py` | Python module and tool |
| `geometry_descriptors.py` | Invariant geometry descriptor extractor: 8-dimensional normalized feature vector per mesh | Imported as a module, or run directly | Python module |
| `README.md` | This index | | |

### Root wrappers

Each wrapper is a few lines that forward every argument to the real script, so the old paths in the table above keep working.

| Wrapper at `scripts\` | Forwards to |
|---|---|
| `build.ps1`, `build.bat` | `build\build.ps1`, `build\build.bat` |
| `clean.ps1`, `clean.bat` | `build\clean.ps1`, `build\clean.bat` |
| `setup_dependencies.ps1`, `setup_dependencies.bat` | `setup\setup_dependencies.ps1`, `setup\setup_dependencies.bat` |
| `run_app.ps1`, `run_app.bat` | `run\run_app.ps1`, `run\run_app.bat` |
| `run_benchmarks.ps1`, `run_benchmarks.bat` | `run\run_benchmarks.ps1`, `run\run_benchmarks.bat` |
| `dashboard.ps1`, `dashboard.bat` | `dashboard\dashboard.ps1`, `dashboard\dashboard.bat` |
| `dasjboard.ps1`, `dasjboard.bat` | `dashboard\dasjboard.ps1`, `dashboard\dasjboard.bat` |
| `dashboard_server.ps1` | `dashboard\dashboard_server.ps1` |
| `train_models.ps1`, `train_models.bat` | `ml\train_models.ps1`, `ml\train_models.bat` |
| `dashboard.html` | Redirect page to `dashboard\dashboard.html` |
| `verify_pose_import.py` | Shim that runs `ml\verify_pose_import.py` with `runpy` |

Wrapper rules:

- `.bat` wrappers use `call "%~dp0<folder>\<name>.bat" %*` and return the real script's exit code.
- `.ps1` wrappers use `& "$PSScriptRoot\<folder>\<name>.ps1" @args` and return `$LASTEXITCODE`. Parameters and switches with plain values work through them (`-BuildType Debug`, `-NoBenchmarks`, `-Port 8231`).
- A switch with an explicit value, such as `-CheckOnnxRuntime:$false`, does **not** survive `@args` forwarding (the value is dropped). Call the real path for that form: `.\scripts\setup\setup_dependencies.ps1 -CheckOnnxRuntime:$false`.
- The `dashboard.hta` launcher has no root wrapper, because nothing references it by path. Double-click `scripts\dashboard\dashboard.hta` to use it.

---

## Quick Reference (commands)

| Task | Command |
|---|---|
| Build | `.\scripts\build.ps1 -BuildType Release` or `scripts\build.bat` |
| Clean | `.\scripts\clean.ps1` or `scripts\clean.bat` |
| Set up dependencies | `.\scripts\setup_dependencies.ps1` or `scripts\setup_dependencies.bat` |
| Run the app | `.\scripts\run_app.ps1` or double-click `scripts\run_app.bat` |
| Run benchmarks | `.\scripts\run_benchmarks.ps1` or `scripts\run_benchmarks.bat` |
| Research pipeline | `.\scripts\nosp_pipeline.ps1 -Views 32 -Rays 16` or `scripts\nosp_pipeline.bat` |
| Deprecated training | `.\scripts\train_models.ps1 -RunDir <run>` |
| Run tests | `.\scripts\run_tests.ps1 -Suite correctness` or `scripts\run_tests.bat -Suite headless` |
| Dashboard | `.\scripts\dashboard.ps1` or `scripts\dashboard.bat` |

**Review viewer:** `scripts\viewer.bat` serves a local page (127.0.0.1:8130). It runs and shows every step-player example (verify invariants, snapshot) and every playground idea (verdict, gate, plots, reports), and records keep / omit decisions in `tools/viewer/decisions.json` (see `tools/viewer/README.md`).

**Bound demo run (E09 `nosp_ex_training_replay`):** E09 needs a bound run to show its curve, held-out radar and green provenance badge. Regenerate the demo run reproducibly from the existing dataset (no collection, 24 epochs, 474/500 held-out correct on the last regeneration; the original run had 473/500):

```
tools\training\.venv\Scripts\python.exe tools/training/make_bound_run_fixture.py --dataset .ignore/benchmark_results/m1_dataset_5000.nospds --no-datagen --epochs 24 --out build/fixtures/e09_demo
```

Then launch E09 with `--run-dir build/fixtures/e09_demo/bound_run`, for example `nosp_ex_training_replay --run-dir build/fixtures/e09_demo/bound_run`. The original E09 demo run `.ignore/training_runs/model1_generalizer_20261018-004539` is not in the repo (its settings are recorded above, but its script is not checked in). Without `--run-dir`, E09 opens the unbound default run, which shows a red provenance banner. `--rays 64` (the fixture's default since 2026-10-28) applies only when collecting: `--no-datagen` mode ignores `--rays`. The CTest fixture `e09_bound_run_fixture` writes the same kind of run to `build/fixtures/e09/bound_run`, which is what `VERIFY_ARGS` passes to E09's verify test.

### Research pipeline (`nosp_pipeline`)

`scripts\nosp_pipeline.ps1` wraps `tools/pipeline/run.py`. Each run writes `.ignore/pipeline_runs/<UTC stamp>/` (or `-RunDir`) with `pipeline_manifest.json`. For every stage the manifest records the fully expanded command lines, start and end times, exit codes, the sha256 of every input artifact, every output and every tool invoked (including `tools/pipeline/*.py` and every `tools/training` module), plus the fingerprint, status, verdict and the reason for any re-run.

| # | Stage | Runs | Produces | Gate / check |
|---|---|---|---|---|
| 1 | `verify-mesh` | `nosp_datagen --check-mesh` | `mesh.json` | mesh sha256 == `kBunnyAssetSha256` |
| 2 | `orbit` | `nosp_datagen --dump-poses` | `poses.csv` | pose count == views x shells; mesh sha == stage 1 |
| 3 | `collect` | `nosp_datagen --out` | `dataset.nospds` (+ provenance, `.nospfam`) | provenance mesh sha == stage 1; camera positions == `poses.csv`, bit for bit |
| 4 | `audit-headroom` | `nosp_headroom_audit` | `audit.md/.csv` | NOTHING TO LEARN stops before `train` (exit 4) unless `-ForceTrain` (override recorded) |
| 5 | `compare-families` | `nosp_family_compare --mesh` | `families.md` | skipped with a recorded reason when no `-Families`; a guard violation is an error |
| 6 | `train` | `model1_generalizer.py` (interleaved + cap_holdout) | run dirs | each run manifest's dataset sha == stage 3 |
| 7 | `export` | `train_model1.py` | `model1.onnx`, `model1.pt` | ONNX `nosp.dataset_sha256` == stage 3 |
| 8 | `predict` | `export_predictions.py` | `predictions/m2_predictions_<split>.csv` | header train / eval shas == stage 3 |
| 9 | `eval` | `nosp_eval` per split | `m2_gate_<split>.md` | gate FAIL is recorded data (pipeline exit 4), fingerprint mismatch is an error |
| 10 | `runtime-replay` | `nosp_runtime_replay` | `replay.md`, `replay_<path>.csv` | static path: no inference after frame 0 |

`-Resume` (same `-RunDir`) skips a stage only when its fingerprint and every recorded output hash are unchanged. Exit codes: `0` PASS, `4` gate FAIL, `3` INCOMPLETE (a selected stage's upstream stage has no record), `1` ERROR (tool failure, broken fingerprint chain, changed artifact), `2` environment. `-Visual runtime-replay` plays this run's replay in a window (`nosp_runtime_replay --visual`; `--visual-smoke N` closes it after N frames). `-Visual orbit` / `-Visual collect` open `nosp_collection_viewer` on the run's dataset, and `-Visual compare-families` opens `nosp_split_gallery` on it. Tests: CTest `pipeline_orchestrator` (`tools/pipeline/tests/test_orchestrator.py`).

### Running the tests

`scripts\run_tests.ps1` runs these suites with the table's filters: `-Suite correctness|headless|perf|gui|all` (default `correctness`), `-BuildDir` (default `build`), `-Config` (default `Release`), `-Jobs` (default 8; `perf` and `gui` always run serially, and `all` runs non-gui, non-perf tests in parallel first), optional `-Label` / `-Regex` filters. It exits with ctest's exit code (2 for a setup error before ctest runs, such as a missing build cache or ctest). `--no-tests=error` makes an empty selection fail. `scripts\run_tests.bat` takes the same arguments.

| Purpose | Command |
|---|---|
| **Correctness suite** (load-independent, the default for CI and agents) | `ctest --test-dir build -C Release -j 8 -LE perf --output-on-failure` |
| **Wall-clock budgets** (serial, on a quiet machine) | `ctest --test-dir build -C Release -L perf --output-on-failure` |
| **Headless suite** (CI job A: no window, no timing budget, no end-to-end pipeline) | `ctest --test-dir build -C Release -j 8 -LE "gui\|perf\|pipeline" --output-on-failure` (the end-to-end pipeline test is labelled `pipeline`) |
| **Windowed tests only** (needs a desktop session with OpenGL 3.3) | `ctest --test-dir build -C Release -L gui --output-on-failure` |

`gui` marks every test that opens a raylib window: each example's `smoke_` / `hud_scale_` test (from `nosp_add_example`), the neural-index demo's bench tests, the replay / split-gallery / collection-viewer smokes, `split_gallery_export` and `font_calibration`. The list came from the sources and was checked against a run log. `verify_*` (`--verify` never opens a window), the `*_model` unit tests and `smoke_nosp_tinybvh_demo` (its `--smoke` skips `InitWindow`) are headless. `ctest -L gui` also runs the two collection-viewer fixture tests, because the gui smokes require their fixtures.

Wall-clock budgets are never asserted in the correctness suite. Each budget lives behind `--perf` in its test executable, registered as `<name>_perf` with `LABELS perf` and `RUN_SERIAL`. The budget formula is in `tests/PerfHarness.hpp`, and the `no_wallclock_budget_lint` test refuses new timing assertions outside `--perf`.

---

## Interactive Controls (in `nosp_app.exe`)
- **[TAB]**: Cycle active spatial backend (`Brute Force`, `Uniform Grid`, `Octree`, `BVH`, `NOSP Model 1`, `NOSP Model 2`)
- **[H]**: Toggle 2D live telemetry HUD
- **[G]**: Toggle 3D wireframe bounding boxes and split plane gizmos
- **Mouse Left-Click + Drag**: Orbit 3D camera
- **Mouse Scroll Wheel**: Zoom in/out
