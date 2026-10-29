# Repository Rules: NOSP (Neural Optimal Spatial Partitioning - Raylib & C++20 Engine)

## Primary Working Directory Constraints
- **All production C++ code must reside within `src/` (implementation `.cpp`) and `include/nosp/` (headers `.hpp`).**
- Never create loose source files at the repository root or in arbitrary ad-hoc directories outside `src/`, `include/nosp/`, and `tools/`.

---

## Directory Roles & Boundaries

1. **`include/nosp/` & `src/` (Primary Target for Production C++ Code)**
   - `math/` — Shared geometry utilities (`nosp::math`: AABB ops, ray–slab, ray–triangle, plane ops in `Geometry.hpp`; `Frustum.hpp` (`Frustum` / `FrustumPlane`, re-exported into `nosp::spatial`); `Crc32.hpp` (the one CRC-32); `Icosphere.hpp`; header-only, there is no `src/math/`). Every module uses these instead of local copies.
   - `camera/` — Orbit camera rig, spherical viewpoint sampler, camera pose serialization.
   - `spatial/` — Core `SpatialIndex` interface, `BruteForceIndex` (oracle), `UniformGridIndex` (`sparse_spatial_hash`), `OctreeIndex` (`attcs/Octree`), `BVHIndex` (`madmann91/bvh`), `MeshSplitter`, and `OptimalSliceEvaluator`.
   - `neural/` — ONNX Runtime C++ engine (`OnnxRuntimeBridge`), camera pose tensor encoder (`PoseTensorEncoder`), and runtime `DynamicPartitionController`.
   - `render/` — Raylib instanced mesh submission (`DrawMeshInstanced`), camera frustum extraction, exact AABB-Frustum intersection test, 3D partition gizmo visualizer, and 2D telemetry HUD.
   - `benchmark/` — Google Benchmark microbenchmark suites, Tracy profiler zone hooks, RenderDoc validation captures, and automated CSV/Markdown report exporter.

2. **`tools/training/` (Offline Machine Learning Pipeline)**
   - Reserved exclusively for Python 3 / PyTorch training scripts, dataset generators, model architectures (Model 1 Generalizer, Model 2 Learned LUT), and ONNX export/validation utilities.

3. **`assets/` (Static & Runtime Assets)**
   - `assets/models/` — Additional 3D test meshes (`.obj`, `.gltf`, `.msh`, test scene geometries).
   - **Canonical target mesh:** the Stanford Bunny at `external/3d/bunny.obj.txt` (OBJ content, `.txt` extension because `*.obj` is git-ignored). Raylib's `LoadModel` will not recognize the extension, so parse it as OBJ directly. Design intent and precedence rules: `.ignore/design_intent.md`.
   - `assets/neural/` — Trained and validated `.onnx` inference graph artifacts (`nosp_model1_general.onnx`, `nosp_model2_lut.onnx`).

4. **`external/` (Third-Party Dependencies)**
   - Vendored or fetched header-only libraries (`Octree`, `sparse_spatial_hash`, `bvh`), Raylib sources/binaries, and ONNX Runtime distribution packages. Managed primarily through `CMakeLists.txt`.

5. **`playground/` (One Folder per Research Idea)**
   - Each `playground/NN_idea_name/` holds one end-to-end idea: its own `run_all.bat` (runs the whole flow A to Z), `scripts/`, `configs/`, generated `data/` + `runs/` (git-ignored) and `reports/`. See `playground/README.md`.
   - New experimental flows go here, not into `tools/training/` or `.ignore/`. Shared engine code (`src/`, `include/nosp/`, `tools/training/`) is reused in place, never copied into an idea folder.
   - A backlog entry that is an idea carries a `**Playground:**` line in `todo.md` naming its folder; work for that entry happens there.
   - **Every flow obeys `playground/PLAYGROUND_RULES.md`:** `run_all.bat` exits 0 PASS / 4 FAIL / 3 INCOMPLETE / 1 ERROR / 2 env, and writes `playground/_output/<idea>/<mode>/verdict.json` (never into the idea folder) via `_shared/flow_common.write_verdict`. Exit 0 means PASS, never "it ran". Flows are `Pipeline` declarations on the shared engine (`playground/_shared/pipeline.py` + reusable stages in `stages.py`), never hand-written loops.

6. **`tests/` (C++ and Lint Tests)**
   - `tests/{math,camera,spatial,neural,render,benchmark}/` mirror `include/nosp/`; `tests/lint/` holds the Python repository lints, `tests/playground/` the playground selftests, `tests/viewer/` the viewer tests; the shared zero-allocation harness is `tests/NoAllocTestHarness.{hpp,cpp}`. Every test is registered with CTest in `CMakeLists.txt` and run through `scripts/run_tests.ps1` / `.bat`.

7. **`build/` and `build-variants/` (Build Trees)**
   - `build/` is the ONE canonical build (`cmake --preset release`); tools, tests and playground flows read `build/bin`.
   - Every other build tree goes under `build-variants/<name>/`: a named preset (`debug`, `tracy`, `warnings-noerror` in `CMakePresets.json`) or a one-off isolated build via `cmake --preset release -B build-variants/<task-name>`, deleted when the task ends.
   - **Never create `build-*` / `build_*` folders at the repository root.**

8. **`.ignore/` (Documentation & Scratch Planning)**
   - Reserved exclusively for local task tracking (`.ignore/todo/`), implementation plans (`.ignore/implementation/`), benchmark result exports (`.ignore/benchmark_results/`), timestamped audit reports (`.ignore/audit/audit_<YYYY-MM-DD_HHMMSS>*.md`, see `.agents/audit_prompt.md`), workflow prompts (`.ignore/WORKFLOW_PROMPTS.md`), and system architecture specifications (`.ignore/architectural_solution.md`).
   - Do not place production C++ code or runtime assets inside `.ignore/`.

---

## C++20 & Raylib Code Quality Standards

1. **Zero-Allocation in Query & Render Loops**
   - No heap allocations (`new`, `malloc`, dynamically resizing `std::vector::push_back`) inside per-frame updates, spatial partition queries (`SpatialIndex::Query`), or render submission loops.
   - Reusable buffers (`std::vector<std::size_t> visibleIds`, `std::vector<Matrix> instanceTransforms`, pre-allocated ONNX tensors) must be reserved once during initialization and cleared (`clear()`) each frame without deallocating capacity.

2. **Fairness & Oracle Validation in Benchmarks**
   - Every spatial partition implementation (`UniformGrid`, `Octree`, `BVH`, `NOSP`) must be verified against `BruteForceIndex` for correctness (exact set of visible candidate IDs).
   - All spatial backends must use the exact same shared Frustum extraction and exact AABB-Frustum intersection test.
   - Microbenchmark measurements (Build, Update, Query) via Google Benchmark must run headless without windowing or GPU presentation overhead.
   - Profiling phases must remain strictly segregated:
     - Neural inference latency (`OnnxRuntimeBridge::Infer`)
     - Spatial structure update latency (`SpatialIndex::Update`)
     - Spatial query latency (`SpatialIndex::Query`)
     - Instance submission latency (`DrawMeshInstanced`)
     - Whole-frame GPU/CPU timing (Tracy zones)

3. **RAII & Resource Management**
   - Strictly encapsulate Raylib resources (`Mesh`, `Model`, `Shader`, `Texture`) and ONNX Runtime sessions (`Ort::Session`, `Ort::Env`) using RAII classes with deterministic destructors.
   - Clean up Raylib resources via corresponding `Unload*` calls (`UnloadMesh`, `UnloadModel`, `UnloadShader`).

4. **Namespaces & Modern C++ Idioms**
   - Structure all C++ code under `nosp::*` namespaces:
     - `nosp::math`, `nosp::camera`, `nosp::spatial`, `nosp::neural`, `nosp::render`, `nosp::benchmark`.
   - Adhere to modern C++20 conventions: `std::span` for non-owning array views, `constexpr` math constants, standard library concepts where applicable.

---

## Shell Rules for Agents (Windows harness)
- Backslashes in Bash heredocs and double-quoted strings can be halved before execution, and GNU `sed` treats the alternation escape differently than expected. Write scripts, JSON and any text containing a backslash with the file-write tool, not a heredoc or `sed`.
- Build Windows paths with `cygpath -w` (or use forward slashes); never hand-escape them.
- Never run a filesystem-wide `find /` (or any search outside the repository root). Search only inside the repo.
- Full delegation rules (allow-list briefs, bounded workers, attributed `git status`): `.agents/parallel_prompt.md` 'AGENT WORKFLOW RULES'.
