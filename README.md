# Neural Optimal Spatial Partitioning (NOSP)

![NOSP: Neural Optimised Spatial Partitioning](assets/Icon/gif.gif)

**Official website: <https://nosp-one.vercel.app/>**: the winning ideas, each on its own interactive 3D page.

> **High-Performance C++20 & Raylib Spatial Partitioning Engine Guided by Neural Inference**

New here? Start with **[doc/START_HERE.md](doc/START_HERE.md)**.

---

## 1. Overview & Core Concept

Traditional spatial partitioning techniques (such as Bounding Volume Hierarchies (BVH), k-d Trees, Octrees, and Uniform Grids) partition 3D geometry using static geometric heuristics (e.g., Surface Area Heuristic (SAH), spatial median, or bounding box midpoints). While effective for generic scenes, static partitions are **view-agnostic**: a partition that is optimal for a front-facing camera can be severely suboptimal for a top-down or profile camera view.

**NOSP (Neural Optimal Spatial Partitioning)** introduces a data-driven, view-dependent spatial partitioning pipeline built on a lightweight, high-performance C++20 engine powered by **Raylib** for rendering and **Microsoft ONNX Runtime C++** for real-time neural inference:
1. **Multi-View Profiling:** Discretizes the viewing sphere around a 3D target using an orbital Raylib camera rig with Fibonacci lattice sampling and electrostatic repulsion relaxation.
2. **Ground Truth Slicing:** Evaluates and selects the optimal spatial split ($slice_i$) for each camera viewpoint based on measured view metrics (traversal depth, occlusion, overdraw, and ray intersections).
3. **Neural Parameter Prediction:** Trains lightweight neural models (Fourier-encoded ResMLP for continuous generalization and high-capacity LUTs for discrete orbits) to predict optimal partition split planes $(\mathbf{n}, d, p_{\text{split}})$. Recorded inference cost is small but not a fixed bound: about 16 µs per pick in idea 58 (onnxruntime called from Python, reported not gated), and p50 0.047 ms / p99 0.135 ms in the runtime replay `.ignore/benchmark_results/gate_run_20261017/replay.md` (wall clock, one run).
4. **Deterministic C++ Construction:** Feeds predicted parameters into deterministic C++ partition builders (Indexicon, OrthoTree, BVH, and BSP builders) ensuring strict mathematical validity, conservative bounds, and bounded memory limits.
5. **Headless & Telemetry Benchmarking:** Systematically benchmarks neural-driven partitioning against classical static partitioners (Brute Force oracle, Uniform Grid, Octree, BVH, PCA-oriented trees).

The repository is now also a **research programme**: 223 numbered ideas in `playground/` (36 of them winners, 2026-11-29), each a separate experiment with a declared gate and a recorded verdict. The neural pipeline above is one line of that work. Many ideas test cheaper alternatives, such as better static splits, and several of them compare against the default surface area heuristic (SAH). A pass on one gate is not a general win. Two examples, as ratios of counted cost to the default SAH (lower is better):

- **Idea 75** (root split over bvh-index subtrees) is the current lead. It passes 9 of 9 on idea 72's nine meshes (0.845 to 0.985). Its timing (idea 80, with a clean control) passes 4 of 4 on real single-thread traversal: 0.816 to 0.983 of the default SAH's time, with prebuilt trees. Idea 81 extends this to 26 more meshes (PASS 26/26). Idea 82 is FAIL 17/20: at 32 rays per side the gain against the SAH is gone on three single-object meshes.
- **Idea 78** (idea 75 on 24 Objaverse meshes and a generated scene) fails 20 of 25 under the stricter round 16 bar, though it beat SAH on 24 of 25.

The status of every idea is in the [index](doc/ideas/README.md); the authority is each idea's `verdict.json`.

---

## 2. Research Ideas

NOSP tests each research question as one end-to-end experiment in its own `playground/` folder. Every idea declares its pass condition, called its gate, before it has results. Its flow then measures the result on real geometry and records a verdict.

👉 **[Index of all research ideas](doc/ideas/README.md)** lists every idea by family, with its current status and links to its document, folder and plan.

Each idea's own `README.md` opens with its abstract, formal declaration, current status and links. The rules every experiment follows are in [`playground/PLAYGROUND_RULES.md`](playground/PLAYGROUND_RULES.md).

---

## 3. Directory Architecture

```
NOSP-/
├── include/nosp/            # C++20 Public API Headers
│   ├── camera/              # Orbit rig, viewpoint sampler, pose serializer
│   ├── spatial/             # SpatialIndex, MeshSplitter, OptimalSliceEvaluator, adapters
│   ├── neural/              # OnnxRuntimeBridge, PoseTensorEncoder, DynamicPartitionController
│   ├── render/              # InstancedRenderer, PartitionGizmoVisualizer, TelemetryOverlayHUD
│   ├── math/                # Frustum, geometry and icosphere helpers
│   └── benchmark/           # ComparisonHarness, MetricsCollector, AutomatedReportExporter
├── src/                     # C++20 Implementation Files
│   ├── main.cpp             # Interactive Raylib application entry point
│   ├── camera/
│   ├── spatial/
│   ├── neural/
│   ├── render/
│   ├── benchmark/
│   ├── examples/            # Step-player example executables
│   └── tools/               # Command-line tools (datagen, eval, audits)
├── playground/              # One Folder per Research Idea (flow, gate, verdict), plus shared flow engine
├── winning_ideas/           # Frozen record of the ideas whose win held up (never edit; see its README)
├── doc/ideas/               # Index of All Research Ideas (generated by tools/docs/)
├── tests/                   # C++ and Python Tests Registered with CTest
├── tools/                   # Python and helper tooling
│   ├── training/            # PyTorch Offline ML Training & ONNX Export (own venv)
│   ├── pipeline/            # nosp_pipeline orchestrator
│   ├── meshes/              # Mesh fetchers (for example Objaverse)
│   ├── docs/                # Generators for doc/ideas and idea documents
│   └── viewer/, bench/, dashboard/, lint/
├── assets/                  # Test meshes
├── build/                   # Canonical MSVC Release build (cmake --preset release)
├── build-variants/          # Every other build (debug, tracy, gcc, msvc, idea-local tools)
├── external/                # Third-Party Dependencies (Ignored by Git; see external/dependency.md)
│   ├── onnxruntime/         # Microsoft ONNX Runtime C++ v1.30.0 x64 package
│   ├── Indexicon-.../       # Indexicon single-file spatial templates
│   ├── Octree/              # attcs/Octree (OrthoTree)
│   ├── bvh/                 # madmann91/bvh header-only library
│   ├── sparse_spatial_hash/ # queelius/sparse_spatial_hash
│   └── 3d/bunny.obj.txt     # Stanford Bunny target mesh (.txt because *.obj is git-ignored)
│                            # raylib is not here: CMake FetchContent pulls it at a pinned commit
├── scripts/                 # Convenience Build, Run, Setup & Benchmark Scripts
├── .ignore/                 # System Architecture, Task Backlogs & Staged Plans
│   ├── design_intent.md     # Author's intent (model/view figure) & precedence rules
│   ├── Model view/          # Panel-by-panel figure descriptions (authoritative intent)
│   ├── architectural_solution.md
│   ├── todo/                # Sub-task backlogs (camera, spatial, models, render, benchmark)
│   ├── implementation/      # Staged implementation plans
│   ├── Model architecture/  # Neural network formulations & C++ training pipeline
│   ├── Camera sampling/     # Spherical Fibonacci sampling & 2D map projections
│   ├── Spatial partitioning/# Parametric trees, orientation control & Indexicon
│   └── scripts/             # Internal backlog integrity audit tools
├── CMakeLists.txt           # Modern CMake C++20 Build Configuration
├── REFERENCES.md            # Comprehensive inventory of tools, libraries & citations
└── .agents/AGENTS.md        # Architectural rules and coding constraints
```

---

## 4. Quick Start & Build Instructions

### Prerequisites
- **CMake**: `v3.25+` (the presets need it; the canonical machine uses the Visual Studio bundled `3.31.6`)
- **Ninja**: Fast build tool (bundled with Visual Studio)
- **C++20 Compiler**: MSVC 2022 (canonical `build/`, `19.44`), or GCC / MinGW-w64 (`14.2.0`) for the `gcc` preset
- **Python**: `3.9.13` for the training venv (`tools/training/.venv`, pinned by `requirements.lock`). Training numbers are not verified on newer versions.
- **Node.js**: `v24` on the canonical machine (for backlog audit scripts)

`external/dependency.md` is the full record of every dependency and pin. raylib is fetched by CMake (pinned commit, 6.5-dev); Google Test is not used.

### Setting Up Dependencies
Run the automated dependency setup script to verify toolchains, ONNX Runtime C++, and spatial partition headers:
```cmd
scripts\setup_dependencies.bat
```

### Building the Engine
```cmd
scripts\build.bat
```
This runs `cmake --preset release` when `build/` has no cache, then builds it. Artifacts are generated in `build/bin/` (for example, `build/bin/nosp_app.exe`). Only Release is built here; for other variants use a preset, for example `cmake --preset debug && cmake --build --preset debug` (output in `build-variants/`). Verification is a local run, for example `scripts\run_tests.bat -Suite correctness`; see [`scripts/README.md`](scripts/README.md).

### Running the Interactive Engine
```cmd
scripts\run_app.bat
```

### Running Offline Benchmarks & Report Generation
```cmd
scripts\run_benchmarks.bat
```

---

## 5. Backlog Hygiene & Verification Tools

NOSP maintains strict 4-way traceability between system architecture, task backlogs, and staged implementation plans:
```cmd
node .ignore/scripts/check-orphan-references.js
node .ignore/scripts/check-orphaned-plans.js
```
Each tool prints its current findings: broken references and orphaned plans.

---

## 6. Comprehensive Sources & References

For full details regarding third-party licenses, academic literature, and citations across spatial partitioning, NeRF camera continuous pose, and spherical packing:
👉 See **[REFERENCES.md](REFERENCES.md)**.

---

## 7. Third-Party Scene Data: Disclaimer

The splat ideas (220, 231, 232, 236, 237, 238) are measured and shown on four real captured scenes that are **not mine**:

- **bonsai, garden, stump**: scenes of the Mip-NeRF 360 dataset (Barron, Mildenhall, Verbin, Srinivasan, Hedman, CVPR 2022, <https://jonbarron.info/mipnerf360/>).
- **truck**: a scene of the Tanks and Temples benchmark (Knapitsch, Park, Zhou, Koltun, ACM Transactions on Graphics, 2017, <https://tanksandtemples.org/>).
- The splats are 3D Gaussian Splatting models (Kerbl, Kopanas, Leimkühler, Drettakis, ACM Transactions on Graphics, 2023).
- The files were taken from the demo data of the GaussianSplats3D viewer by Mark Kellogg (<https://github.com/mkkellogg/GaussianSplats3D>).

All rights in these scenes stay with their authors. I claim no ownership of them and they are **not covered by this
repository's licence**. They are used here for non-commercial research and demonstration only, with the sources named.

- The scene files are not in this repository's git history.
- The installer includes one small scene file, `bonsai_trimmed.ksplat` (from the viewer's demo data), so that the splat
  winners can be shown without a download. The Mip-NeRF 360 dataset has no published data licence. If you are a rights
  holder and want this file removed, open an issue or contact me and it will be taken out.
- Do not use these scenes commercially on the strength of this repository. Check the terms of each source first.

Details, links and what is and is not confirmed: **[doc/THIRD_PARTY_SCENES.md](doc/THIRD_PARTY_SCENES.md)**.
