# NOSP External Dependencies & Copied Repositories

> **Inventory of all third-party repositories, libraries, and assets copied or vendored into the NOSP project.**
>
> The current record of every dependency and exact pin (including build tools, Python environments and meshes) is `external/dependency.md`. If this file and that one disagree, that one wins.

---

## 1. Quick Mappings (`=[source]->@[destination]`)

```text
=[https://github.com/Raiju-Deeq/Raylib-Gaussian-Splat-Demo/tree/main]->@[c:\Users\silent\Github\NOSP-\external\Raylib-Gaussian-Splat-Demo-main]  (not present in the current external/)
=[https://github.com/psimatis/Indexicon-Spatial-Library]->@[c:\Users\silent\Github\NOSP-\external\Indexicon-Spatial-Library-main]
=[https://github.com/attcs/Octree.git]->@[c:\Users\silent\Github\NOSP-\external\Octree]
=[https://github.com/madmann91/bvh.git]->@[c:\Users\silent\Github\NOSP-\external\bvh]
=[https://github.com/queelius/sparse_spatial_hash.git]->@[c:\Users\silent\Github\NOSP-\external\sparse_spatial_hash]
=[https://github.com/jbikker/tinybvh]->@[c:\Users\silent\Github\NOSP-\external\tinybvh]
=[https://github.com/raysan5/raylib.git]->@[FetchContent: build\_deps\raylib-src]
=[https://github.com/microsoft/onnxruntime]->@[c:\Users\silent\Github\NOSP-\external\onnxruntime]
=[https://github.com/nlohmann/json]->@[c:\Users\silent\Github\NOSP-\external\nlohmann]
=[https://graphics.stanford.edu/~mdfisher/Data/Meshes/bunny.obj]->@[c:\Users\silent\Github\NOSP-\external\3d\bunny.obj.txt]
=[https://graphics.stanford.edu/pub/3Dscanrep/armadillo/Armadillo.ply.gz]->@[c:\Users\silent\Github\NOSP-\external\3d\stanford\armadillo]  (git-ignored; idea 183)
=[https://graphics.stanford.edu/pub/3Dscanrep/happy/happy_recon.tar.gz]->@[c:\Users\silent\Github\NOSP-\external\3d\stanford\happy_buddha]  (git-ignored; idea 183)
=[https://graphics.stanford.edu/data/3Dscanrep/lucy.tar.gz]->@[c:\Users\silent\Github\NOSP-\external\3d\stanford\lucy]  (git-ignored; idea 183)
=[https://graphics.stanford.edu/data/3Dscanrep/xyzrgb/xyzrgb_statuette.ply.gz]->@[c:\Users\silent\Github\NOSP-\external\3d\stanford\thai_statue]  (git-ignored; idea 183)
```

---

## 2. Detailed Dependency Catalog

| Dependency / Repository | Upstream Source URL | Target Local Path | Acquisition Method | Version / Tag | Purpose / Role in NOSP | License |
|---|---|---|---|---|---|---|
| **Raylib-Gaussian-Splat-Demo** | [Raiju-Deeq/Raylib-Gaussian-Splat-Demo](https://github.com/Raiju-Deeq/Raylib-Gaussian-Splat-Demo/tree/main) | `external/Raylib-Gaussian-Splat-Demo-main` (not present in the current `external/`) | Copied zip / vendored | `main` | Read-only reference for the rlgl quad and blend setup (git-ignored, not compiled; no code adapted). | **None published** (no `LICENSE`, README silent; read-only reference — corrected 2026-10-16 from "MIT", plan_gaussian_splat_view_culling.md §2.3) |
| **splatview** | splatview (local copy `external/splatview-master`) | `external/splatview-master` (not present in the current `external/`) | Copied zip (git-ignored) | `master` | Projection-convention cross-check and the 16-bit counting-sort design for NOSP-GS (`gaussian-splat-view-culling`). Its shaders/sort derive from `antimatter15/splat`, MIT ("Copyright (c) 2023 Kevin Kwok", upstream LICENSE checked 2026-10-28): adaptation allowed with attribution. | MIT ("Copyright 2023", no named holder) |
| **maya-gaussian-splatting-viewport-plugin** | maya-gaussian-splatting-viewport-plugin (local copy `external/maya-gaussian-splatting-viewport-plugin-master`) | `external/maya-gaussian-splatting-viewport-plugin-master` (not present in the current `external/`) | Copied zip (git-ignored) | `master` | INRIA `.ply` field semantics adapted in `src/render/SplatPly.cpp`; 3σ quad + `exp(-4.5|uv|²)` fragment form adapted in `assets/shaders/splat_ewa.fs` (both attributed in the file headers). Bundles tinyply (public domain), not used. | MIT, © 2026 chordee |
| **Indexicon Spatial Library** | [psimatis/Indexicon-Spatial-Library](https://github.com/psimatis/Indexicon-Spatial-Library) | `external/Indexicon-Spatial-Library-main` | Copied zip / vendored | commit `1cb460953bc2af4967db8d398af8a20ff71f552e`, with a local patch | Single-file C++ templates for $k$-d tree, Quadtree, MX-CIF Quadtree, Octtree, and R-tree. | MIT |
| **attcs/Octree (OrthoTree)** | [attcs/Octree](https://github.com/attcs/Octree.git) | `external/Octree` | Git clone (`--depth 1`) / zip | commit `082c9304ea477a7f723e53b3d90f4106717d4ca8` | Modern C++20 $N$-dimensional OrthoTree, Octree, Quadtree, loose BVH, and Morton indexing. | MIT |
| **madmann91/bvh** | [madmann91/bvh](https://github.com/madmann91/bvh.git) | `external/bvh` | Git clone (`--depth 1`) | commit `ad9f7ee3fa54014cef8e789a8d45a3c2e7a117d0` | High-performance C++20 Bounding Volume Hierarchy with binned Surface Area Heuristic (SAH). | MIT |
| **queelius/sparse_spatial_hash** | [queelius/sparse_spatial_hash](https://github.com/queelius/sparse_spatial_hash.git) | `external/sparse_spatial_hash` | Git clone (`--depth 1`) | commit `dc16ac17c8fc0ec3e59dc739da390c63e7431b83` | C++20 header-only sparse spatial hashing library for $\mathcal{O}(1)$ uniform grid subdivision. | Boost 1.0 |
| **tinybvh** | [jbikker/tinybvh](https://github.com/jbikker/tinybvh) | `external/tinybvh` | 6 headers vendored 2026-10-16 (`tiny_bvh.h` + base / x86 / arm headers; see `external/tinybvh/VENDOR.md` for per-file sha256). Until 2026-10-16 this folder held a 243-line stand-in, not this library. | `1.9.0`, commit `53076ad6` | BVH builder (binned SAH, SBVH) used by `TinyBVHIndex` and `nosp_tinybvh_compare`; the implementation is compiled once in `src/spatial/TinyBVHImpl.cpp`. | MIT |
| **Raylib** | [raysan5/raylib](https://github.com/raysan5/raylib.git) | `build/_deps/raylib-src` (FetchContent; `external/raylib` is used only if present) | FetchContent | commit `debc1f6b1f86ca12119824f15974758d2d875394` (6.5-dev), pinned in the root `CMakeLists.txt` | Core engine: windowing, OpenGL 3.3, camera rig, instanced rendering, telemetry overlay. | zlib/libpng |
| **Microsoft ONNX Runtime C++** | [microsoft/onnxruntime](https://github.com/microsoft/onnxruntime) | `external/onnxruntime` | Downloaded prebuilt x64 zip | `v1.30.0` | Real-time C++ neural inference runtime (`onnxruntime_cxx_api.h`) for Model 1 and Model 2. | MIT |
| **nlohmann/json** | [nlohmann/json](https://github.com/nlohmann/json) | `external/nlohmann` | Single header vendored (`json.hpp`) | `v3.11.3` | JSON serialization and deserialization for metrics, benchmark outputs, and configs. | MIT |
| **Stanford Bunny** | [graphics.stanford.edu/~mdfisher](https://graphics.stanford.edu/~mdfisher/Data/Meshes/bunny.obj) | `external/3d/bunny.obj.txt` | Downloaded & SHA-256 verified | Canonical asset | Canonical target 3D test mesh (2,503 vertices, 4,968 triangles). | Academic / Research |
| **Stanford Armadillo** | [graphics.stanford.edu/data/3Dscanrep](https://graphics.stanford.edu/pub/3Dscanrep/armadillo/Armadillo.ply.gz) | `external/3d/stanford/armadillo/` (download), `external/3d/stanford/converted/` (OBJ) | Downloaded 2026-11-25 from the link on the Stanford 3D Scanning Repository page; `Armadillo.ply.gz`, 3,874,291 bytes, sha256 `8b9b56cc36e66d54429b1e1e75bd89e833645bfe0dc7c1afd1205877a7356a3f`. Converted by `playground/183_curved_occlusion_statues/scripts/mesh_prep.py` (run with `python -I`; nothing unpacked to disk). Git-ignored, never committed. | Canonical asset | Idea 183's test mesh (large statue with complex, self-hiding features). 172,974 vertices, 345,944 triangles (published: 345,944). Converted: `external/3d/stanford/converted/armadillo.obj.txt` (345,944 triangles, 13.5 MB). | Stanford 3D Scanning Repository terms (https://graphics.stanford.edu/data/3Dscanrep/): research use, credit to the Stanford Computer Graphics Laboratory, free redistribution allowed, no commercial use without permission |
| **Stanford Happy Buddha** | [graphics.stanford.edu/data/3Dscanrep](https://graphics.stanford.edu/pub/3Dscanrep/happy/happy_recon.tar.gz) | `external/3d/stanford/happy_buddha/` (download), `external/3d/stanford/converted/` (OBJ) | Downloaded 2026-11-25 from the link on the Stanford 3D Scanning Repository page; `happy_recon.tar.gz`, 14,456,495 bytes, sha256 `409cd294efbfd8244e15a382b95a9423f153b7776e736c9b09f19ec9d3c10ed0`; member `happy_vrip.ply`. Converted by `playground/183_curved_occlusion_statues/scripts/mesh_prep.py` (run with `python -I`; nothing unpacked to disk). Git-ignored, never committed. | Canonical asset | Idea 183's test mesh (large statue with complex, self-hiding features). 543,652 vertices, 1,087,716 triangles (published: 1,087,716). Converted: `happy_buddha.obj.txt` (1,087,474 triangles after merging 128 repeated vertices and dropping 242 collapsed triangles, 42 MB). | Stanford 3D Scanning Repository terms (https://graphics.stanford.edu/data/3Dscanrep/): research use, credit to the Stanford Computer Graphics Laboratory, free redistribution allowed, no commercial use without permission; a model with religious significance: renderings in good taste, no morphing, no Boolean operations, no breaking or melting (only still pictures of the unmodified shape are made) |
| **Stanford Lucy** | [graphics.stanford.edu/data/3Dscanrep](https://graphics.stanford.edu/data/3Dscanrep/lucy.tar.gz) | `external/3d/stanford/lucy/` (download), `external/3d/stanford/converted/` (OBJ) | Downloaded 2026-11-25 from the link on the Stanford 3D Scanning Repository page; `lucy.tar.gz`, 321,969,388 bytes, sha256 `c4beb1f7bfa965643bbbf889bd1849a4b4b955e95c731941be61e6edac65616a`; member `lucy.ply`. Converted by `playground/183_curved_occlusion_statues/scripts/mesh_prep.py` (run with `python -I`; nothing unpacked to disk). Git-ignored, never committed. | Canonical asset | Idea 183's test mesh (large statue with complex, self-hiding features). 14,027,872 vertices, 28,055,742 triangles (published: 28,055,742). Full-size OBJ written to `external/3d/stanford/converted_lucy_full/lucy.obj.txt` (28,055,738 triangles, 1.25 GB) and not run (memory). SIMPLIFIED copies by uniform vertex clustering: `lucy_1m.obj.txt` (996,938 triangles, 40 MB), `lucy_2m5.obj.txt` (2,449,662 triangles, 100 MB). | Stanford 3D Scanning Repository terms (https://graphics.stanford.edu/data/3Dscanrep/): research use, credit to the Stanford Computer Graphics Laboratory, free redistribution allowed, no commercial use without permission; a model with religious significance: renderings in good taste, no morphing, no Boolean operations, no breaking or melting (only still pictures of the unmodified shape are made) |
| **XYZ RGB Thai Statue** | [graphics.stanford.edu/data/3Dscanrep](https://graphics.stanford.edu/data/3Dscanrep/xyzrgb/xyzrgb_statuette.ply.gz) | `external/3d/stanford/thai_statue/` (download), `external/3d/stanford/converted/` (OBJ) | Downloaded 2026-11-25 from the link on the Stanford 3D Scanning Repository page; `xyzrgb_statuette.ply.gz`, 106,051,627 bytes, sha256 `1d867b6540c02935caa777bd6746429a62d4a5d23f11c9bfdfebbaa90c05ca8b`. Converted by `playground/183_curved_occlusion_statues/scripts/mesh_prep.py` (run with `python -I`; nothing unpacked to disk). Git-ignored, never committed. | Canonical asset | Idea 183's test mesh (large statue with complex, self-hiding features). 4,999,996 vertices, 10,000,000 triangles (published: 5,000,000 vertices, 10,000,000 triangles). Converted: `thai_statue.obj.txt` (10,000,000 triangles, 436 MB). SIMPLIFIED copies by uniform vertex clustering: `thai_statue_1m.obj.txt` (1,018,158 triangles, 41 MB), `thai_statue_2m5.obj.txt` (2,479,962 triangles, 103 MB). | Stanford 3D Scanning Repository terms (https://graphics.stanford.edu/data/3Dscanrep/): research use, credit to the Stanford Computer Graphics Laboratory, free redistribution allowed, no commercial use without permission; a model with religious significance: renderings in good taste, no morphing, no Boolean operations, no breaking or melting (only still pictures of the unmodified shape are made); source: XYZ RGB Inc. |

---

## 3. Build-Time CMake FetchContent Dependencies

The following dependencies are fetched dynamically by CMake when corresponding flags are active:

| Library | Upstream Source URL | CMake Target | Conditional Flag | Role |
|---|---|---|---|---|
| **Tracy Profiler** | [wolfpld/tracy](https://github.com/wolfpld/tracy.git) | `Tracy::TracyClient` | `NOSP_ENABLE_TRACY=ON` | Nanosecond CPU/GPU instrumentation with segregated zones. |
| **Google Benchmark** | [google/benchmark](https://github.com/google/benchmark.git) | `benchmark::benchmark` | `NOSP_BUILD_BENCHMARKS=ON` | Headless microbenchmark runner for isolating `Build`, `Update`, and `Query` latencies. |

---

## 3a. Windows headers next to raylib (known clash)

`<windows.h>` declares `Rectangle`, `CloseWindow`, `ShowCursor`, ... which collide with raylib's own names, so a translation unit that includes both fails to compile. Two patterns are used in this repo:
- **Only the file / process API is needed:** define `WIN32_LEAN_AND_MEAN`, `NOMINMAX`, `NOGDI` and `NOUSER` before `#include <windows.h>` (`src/neural/ModelHotReload.cpp`, `src/neural/ProcessLauncher.cpp`).
- **A third-party header pulls in `<windows.h>` itself** (tinybvh): compile it in a translation unit that includes no raylib header (`src/spatial/TinyBVHImpl.cpp`), and include only its interface elsewhere.

## 4. Setup Automation

Vendored dependencies and assets can be automatically verified and fetched using the PowerShell setup script:
```powershell
.\scripts\setup_dependencies.ps1
```
