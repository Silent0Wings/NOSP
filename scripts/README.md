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
| **`train_models`** | Runs Python ML pipeline (dataset preprocessing, Model 1 ResMLP, Model 2 LUT, ONNX export) | `.\scripts\train_models.ps1` or `scripts\train_models.bat` |

**Review viewer:** `scriptsiewer.bat` serves a local page (127.0.0.1:8130). It runs and shows every step-player example (verify invariants, snapshot) and every playground idea (verdict, gate, plots, reports), and records keep / omit decisions in `tools/viewer/decisions.json` (see `tools/viewer/README.md`).

### Running the tests

| Purpose | Command |
|---|---|
| **Correctness suite** (load-independent, the default for CI and agents) | `ctest --test-dir build -C Release -j 8 -LE perf --output-on-failure` |
| **Wall-clock budgets** (serial, on a quiet machine) | `ctest --test-dir build -C Release -L perf --output-on-failure` |

Wall-clock budgets are never asserted in the correctness suite. Each budget lives behind `--perf` in its test executable, registered as `<name>_perf` with `LABELS perf` and `RUN_SERIAL`. The budget formula is in `tests/PerfHarness.hpp`, and the `no_wallclock_budget_lint` test refuses new timing assertions outside `--perf`.

---

## 🛠️ Interactive Controls (in `nosp_app.exe`)
- **[TAB]**: Cycle active spatial backend (`Brute Force`, `Uniform Grid`, `Octree`, `BVH`, `NOSP Model 1`, `NOSP Model 2`)
- **[H]**: Toggle 2D live telemetry HUD
- **[G]**: Toggle 3D wireframe bounding boxes and split plane gizmos
- **Mouse Left-Click + Drag**: Orbit 3D camera
- **Mouse Scroll Wheel**: Zoom in/out
