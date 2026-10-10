# Plan: Selective Integration of Engine Snapshots into the NOSP Architectural Report

## 1. Executive Summary & Audit of Available Snapshots

A comprehensive scan of the repository uncovered 35+ high-fidelity ($1280 \times 720$) Raylib runtime snapshots and dashboard captures produced by example demonstrator runs in `build/examples` and `.ignore/benchmark_results/example_snapshots/`, as well as recent telemetry captures in `tools/dashboard/snapchots/`:

| Source Category | File / Path | Resolution | Subject / Rendered Content |
|---|---|---|---|
| **Interactive Dashboard** | `tools/dashboard/snapchots/Screenshot 2026-10-10 151916.png` | $2802 \times 1424$ | Multi-Distance Onion Dashboard (Concentric 3D shells + Polar validity radar) |
| **Spherical Camera Rig** | `.ignore/.../E02_nosp_ex_fibonacci_orbit/e02_fibonacci_orbit_step33.png` | $1280 \times 720$ | Fibonacci orbit camera rig & spherical sampling around Stanford Bunny |
| **Camera Ray Casting** | `.ignore/.../E03_nosp_ex_camera_rays/e03_camera_rays_step129.png` | $1280 \times 720$ | Frustum ray grid ($16 \times 16$) intersecting bunny triangles in Raylib |
| **View Slicing Gallery** | `.ignore/.../E07_nosp_ex_split_gallery/split_gallery_step15.png` | $1280 \times 720$ | View-depth candidate sweep with 19 slab planes and headroom HUD |
| **Oriented Split Plane** | `.ignore/.../demo_scenedraw_parity/base/orientedsplit.png` | $1280 \times 720$ | 3D free-oriented bounding box split plane with sub-box visualization |
| **Neural Rebuild Engine** | `.ignore/.../E10_nosp_ex_inference_rebuild/inference_rebuild_step35.png` | $1280 \times 720$ | Live ONNX Runtime inference & zero-allocation BVH tree rebuild |
| **Instanced Culling HUD**| `.ignore/.../E11_nosp_ex_instance_culling/instance_culling_step23.png` | $1280 \times 720$ | Instanced mesh frustum/AABB culling submission loop in Raylib |
| **Backend Comparison**   | `.ignore/.../E12_nosp_ex_compare_backends/compare_backends_step25.png` | $1280 \times 720$ | Fair oracle comparison HUD (BruteForce vs. BVH vs. Uniform Grid) |
| **Empirical Gradient**   | `playground/_output/10_.../full/03_plots/gradient_W_cull_d0.png` | $640 \times 480$ | Measured partitioner gradient response curve across camera angles |

---

## 2. Guiding Rules & Selection Criteria

1. **Selective, High-Value Insertion (Skip by Default):**
   - Each idea currently has an architectural PlantUML diagram.
   - Do **NOT** force a snapshot into every idea; only insert where a real engine run provides direct, empirical confirmation of that specific idea's hypothesis.
   - Ideas without a 1:1 example match (**Ideas 01, 03, 05, 06, 07, 08, 09, 12, 16, 17**) remain focused on their PlantUML blueprint and metrics.
2. **Layout Integrity & Zero Spillover:**
   - When inserting a snapshot alongside an idea, format it cleanly (either as a side-by-side subfigure with the PlantUML diagram or as a balanced 2-panel figure) to preserve page boundaries and avoid orphan text blocks.
3. **Asset Organization:**
   - Copy selected snapshots into `doc/repport/figures/snapshots/` with standardized naming so `repport_1.tex` has deterministic relative paths.

---

## 3. Proposed Snapshot Placement Matrix

| Section / Idea | Target File in `doc/repport/figures/` | Caption / Visual Rationale | Action |
|---|---|---|---|
| **Section 1.1** (Dual Pipelines & Ray Harness) | `e03_camera_rays_step129.png` | Raylib camera frustum ray grid testing triangles on canonical bunny | **INSERT** |
| **Section 1.2** (The Onion Topology & Stability) | `onion_dashboard_inspector.png` | Interactive multi-distance concentric shells & polar radar from dashboard | **INSERT** |
| **Idea 00** (Origin Blueprint) | *Already contains `origin_design_intent.png`* | Authoritative 4-panel design intent | **SKIP** (Keep clean) |
| **Idea 01** (Axis Split Model 1) | — | Only has synthetic axis logits | **SKIP** |
| **Idea 02** (View-Depth Shift) | `e07_split_gallery_viewdepth.png` | View-depth candidate sweep ($19$ slabs) from `nosp_ex_split_gallery` | **INSERT** |
| **Idea 03** (Camera-Frame Triad) | — | Retain clean PlantUML screen basis triad | **SKIP** |
| **Idea 04** (Free-Oriented Family) | `orientedsplit_3d_bunny.png` | Real 3D continuous normal plane cutting bunny with sub-box bounds | **INSERT** |
| **Ideas 05–09** (PCA, Multi-Level, Asym, Joint, Recursive) | — | Retain clean PlantUML diagrams; no direct single-stage example | **SKIP** |
| **Idea 10** (Partitioner Gradient Whole-View) | `gradient_W_cull_d0.png` | Empirical measured loss gradient curve across orbit trajectory | **INSERT** |
| **Idea 11** (Mesh Chunk Culling) | `e11_instance_culling_hud.png` | Instanced frustum/AABB culling submission loop from `nosp_ex_instance_culling` | **INSERT** |
| **Idea 12** (Frustum Cells) | — | Retain clean PlantUML frustum grid diagram | **SKIP** |
| **Idea 15** (Model 2 Learned LUT) | `e10_inference_rebuild_hud.png` | Runtime ONNX inference and zero-allocation BVH rebuild from `nosp_ex_inference_rebuild` | **INSERT** |
| **Ideas 16–17** (Parameter Predictor, Cross-Mesh) | — | Retain clean PlantUML diagrams | **SKIP** |
| **Section 3** (Comparative Tournament) | `e12_compare_backends_hud.png` | Real engine backend comparison (BruteForce Oracle vs. BVH vs. Grid) | **INSERT** |

---

## 4. Execution Steps

1. **Step 1: Asset Preparation:**
   - Create `doc/repport/figures/snapshots/`.
   - Copy and optimize the 7 selected images from `.ignore/benchmark_results/`, `tools/dashboard/`, and `playground/_output/`.
2. **Step 2: LaTeX Layout Integration:**
   - Update `doc/repport/repport_1.tex`:
     - Embed `e03_camera_rays_step129.png` in Section 1.1.
     - Embed `onion_dashboard_inspector.png` in Section 1.2.
     - Add paired side-by-side or stacked figures for Ideas 02, 04, 10, 11, and 15.
     - Embed `e12_compare_backends_hud.png` above Table 1 in Section 3.
3. **Step 3: Compilation & Visual Verification:**
   - Run `python doc/repport/script/render_report.py`.
   - Verify with PyMuPDF rendering to confirm zero page spills, clean figure margins, and proper caption numbering.
