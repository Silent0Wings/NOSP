# NOSP Dependencies & Asset Registry (`.agents/dependencies.md`)

> **DEPENDENCY & ASSET DIRECTIVE**
> This registry tracks all third-party C++ libraries, Python training environments, pre-trained neural models,
> and canonical 3D meshes utilized by the NOSP engine. All documentation must be authored in English.

---

## 1. Third-Party C++ Libraries (`external/` & CMake)

| Dependency | Location / Fetch Mode | Version / Tag | Purpose |
|---|---|---|---|
| **Raylib** | FetchContent (root `CMakeLists.txt`) | `debc1f6b1f86ca12119824f15974758d2d875394` (6.5-dev) | Window management, OpenGL 3.3 abstraction, `DrawMeshInstanced`, math primitives. |
| **ONNX Runtime C++** | `external/onnxruntime` | 1.30.0 (fetched by scripts/setup/setup_dependencies.ps1) | Low-latency CPU/DirectML neural inference engine (`Ort::Env`, `Ort::Session`). |
| **attcs/Octree** | `external/Octree` (include: `external/Octree/include`, `external/Octree/single_include`) | `082c9304ea477a7f723e53b3d90f4106717d4ca8` (commit) | High-performance OrthoTree octree baseline adapter (`OctreeIndex`). |
| **madmann91/bvh** | `external/bvh` (include: `external/bvh/src`) | `ad9f7ee3fa54014cef8e789a8d45a3c2e7a117d0` (commit) | Fast SAH BVH builder and linear traversal baseline (`BVHIndex`). |
| **sparse_spatial_hash** | `external/sparse_spatial_hash` (include: `external/sparse_spatial_hash/include`) | `dc16ac17c8fc0ec3e59dc739da390c63e7431b83` (commit) | Uniform grid spatial hashing baseline (`UniformGridIndex`). |
| **Indexicon** | `external/Indexicon-Spatial-Library-main` (include: `external/Indexicon-Spatial-Library-main/indexes`) | `1cb460953bc2af4967db8d398af8a20ff71f552e` (commit) + local `FixedVector` guard patch | Single-file spatial templates (`KDTree`, `Quadtree`, `RTreeMBR`). |
| **tinybvh (jbikker)** | `external/tinybvh` | `53076ad6` (commit, abbreviated) | Binned-SAH BVH ray-query backend (`TinyBVHIndex`, `sbvh-ray-cost-baseline`). |
| **nlohmann/json** | `external/nlohmann/json.hpp` | v3.11.3 (single header, SHA-256 pinned) | Config parsing, pose serialization, and manifest input/output. |
| **Google Benchmark** | FetchContent (`nosp_benchmark`) | v1.8.3 | Headless microbenchmark runner and metrics collection. |
| **Tracy Profiler** | FetchContent (opt-in, `NOSP_ENABLE_TRACY=ON`) | v0.11.1 | Zero-overhead CPU/GPU frame profiling and timeline inspection. |

**Pin notes** (these mirror `scripts/setup/setup_dependencies.ps1`; `scripts/setup_dependencies.ps1` is a thin wrapper; a pin change must be made in both places):

- The header-only libraries (Octree, bvh, sparse_spatial_hash, Indexicon) are pinned to the upstream HEADs they were restored at on 2026-10-11. Their original revisions were never recorded, so they are not verified originals.
- **Indexicon local patch (not upstream):** upstream HEAD redefines `FixedVector` when `rtree_mbr.hpp` and `kdtree.hpp` are both included. The script wraps `FixedVector` in `rtree_mbr.hpp` with the `FIXED_VECTOR_DEFINED` guard. The patch is re-applied after every fresh clone and is recorded in `external/Indexicon-Spatial-Library-main/VENDOR.md`.
- **tinybvh:** the pin `53076ad6` is owner-confirmed (2026-11-05). It is the revision in `external/tinybvh/VENDOR.md` and the one every recorded tinybvh number used. It was `bfd3e819` until then, 24 commits older.
- **nlohmann/json:** SHA-256 `9bea4c8066ef4a1c206b2be5a36302f8926f7fdc6087af5d20b417d0cf103ea6`. The hash was taken from the restored local copy and is **not yet checked against the upstream release asset** (`https://raw.githubusercontent.com/nlohmann/json/v3.11.3/single_include/nlohmann/json.hpp`). A mismatch makes the script delete the file.
- Every checkout is detached at its pin. An existing checkout is never rewritten; the script only warns when HEAD differs from the pin.

---

## 2. Static 3D Test Meshes (`assets/models/` & `external/3d/`)

| Asset Name | Path | Format | Vertices / Triangles | Provenance / Notes |
|---|---|---|---|---|
| **Stanford Bunny** | `external/3d/bunny.obj.txt` | ASCII OBJ | 2,503 / 4,968 | **Canonical project mesh**. Loaded directly as OBJ (ignores `.txt` extension). Center $\approx (-0.016, 0.110, -0.005)$, $R \approx 0.1247$. SHA-256: `e4bfe098950c61c4...` |
| **Stanford Dragon** | `external/3d/dragon_res{1..4}.obj.txt` | ASCII OBJ | 5,205 / 11,102 (res4) up to 437,645 / 871,414 (res1) | High depth-complexity stress test. Git-ignored: install with `python scripts/fetch_dragon.py` (npm `stanford-dragon@1.1.1`, SHA-256 pinned); see `external/3d/DRAGON.md`. |
| **Test meshes** | `assets/models/`, `assets/canonical/` | OBJ | 192 to 3,936 triangles | In the repository; see `assets/models/README`. |
| **Crytek Sponza, Rungholt** | `external/downloads/crytek_sponza/`, `external/downloads/rungholt/` | OBJ | 262,267 / 6,704,264 triangles | McGuire Computer Graphics Archive; licence in each `unpacked/copyright.txt`. Full record: `external/dependency.md` section 6. |
| **Objaverse 1.0 meshes** | `external/downloads/objaverse/` | OBJ | Selected per category | `tools/meshes/fetch_objaverse.py` (own venv `build/objaverse_venv`); CC0 and CC-BY only, recorded in `manifest.json` and `ATTRIBUTION.md`. |
| **Diagonal Band Scene** | Procedural / `SceneGenerator` | Multi-instance | Variable ($1\text{k} - 100\text{k}$) | Synthetic non-orthogonal scene designed to test PCA-oriented splits. |

---

## 3. Neural Artifacts (`assets/neural/`)

| Artifact File | Model Target | Input Tensor | Output Tensor | Status |
|---|---|---|---|---|
| `nosp_model1_general.onnx` | Model 1 (Generalizer) | `camera_pose` `[batch, 7]` (raw pose; Fourier lift inside the graph) | `axis_logits` `[batch, 3]`, `split_offset`, `view_depth_distance`, `mode_logits` | Not shipped (no artifact in assets/neural yet) |
| `nosp_model2_lut.onnx` | Model 2 (Learned LUT) | `camera_pose` `[1, 28]` (Fourier features from PoseTensorEncoder; static batch 1) | `axis_offset` `[1, 4]` (axis softmax + offset), `view_depth_distance` `[1, 1]` | Active |
| `nosp_view_param_predictor.onnx` | View-conditioned parameter predictor (`ViewParameterPredictor`) | `input_features` `[batch, 30]` (dynamic batch) | `normal`, `offset` `[batch, 1]`, `split_prob` `[batch, 1]` | Shipped; written by `tools/training/view_parameter_predictor.py` (`--export-onnx`, default this path); read by `tests/neural/test_view_parameter_predictor.cpp`; no provenance stamp (`tests/lint/onnx_provenance_allowlist.txt`) |

---

## Local tree hashes (2026-11-05)

Taken on the owner's main machine, from the libraries as they sit in `external/` (git-ignored, so not in history). Each hash is the sha256 of the sorted lines `relative/path sha256-of-file`, skipping any `.git` folder. They show whether another machine has the same files. They don't prove a copy matches upstream, and nlohmann isn't compared with its release asset.

| Tree | Files | sha256 |
|---|---|---|
| `external/bvh` | 44 | `64c52b3377c7ad314b15388fa9d5e1916997e731c0476a6c428e57fd2f24117e` |
| `external/Indexicon-Spatial-Library-main` | 25 | `27494295d12205ed2201e29106311cb91af62ce7a9e64a2ecce1f7c69ce0105c` |
| `external/nlohmann` | 1 | `5647cdf815fd086913245a433cd9e6e98d1485780b966d4e230cf1580fe2fee3` |
| `external/Octree` | 135 | `d6e077babcc4d697886c29d7578b33911d414aef0a4704d98e2c497160314cc1` |
| `external/onnxruntime` | 31 | `3b96a83583447e59ae598a980cf74bcfe2ec997339b689ffe9f91e6f3853fa28` |
| `external/sparse_spatial_hash` | 58 | `4aafe854d0b71c90f8ec0434763115929ec15e74136eaeb82ce770c0c2fa04f3` |
| `external/tinybvh` | 8 | `f43dd407d564598a4b9c20569d0d21c93d648dd64bb59a1983c2afcb41719d63` |

## 4. Python Machine Learning Environment (`tools/training/`)

- Python version: $\ge 3.9$ (owner decision 2026-11-05: 3.9.13 is what the venv, CTest and every recorded run on the main machine use; training numbers aren't verified on newer versions)
- Exact versions are pinned in `tools/training/requirements.lock` (torch 2.8.0, numpy 2.0.2, onnx 1.19.1, onnxruntime 1.19.2, pytest 8.4.2). Never install into this venv; other environments are listed in `external/dependency.md` section 4.
- Minimum versions:
  - `torch >= 2.0.0`
  - `onnx >= 1.14.0`
  - `onnxruntime >= 1.16.0`
  - `numpy >= 1.24.0`
  - `pytest >= 7.0.0`
- Virtual environment: `tools/training/.venv/`

---

<!-- idea-docs-footer -->
## Ideas & Documentation

**Where the ideas are.** An "idea" is one experimental implementation we are running or building: its playground folder plus the project code that belongs to it (`.agents/AGENTS.md`, "What Idea Means").
- **Start here:** `doc/ideas/README.md` lists every idea with its status, integrity, document, folder and plan.
- **Idea folder and document:** `playground/NN_idea_name/` and its `README.md`, which opens with a generated card: abstract, formal declaration, status, links.
- **Run outputs:** `playground/_output/NN_idea_name/<mode>/`, including `verdict.json`.
- **Plan:** `.ignore/implementation/plan_<feature>.md`.
- **Backlog:** `.ignore/todo/todo.md`, its domain `todo_*.md` file, and `.agents/todo.md`.
- **Abstracts and families:** `doc/ideas/catalog.json`.
- **Binding rules:** `playground/PLAYGROUND_RULES.md`.

**If you plan something, document it in the right path.**
- Write the plan to `.ignore/implementation/plan_<feature>.md` and link it from its backlog entry, as the planning prompt requires.
- For a new idea, also state its declared gate in the plan and add a `**Playground:**` line naming `playground/NN_idea_name/` to the entry. Check `playground/` and the backlog for numbers already claimed by another session.
- Add the idea to `doc/ideas/catalog.json` when its folder is created, not before: the generator and the `ideas_docs_lint` test require a folder for every entry.
- Wire every new idea or variant into the idea graph (`playground/PLAYGROUND_RULES.md` rule 12): a variant names its parent in the first words of its one-line description (`Idea 99 rebuilt so ...`), a root names none; then run `tools/docs/build_idea_lineage.py` and commit `doc/ideas/lineage.json`, `lineage.puml` and `LINEAGE.md` with the idea (`tests/lint/test_idea_lineage.py` checks it).

**If you implement something, check the todo and update the documentation.**
- **Before starting:** read the entry in `.ignore/todo/todo.md`, its domain file and `.agents/todo.md`. Skip anything another session has marked as occupied, and reserve the entry you take.
- **When done:** update the plan status and tick the entries you finished. Add anything you found and did not fix to `.agents/todo.md`.
- **Documentation:** update `doc/ideas/catalog.json` if the idea's purpose, plans or backlog keys changed, and update the hand-written README text outside the card. Then run `tools/training/.venv/Scripts/python.exe -B tools/docs/build_ideas_docs.py`.
- **Never edit by hand:** `doc/ideas/README.md`, the idea cards, and the idea path list in `.agents/AGENTS.md` are generated.

**In this prompt:** if you add or change a dependency or asset for an idea, update this registry and note it in that idea's README, outside the card.
