# NOSP dependencies

Every third-party thing this project needs to build, run, train, document or test. Last checked 2026-11-09 against the build files and the installed environments.

Update this file when you add, remove or upgrade a dependency. The pins that are enforced live in the sources named in each section, and this file must agree with them.

`external/` is git-ignored except for what is force-added, so its contents are restored by `scripts/setup/setup_dependencies.ps1` and `scripts/fetch_dragon.py`.

## 1. C++ libraries in `external/`

Pinned in `scripts/setup/setup_dependencies.ps1`.

| Library | Source | Path | Pin | Licence | Used for |
|---|---|---|---|---|---|
| OrthoTree | https://github.com/attcs/Octree | `external/Octree` | `082c9304ea477a7f723e53b3d90f4106717d4ca8` | MIT | Octree backend |
| madmann91/bvh | https://github.com/madmann91/bvh | `external/bvh` | `ad9f7ee3fa54014cef8e789a8d45a3c2e7a117d0` | MIT | `bvh-index` backend |
| sparse_spatial_hash | https://github.com/queelius/sparse_spatial_hash | `external/sparse_spatial_hash` | `dc16ac17c8fc0ec3e59dc739da390c63e7431b83` | Boost 1.0 | Uniform-grid backend |
| Indexicon | https://github.com/psimatis/Indexicon-Spatial-Library | `external/Indexicon-Spatial-Library-main` | `1cb460953bc2af4967db8d398af8a20ff71f552e`, with a local patch | MIT | R-tree and kd-tree backends |
| tinybvh | https://github.com/jbikker/tinybvh | `external/tinybvh` | `53076ad6` (see `external/tinybvh/VENDOR.md`) | MIT | `tinybvh` backend |
| nlohmann/json | https://github.com/nlohmann/json | `external/nlohmann/json.hpp` | v3.11.3, sha256 `9bea4c8066ef4a1c206b2be5a36302f8926f7fdc6087af5d20b417d0cf103ea6` | MIT | JSON parsing |
| ONNX Runtime | https://github.com/microsoft/onnxruntime | `external/onnxruntime` | v1.30.0, win-x64 prebuilt | MIT | C++ inference |
| raygui | https://github.com/raysan5/raygui | `external/raygui/raygui.h` | tag `5.0` (commit `020a61be`), single header | zlib | GUI of nosp_app |

## 2. C++ libraries fetched by CMake

Pinned in the root `CMakeLists.txt`.

| Library | Source | Pin | Enabled by |
|---|---|---|---|
| raylib | https://github.com/raysan5/raylib | `debc1f6b1f86ca12119824f15974758d2d875394` (6.5-dev) | always |

raylib is built for **OpenGL 4.3** (`OPENGL_VERSION 4.3` in the root `CMakeLists.txt`; owner, 2026-11-21, decisions item 231; before: raylib's default, OpenGL 3.3). The runnable winners in `nosp_app` need compute shaders, shader storage buffers and indirect draws, which rlgl exposes only with 4.3. The few GL calls rlgl lacks (indirect multi-draw, memory barrier, GPU timers, texture compare mode) are loaded in `src/render/gl/GlApi.cpp`. Needs a GPU and driver with OpenGL 4.3 or newer.
| Google Benchmark | https://github.com/google/benchmark | v1.8.3 | `NOSP_BUILD_BENCHMARKS=ON` |
| Tracy | https://github.com/wolfpld/tracy | v0.11.1 | `NOSP_ENABLE_TRACY=ON` |

## 3. Build tools

| Tool | Version | Used for |
|---|---|---|
| MSVC | 19.44.35229 (Visual Studio 2022 Community) | the canonical `build/`, and idea-local tools |
| VS-bundled CMake and Ninja | CMake 3.31.6 | configure and build |
| MinGW-Builds GCC | 14.2.0, `C:\mingw64` | the local CI stand-in |
| Git | 2.49.0 | source control |
| GitHub CLI | 2.103.3 | releases and issues; GitHub CI is no longer checked (owner, 2026-11-09) |
| RenderDoc | 1.47, 64-bit MSI from https://renderdoc.org/stable/1.47/RenderDoc_1.47_64.msi (signed by Baldur Scott Karlsson; installer sha256 `240E12535DD52C44E05BC134526BBB7E06390AE8E1FBA8104E881C9998397725`), installed at `C:\Program Files\RenderDoc` (owner, 2026-11-21) | optional, not needed to build: GPU frame captures to check draw and instance counts (`renderdoccmd`, its Python API; the in-app hook `src/benchmark/RenderDocHook.cpp`; captures under `.ignore/benchmark_results/renderdoc_2026-11-21/`) |

## 4. Python environments

Never install anything into `tools/training/.venv`. Each environment below is separate.

| Environment | Python | Pinned by | Main packages |
|---|---|---|---|
| `tools/training/.venv` | 3.9.13 | `tools/training/requirements.lock` (40 lines) | torch 2.8.0, numpy 2.0.2, onnx 1.19.1, onnxruntime 1.19.2, matplotlib 3.9.4, pillow 11.3.0, protobuf 6.33.6, pytest 8.4.2 |
| `build/report_venv` | 3.9.13 | not pinned | matplotlib 3.9.4, numpy 2.0.2, pandas 2.3.3, pillow 11.3.0 |
| `build/objaverse_venv` | 3.9.13 | `tools/meshes/fetch_objaverse.py` header | objaverse 0.1.7, trimesh 4.12.2, numpy 2.0.2, pandas 2.3.3 |

## 5. Documentation and report tools

| Tool | Version | Used for |
|---|---|---|
| Java (Eclipse Adoptium) | 21.0.4 | PlantUML |
| PlantUML | MIT build 1.2026.5, `.agents/skills/plantuml/` | diagrams |
| MiKTeX `latexmk` | 4.88 | the PDF reports |
| Node.js | 24.14.0 | `.ignore/scripts/critical-path.mjs` |

## 6. Meshes used by runs

| Mesh | Path | Triangles | Source | Licence |
|---|---|---:|---|---|
| Stanford Bunny | `external/3d/bunny.obj.txt` | 4,968 | https://graphics.stanford.edu/~mdfisher/Data/Meshes/bunny.obj | Stanford 3D Scanning Repository terms, research use |
| Stanford Dragon | `external/3d/dragon_res{1..4}.obj.txt` | 11,102 (res4) to 871,414 (res1) | `scripts/fetch_dragon.py`, see `external/3d/DRAGON.md` | Stanford 3D Scanning Repository terms, research use |
| Test meshes | `assets/models/`, `assets/canonical/` | 192 to 3,936 | in the repository, see `assets/models/README` | see that file |
| Crytek Sponza | `external/downloads/crytek_sponza/` | 262,267 | McGuire Computer Graphics Archive | see its `unpacked/copyright.txt` |
| Rungholt | `external/downloads/rungholt/` | 6,704,264 | McGuire Computer Graphics Archive; not measured, projected over 2 hours | see its `unpacked/copyright.txt` |
| Objaverse 1.0 meshes | `external/downloads/objaverse/` | selected per category | `tools/meshes/fetch_objaverse.py`, recorded in `manifest.json` and `ATTRIBUTION.md` | CC0 and CC-BY only, per object |

Downloaded but unused: Hairball (no licence file; do not use) and an Embree shallow clone (`external/downloads/embree`, Apache 2.0).

## 7. Binaries that recorded verdicts depend on

Do not delete or rebuild these. `build/` must not be rebuilt without re-running what it invalidates, because verdicts record the hashes.

| Binary | Built from |
|---|---|
| `build/bin/*.exe` and `build/nosp_core.lib` | the root CMake project (Release, MSVC) |
| `build-variants/x72/bin/nosp_x72_lbvh.exe` | `playground/72_baseline_panel/cpp/` |
| `build-variants/x74/bin/nosp_x74_avgcost.exe` | `playground/74_averaged_soft_classifier/cpp/` |
| `build-variants/x75/bin/nosp_x75_root_bvh.exe` | `playground/75_root_split_bvh_index/cpp/` |
| `build-variants/x77/bin/nosp_x77_timer.exe` | `playground/77_root_bvh_timing/cpp/` (idea 77's verdict records it) |

## 8. Inconsistencies

None. The five found on 2026-11-09 were corrected in `DEPENDENCIES.md` and `.agents/dependencies.md`.
