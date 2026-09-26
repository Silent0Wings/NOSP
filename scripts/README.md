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

---

## 🛠️ Interactive Controls (in `nosp_app.exe`)
- **[TAB]**: Cycle active spatial backend (`Brute Force`, `Uniform Grid`, `Octree`, `BVH`, `NOSP Model 1`, `NOSP Model 2`)
- **[H]**: Toggle 2D live telemetry HUD
- **[G]**: Toggle 3D wireframe bounding boxes and split plane gizmos
- **Mouse Left-Click + Drag**: Orbit 3D camera
- **Mouse Scroll Wheel**: Zoom in/out
