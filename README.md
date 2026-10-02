# Neural Optimal Spatial Partitioning (NOSP)

> **High-Performance C++20 & Raylib Spatial Partitioning Engine Guided by Neural Inference**

---

## 1. Overview & Core Concept

Traditional spatial partitioning techniques (such as Bounding Volume Hierarchies (BVH), k-d Trees, Octrees, and Uniform Grids) partition 3D geometry using static geometric heuristics (e.g., Surface Area Heuristic (SAH), spatial median, or bounding box midpoints). While effective for generic scenes, static partitions are **view-agnostic**: a partition that is optimal for a front-facing camera can be severely suboptimal for a top-down or profile camera view.

**NOSP (Neural Optimal Spatial Partitioning)** introduces a data-driven, view-dependent spatial partitioning pipeline built on a lightweight, high-performance C++20 engine powered by **Raylib** for rendering and **Microsoft ONNX Runtime C++** for real-time neural inference:
1. **Multi-View Profiling:** Discretizes the viewing sphere around a 3D target using an orbital Raylib camera rig with Fibonacci lattice sampling and electrostatic repulsion relaxation.
2. **Ground Truth Slicing:** Evaluates and selects the optimal spatial split ($slice_i$) for each camera viewpoint based on measured view metrics (traversal depth, occlusion, overdraw, and ray intersections).
3. **Neural Parameter Prediction:** Trains lightweight neural models (Fourier-encoded ResMLP for continuous generalization and high-capacity LUTs for discrete orbits) to predict optimal partition split planes $(\mathbf{n}, d, p_{\text{split}})$ in $< 0.1\text{ ms}$.
4. **Deterministic C++ Construction:** Feeds predicted parameters into deterministic C++ partition builders (Indexicon, OrthoTree, BVH, and BSP builders) ensuring strict mathematical validity, conservative bounds, and bounded memory limits.
5. **Headless & Telemetry Benchmarking:** Systematically benchmarks neural-driven partitioning against classical static partitioners (Brute Force oracle, Uniform Grid, Octree, BVH, PCA-oriented trees).

---

## 2. Directory Architecture

```
NOSP-/
├── include/nosp/            # C++20 Public API Headers
│   ├── camera/              # Orbit rig, viewpoint sampler, pose serializer
│   ├── spatial/             # SpatialIndex, MeshSplitter, SliceEvaluator, adapters
│   ├── neural/              # OnnxRuntimeBridge, PoseTensorEncoder, Controller
│   ├── render/              # InstancedRenderer, GizmoVisualizer, TelemetryOverlayHud
│   └── benchmark/           # ComparisonHarness, MetricsCollector, ReportExporter
├── src/                     # C++20 Implementation Files
│   ├── main.cpp             # Interactive Raylib application entry point
│   ├── camera/
│   ├── spatial/
│   ├── neural/
│   ├── render/
│   └── benchmark/
├── tools/training/          # Python 3 / PyTorch Offline ML Training & ONNX Export
├── external/                # Third-Party Dependencies (Ignored by Git)
│   ├── raylib/              # Raylib 5.5 source tree
│   ├── onnxruntime/         # Microsoft ONNX Runtime C++ v1.30.0 x64 package
│   ├── Indexicon-.../       # Indexicon single-file spatial templates
│   ├── Octree/              # attcs/Octree (OrthoTree)
│   ├── bvh/                 # madmann91/bvh header-only library
│   ├── sparse_spatial_hash/ # queelius/sparse_spatial_hash
│   └── 3d/bunny.obj.txt     # Stanford Bunny target mesh (.txt because *.obj is git-ignored)
├── scripts/                 # Convenience Build, Run, Setup & Benchmark Scripts
├── .ignore/                 # System Architecture, Task Backlogs & Staged Plans
│   ├── design_intent.md     # Author's intent (model/view figure) & precedence rules
│   ├── Model view/          # Panel-by-panel figure descriptions (authoritative intent)
│   ├── architectural_solution.md
│   ├── todo/                # Sub-task backlogs (camera, spatial, models, render, benchmark)
│   ├── implementation/      # 23 Staged implementation plans
│   ├── Model architecture/  # Neural network formulations & C++ training pipeline
│   ├── Camera sampling/     # Spherical Fibonacci sampling & 2D map projections
│   ├── Spatial partitioning/# Parametric trees, orientation control & Indexicon
│   └── scripts/             # Internal backlog integrity audit tools
├── CMakeLists.txt           # Modern CMake C++20 Build Configuration
├── REFERENCES.md            # Comprehensive inventory of tools, libraries & citations
└── .agents/AGENTS.md        # Architectural rules and coding constraints
```

---

## 3. Quick Start & Build Instructions

### Prerequisites
- **CMake**: `v3.25+` (tested with `v4.4.2`)
- **Ninja**: Fast build tool
- **C++20 Compiler**: GCC / MinGW-w64 (MSYS2 UCRT64) or MSVC 2022+
- **Python**: `3.10+` (for PyTorch offline training scripts)
- **Node.js**: `v20+` (for backlog audit scripts)

### Setting Up Dependencies
Run the automated dependency setup script to verify toolchains, Raylib, ONNX Runtime C++, and spatial partition headers:
```cmd
scripts\setup_dependencies.bat
```

### Building the Engine
```cmd
scripts\build.bat
```
Artifacts are generated in `build/nosp_app.exe`.

### Running the Interactive Engine
```cmd
scripts\run_app.bat
```

### Running Offline Benchmarks & Report Generation
```cmd
scripts\run_benchmarks.bat
```

---

## 4. Backlog Hygiene & Verification Tools

NOSP maintains strict 4-way traceability between system architecture, task backlogs, and staged implementation plans:
```cmd
node .ignore/scripts/check-orphan-references.js
node .ignore/scripts/check-orphaned-plans.js
```
Both audit tools currently report **100% clean status (0 broken references, 0 orphaned plans)**.

---

## 5. Comprehensive Sources & References

For full details regarding third-party licenses, academic literature, and citations across spatial partitioning, NeRF camera continuous pose, and spherical packing:
👉 See **[REFERENCES.md](file:///c:/Users/silent/Github/NOSP-/REFERENCES.md)**.
