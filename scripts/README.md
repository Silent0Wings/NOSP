# NOSP Engine Helper Scripts (`scripts/`)

This directory provides utility scripts for building, executing, and benchmarking the NOSP Raylib & C++20 engine. Both PowerShell (`.ps1`) and Windows Command Prompt / Explorer Batch (`.bat`) scripts are provided for every workflow.

---

## 🚀 Quick Reference

| Script | Purpose | Usage (PowerShell / Batch) |
|---|---|---|
| **`run_app`** | Automatically builds (if needed) and launches the interactive Raylib 3D application | `.\scripts\run_app.ps1` or double-click `run_app.bat` |
| **`build`** | Compiles C++20 targets via CMake and Ninja | `.\scripts\build.ps1 -BuildType Release` or `scripts\build.bat` |
| **`clean`** | Cleans build directory and temporary cache artifacts | `.\scripts\clean.ps1` or `scripts\clean.bat` |
| **`setup_dependencies`** | Verifies toolchain and fetches C++20 spatial libraries (`Octree`, `sparse_spatial_hash`, `bvh`) | `.\scripts\setup_dependencies.ps1` or `scripts\setup_dependencies.bat` |
| **`run_benchmarks`** | Builds and runs headless Google Benchmark microbenchmarks, exporting JSON metrics | `.\scripts\run_benchmarks.ps1` or `scripts\run_benchmarks.bat` |
| **`nosp_pipeline`** | The research pipeline end to end: 10 hash-chained stages (see below), resume by fingerprint, manifest per run | `.\scripts\nosp_pipeline.ps1 -Views 32 -Rays 16` or `scripts\nosp_pipeline.bat` |
| **`train_models`** | DEPRECATED: forwards to `nosp_pipeline -Stages train,export -RunDir <run> -Resume`; exits non-zero without a run directory (it used to print "finished" and exit 0) | `.\scripts\train_models.ps1 -RunDir <run>` |

**Review viewer:** `scripts\viewer.bat` serves a local page (127.0.0.1:8130). It runs and shows every step-player example (verify invariants, snapshot) and every playground idea (verdict, gate, plots, reports), and records keep / omit decisions in `tools/viewer/decisions.json` (see `tools/viewer/README.md`).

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

| Purpose | Command |
|---|---|
| **Correctness suite** (load-independent, the default for CI and agents) | `ctest --test-dir build -C Release -j 8 -LE perf --output-on-failure` |
| **Wall-clock budgets** (serial, on a quiet machine) | `ctest --test-dir build -C Release -L perf --output-on-failure` |
| **Headless suite** (CI job A: no window, no timing budget, no end-to-end pipeline) | `ctest --test-dir build -C Release -j 8 -LE "gui\|perf\|pipeline_e2e" --output-on-failure` |
| **Windowed tests only** (needs a desktop session with OpenGL 3.3) | `ctest --test-dir build -C Release -L gui --output-on-failure` |

`gui` marks every test that opens a raylib window: each example's `smoke_` / `hud_scale_` test (from `nosp_add_example`), the neural-index demo's bench tests, the replay / split-gallery / collection-viewer smokes, `split_gallery_export` and `font_calibration`. The list came from the sources and was checked against a run log. `verify_*` (`--verify` never opens a window), the `*_model` unit tests and `smoke_nosp_tinybvh_demo` (its `--smoke` skips `InitWindow`) are headless. `ctest -L gui` also runs the two collection-viewer fixture tests, because the gui smokes require their fixtures.

Wall-clock budgets are never asserted in the correctness suite. Each budget lives behind `--perf` in its test executable, registered as `<name>_perf` with `LABELS perf` and `RUN_SERIAL`. The budget formula is in `tests/PerfHarness.hpp`, and the `no_wallclock_budget_lint` test refuses new timing assertions outside `--perf`.

---

## 🛠️ Interactive Controls (in `nosp_app.exe`)
- **[TAB]**: Cycle active spatial backend (`Brute Force`, `Uniform Grid`, `Octree`, `BVH`, `NOSP Model 1`, `NOSP Model 2`)
- **[H]**: Toggle 2D live telemetry HUD
- **[G]**: Toggle 3D wireframe bounding boxes and split plane gizmos
- **Mouse Left-Click + Drag**: Orbit 3D camera
- **Mouse Scroll Wheel**: Zoom in/out
