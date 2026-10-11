# NOSP Dependencies & Asset Registry (`.agents/dependencies.md`)

> **DEPENDENCY & ASSET DIRECTIVE**
> This registry tracks all third-party C++ libraries, Python training environments, pre-trained neural models,
> and canonical 3D meshes utilized by the NOSP engine. All documentation must be authored in English.

---

## 1. Third-Party C++ Libraries (`external/` & CMake)

| Dependency | Location / Fetch Mode | Version / Tag | Purpose |
|---|---|---|---|
| **Raylib** | FetchContent / Submodule | 5.0+ | Window management, OpenGL 3.3 abstraction, `DrawMeshInstanced`, math primitives. |
| **ONNX Runtime C++** | `external/onnxruntime` | 1.16+ | Low-latency CPU/DirectML neural inference engine (`Ort::Env`, `Ort::Session`). |
| **attcs/Octree** | `external/Octree/include` | Header-only | High-performance OrthoTree octree baseline adapter (`OctreeIndex`). |
| **madmann91/bvh** | `external/bvh/include` | Header-only | Fast SAH BVH builder and linear traversal baseline (`BVHIndex`). |
| **sparse_spatial_hash** | `external/sparse_spatial_hash` | Header-only | Uniform grid spatial hashing baseline (`UniformGridIndex`). |
| **Indexicon** | `external/Indexicon/include` | Header-only | Single-file spatial templates (`KDTree`, `Quadtree`, `RTreeMBR`). |
| **nlohmann/json** | `external/nlohmann/json.hpp` | v3.11.3 | Config parsing, pose serialization, and manifest input/output. |
| **Google Benchmark** | FetchContent (`nosp_benchmark`) | v1.8.3 | Headless microbenchmark runner and metrics collection. |
| **Google Test** | FetchContent (`tests`) | v1.14.0 | Unit test framework and allocation regression testing. |
| **Tracy Profiler** | FetchContent (opt-in) | v0.10 | Zero-overhead CPU/GPU frame profiling and timeline inspection. |

---

## 2. Static 3D Test Meshes (`assets/models/` & `external/3d/`)

| Asset Name | Path | Format | Vertices / Triangles | Provenance / Notes |
|---|---|---|---|---|
| **Stanford Bunny** | `external/3d/bunny.obj.txt` | ASCII OBJ | 2,503 / 4,968 | **Canonical project mesh**. Loaded directly as OBJ (ignores `.txt` extension). Center $\approx (-0.016, 0.110, -0.005)$, $R \approx 0.1247$. SHA-256: `e4bfe098950c61c4...` |
| **Stanford Dragon** | `external/3d/dragon_res{1..4}.obj.txt` | ASCII OBJ | 5,205 / 11,102 (res4) up to 437,645 / 871,414 (res1) | High depth-complexity stress test. Git-ignored: install with `python scripts/fetch_dragon.py` (npm `stanford-dragon@1.1.1`, SHA-256 pinned); see `external/3d/DRAGON.md`. |
| **Diagonal Band Scene** | Procedural / `SceneGenerator` | Multi-instance | Variable ($1\text{k} - 100\text{k}$) | Synthetic non-orthogonal scene designed to test PCA-oriented splits. |

---

## 3. Neural Artifacts (`assets/neural/`)

| Artifact File | Model Target | Input Tensor | Output Tensor | Status |
|---|---|---|---|---|
| `nosp_model1_general.onnx` | Model 1 (Generalizer) | `camera_pose` `[1, 28]` | `axis_logits` `[1, 3]`, `split_offset` `[1, 1]` | Active |
| `nosp_model2_lut.onnx` | Model 2 (Learned LUT) | `camera_pose` `[1, 28]` | `axis_offset` `[1, 4]` | Active |

---

## 4. Python Machine Learning Environment (`tools/training/`)

- Python version: $\ge 3.10$
- Core packages:
  - `torch >= 2.0.0`
  - `onnx >= 1.14.0`
  - `onnxruntime >= 1.16.0`
  - `numpy >= 1.24.0`
  - `pytest >= 7.0.0`
- Virtual environment: `tools/training/.venv/`
