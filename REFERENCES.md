# NOSP: Sources, Tools, Libraries & References

> **Neural Optimal Spatial Partitioning (NOSP)**  
> Comprehensive inventory of all software libraries, dependencies, toolchains, algorithms, datasets, and academic literature employed across the repository.

---

## 1. Core Engine, Graphics & Rendering

| Tool / Library | Version / Branch | Purpose in NOSP | Source / Repository | License |
|---|---|---|---|---|
| **Raylib** | commit `debc1f6b` (6.5-dev), fetched by CMake FetchContent | Windowing, input polling, immediate-mode rendering, OpenGL 3.3 pipeline, camera rig, instanced mesh submission (`DrawMeshInstanced`), and telemetry HUD. | [github.com/raysan5/raylib](https://github.com/raysan5/raylib)<br>[raylib.com](https://www.raylib.com/) | zlib/libpng |
| **Raylib-Gaussian-Splat-Demo** | `main` | Reference Raylib implementation of 3D Gaussian Splatting rendering and math (`external/Raylib-Gaussian-Splat-Demo-main`). | [github.com/Raiju-Deeq/Raylib-Gaussian-Splat-Demo](https://github.com/Raiju-Deeq/Raylib-Gaussian-Splat-Demo/tree/main) | None published (read-only reference) |
| **splatview** | `master` | Projection convention cross-check and counting-sort design for NOSP-GS (`external/splatview-master`, git-ignored). | local copy | MIT |
| **maya-gaussian-splatting-viewport-plugin** | `master` | PLY field semantics and 3σ splat fragment form adapted (with attribution) for NOSP-GS (`external/maya-gaussian-splatting-viewport-plugin-master`, git-ignored). | local copy | MIT, © 2026 chordee |
| **raymath** | Built-in (Raylib) | Vector3, Matrix, Quaternion, and Ray math operations. | Bundled in raylib (`build/_deps/raylib-src/src/raymath.h`) | zlib/libpng |
| **GLFW** | `v3.4` (vendored) | Desktop window creation, context management, and input polling. | Bundled in raylib (`build/_deps/raylib-src/src/external/glfw`) | zlib |
| **OpenGL** | `3.3 Core` | Desktop rasterization, VAO/VBO buffer management, instancing shaders. | Khronos Group Standard | Specification |

---

## 2. Machine Learning & Neural Inference Runtimes

| Framework / Runtime | Version | Purpose in NOSP | Source / Repository | License |
|---|---|---|---|---|
| **Microsoft ONNX Runtime C++** | `v1.30.0 x64` | Real-time C++ inference engine (`onnxruntime_cxx_api.h`). Executes Model 1 (Generalizer) and Model 2 (Learned LUT) forward passes. Recorded cost is tens of microseconds per pick (see the root `README.md`), not a guaranteed bound. | [github.com/microsoft/onnxruntime](https://github.com/microsoft/onnxruntime)<br>[onnxruntime.ai](https://onnxruntime.ai/) | MIT |
| **PyTorch** | `2.8.0` (Python, `tools/training/requirements.lock`) | Offline training of Model 1 (Fourier ResMLP) and Model 2 (memorized LUT); dataset preprocessing; ONNX graph exporter. | [pytorch.org](https://pytorch.org/) | Modified BSD |
| **LibTorch** | Not used (checked 2026-11-09: no `torch::` in `src/` or `include/`) | Considered for C++ native training (`torch::nn::Module`, `torch::optim::Adam`). Training is done in Python, in `tools/training/`. | [docs.pytorch.org/tutorials/advanced/cpp_frontend.html](https://docs.pytorch.org/tutorials/advanced/cpp_frontend.html) | Modified BSD |
| **ONNX** | `opset 17` | Standard neural network exchange format (`.onnx`) bridging Python training and C++ engine execution. | [onnx.ai](https://onnx.ai/) | Apache 2.0 |

---

## 3. Spatial Partitioning Libraries (C++20 Header-Only)

| Library | Authors / Maintainers | Included Structures & Role in NOSP | Source / Repository | License |
|---|---|---|---|---|
| **Indexicon Spatial Library** | Panagiotis Simatis (`psimatis`) | Single-file header-only templates: $k$-d tree (`kdtree.hpp`), Quadtree (`quadtree.hpp`), MX-CIF Quadtree (`mxcif_quadtree.hpp`), Octtree (`octtree.hpp`), R-tree MBR (`rtree_mbr.hpp`), R-tree Point (`rtree_point.hpp`). Used for clean parameter experiments and coordinate-transformed oriented partitioning. | [github.com/psimatis/Indexicon-Spatial-Library](https://github.com/psimatis/Indexicon-Spatial-Library)<br>[arXiv:2606.04676](https://arxiv.org/abs/2606.04676) | MIT |
| **attcs/Octree** (OrthoTree) | Attila Csébfalvi et al. (`attcs`) | $N$-dimensional OrthoTree, Octree, Quadtree, loose BVH, KD-tree, R*-tree, and Morton/Z-order curve indexing (`orthotree.h`). | [github.com/attcs/Octree](https://github.com/attcs/Octree) | MIT |
| **madmann91/bvh** | Quentin Avril (`madmann91`) | Modern C++20 header-only Bounding Volume Hierarchy with binned Surface Area Heuristic (SAH) builder, ray traversal, and primitive intersection. Default NOSP static BVH benchmark backend. | [github.com/madmann91/bvh](https://github.com/madmann91/bvh) | MIT |
| **queelius/sparse_spatial_hash** | Alex Townley (`queelius`) | C++20 header-only sparse spatial hashing library for $\mathcal{O}(1)$ uniform grid spatial subdivision. | [github.com/queelius/sparse_spatial_hash](https://github.com/queelius/sparse_spatial_hash) | Boost 1.0 |
| **tinybvh** | Jacco Bikker (`jbikker`) | Single-header BVH builder (binned SAH, spatial splits SBVH, wide BVHs / CWBVH). Benchmark reference for ray-tracing partition parameters. | [github.com/jbikker/tinybvh](https://github.com/jbikker/tinybvh) | MIT |

---

## 4. Build System, Compilers & Developer Toolchains

| Tool | Version | Purpose in NOSP | Source / Website |
|---|---|---|---|
| **CMake** | `3.25+` (canonical machine: VS-bundled `3.31.6`) | Cross-platform build configuration, dependency discovery, and build script generator (`CMakeLists.txt`). | [cmake.org](https://cmake.org/) |
| **Ninja** | VS-bundled | High-speed multi-threaded build executor. | [ninja-build.org](https://ninja-build.org/) |
| **MSVC / GCC** | MSVC `19.44` (canonical `build/`); MinGW-Builds GCC `14.2.0` (`gcc` preset) | Modern C++20 compiler (`-std=c++20`, concepts, `std::span`, designated initializers). | [msys2.org](https://www.msys2.org/) |
| **Node.js** | `v24.14.0` (ESM) | Scripting runtime executing repository backlog audit and maintenance tools in `.ignore/scripts/` (`check-orphan-references.js`, `check-orphaned-plans.js`, `prepare-git-commit.js`). | [nodejs.org](https://nodejs.org/) |
| **Python** | `3.9.13` (`tools/training/.venv`) | Runtime environment for PyTorch training, model evaluation, and ONNX validation scripts in `tools/training/`. | [python.org](https://www.python.org/) |
| **Git** | `2.49.0` | Local version control management (strictly offline, zero remote publishing). | [git-scm.com](https://git-scm.com/) |

---

## 5. Profiling, Benchmarking & Diagnostics

| Tool | Role in NOSP Engine | Source / Website |
|---|---|---|
| **Google Benchmark** | Headless microbenchmark runner for isolating `Build()`, `Update()`, and `Query()` latencies without GPU presentation overhead. | [github.com/google/benchmark](https://github.com/google/benchmark) |
| **Tracy Profiler** | Nanosecond-level CPU/GPU instrumentation with segregated zones (`OnnxRuntimeBridge::Infer`, `SpatialIndex::Query`, `DrawMeshInstanced`). | [github.com/wolfpld/tracy](https://github.com/wolfpld/tracy) |
| **RenderDoc** | Graphics frame debugger used to capture and inspect instanced draw calls and AABB wireframes. | [renderdoc.org](https://renderdoc.org/) |

---

## 6. Academic Literature & Algorithmic Foundations

### 6.1. Viewpoint Sampling, Spherical Packing & Map Projections
1. **The Tammes Problem**: Tammes, P. M. L. (1930). *On the origin of number and arrangement of the places of exit on the surface of pollen-grains*. Recueil des travaux botaniques néerlandais. [Wikipedia Reference](https://en.wikipedia.org/wiki/Tammes_problem)
2. **The Thomson Problem**: Thomson, J. J. (1904). *On the Structure of the Atom: an Investigation of the Stability and Periods of Oscillation of a number of Corpuscles arranged at equal intervals in a Sphere of uniform positive Electrification*. Philosophical Magazine.
3. **Spherical Codes and Packings**: Cohn, H., & Kumar, A. (2007). *Universally optimal distribution of points on spheres*. [MIT Cohn Research](https://cohn.mit.edu/spherical-codes/)
4. **Fibonacci Sphere Lattice**: González, Á. (2010). *Measurement of areas on a sphere using Fibonacci and latitude–longitude lattices*. Mathematical Geosciences. [Paper Reference](https://www.designcoding.net/fibonacci-sphere/)
5. **Lambert Cylindrical Equal-Area Projection**: Lambert, J. H. (1772). *Beiträge zum Gebrauche der Mathematik und deren Anwendung*. [Georgia Tech Course Notes](https://austinchristian.math.gatech.edu/teaching/4441-f22/activity-6.pdf)
6. **Spherical Point Distributions**: Musin, O. R., & Tarasov, A. S. (2012). *The Tammes Problem for N=14*. [Semantic Scholar](https://www.semanticscholar.org/paper/The-Tammes-Problem-for-N-=-14-Musin-Tarasov/ea0b3edc52cd94e4b6cfeb44ef9cab1a8ae24428)

### 6.2. Neural Implicit Representations & Camera Pose Encodings
7. **Continuous Camera Pose in NeRF**: Ma, C. et al. (CVPR 2024). *Continuous Pose for Monocular Cameras in Neural Implicit Representation*. [CVPR Open Access](https://openaccess.thecvf.com/content/CVPR2024/papers/Ma_Continuous_Pose_for_Monocular_Cameras_in_Neural_Implicit_Representation_CVPR_2024_paper.pdf)
8. **Fourier Features in Neural Fields**: Tancik, M. et al. (NeurIPS 2020). *Fourier Features Let Networks Learn High Frequency Functions in Low Dimensional Domains*. [arXiv:2006.10739](https://arxiv.org/abs/2006.10739)
9. **ELF Pose Refinement**: (2023). *ELF: Supervised Learning of Neural Implicit Feature Fields for Camera Pose Refinement*. [arXiv:2310.03112](https://arxiv.org/html/2310.03112)
10. **Neural Ray Queries with BVHs**: (2023). *N-BVH: Neural Ray Queries with Bounding Volume Hierarchies*. [Moonlight Review](https://www.themoonlight.io/en/review/n-bvh-neural-ray-queries-with-bounding-volume-hierarchies)

### 6.3. Spatial Partitioning, BVH, KD-Trees & BSP Trees
11. **Surface Area Heuristic (SAH)**: Havran, V. (2000). *Heuristic Ray Shooting Algorithms*. Ph.D. thesis, Czech Technical University in Prague. [Course Notes](https://www.cg.tuwien.ac.at/sites/default/files/course/4854/attachments/05_spatial_acceleration.pdf)
12. **Spatial-Split BVH (SBVH)**: Stich, M., Friedrich, H., & Dachsbacher, C. (2009). *Spatial Splits in Bounding Volume Hierarchies*. High Performance Graphics (HPG). [NVIDIA Research](https://www.nvidia.in/docs/IO/77714/sbvh.pdf)
13. **View-Dependent BVH (VDBVH)**: Vinkler, M., Havran, V., & Bittner, J. (2012). *View-Dependent Bounding Volume Hierarchies*. Computer Graphics Forum. [CVUT Paper](https://dcgi.fel.cvut.cz/wp-content/wpallimport-dist/publications/pdf/publications-2012-vinkler-cag-vdbvh-paper.pdf)
14. **Ray Tracing with BSP Trees**: Thiago, I. et al. (2008). *Interactive Ray Tracing with Binary Space Partitioning*. University of Utah. [Utah Paper](https://www.sci.utah.edu/~thiago/papers/BSP_RT08.pdf)
15. **Physically Based Rendering (PBRT)**: Pharr, M., Jakob, W., & Humphreys, G. (4th ed. 2023). *Primitives and Intersection Acceleration*. [pbr-book.org](https://pbr-book.org/4ed/Primitives_and_Intersection_Acceleration/Further_Reading)
16. **BVH Quality Beyond SBVH**: Bikker, J. (2025). *BVH Quality Beyond SBVH*. [OMPF2 Blog](https://jacco.ompf2.com/2025/05/20/bvh-quality-beyond-sbvh/)
17. **Learned Tree Subdivision Hierarchies**: (2024). *A Neural Builder for Spatial Subdivision Hierarchies*. Springer Visual Computer. [Springer Link](https://link.springer.com/article/10.1007/s00371-023-02975-y)

---

## 7. Standard 3D Test Geometry

| Model Name | Description & Triangles | Primary Benchmark Use Case | Source |
|---|---|---|---|
| **Stanford Bunny** (project target mesh) | Decimated: 2,503 vertices / 4,968 triangles (full-resolution scan: ~69,451 triangles); positions only, +Y up. Local copy: `external/3d/bunny.obj.txt` | Classic non-convex benchmark illustrating multiple valid view-dependent slices (horizontal vs vertical). Canonical NOSP ground-truth mesh. | Stanford University Computer Graphics Laboratory; decimated copy from [Matthew Fisher's mesh collection](https://graphics.stanford.edu/~mdfisher/Data/Meshes/bunny.obj) |
| **Cornell Box** | Simple interior room with cubes | Occlusion culling and traversal depth verification. | Cornell University Program of Computer Graphics |
