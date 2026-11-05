# NOSP Design Intent (`design_intent.md`)
> **Status:** Authoritative · **Owner:** project author · **Last updated:** 2026-10-06
> **Purpose:** Records *what the project is meant to be*. The specs, plans, and todo entries describe *how* to build it, and must stay consistent with this file.

---

## 1. Source of Intent: The Model / View Figure

The author's intentions are captured in the four-panel figure `Untitled.png` and its panel-by-panel descriptions in [.ignore/Model view/](file:///c:/Users/silent/Github/NOSP-/.ignore/Model%20view/README.md). The image itself stays in the COMP490 repository (`COMP490/model view/Untitled.png`).

| Panel | What it fixes as intent | Description document | Status |
|---|---|---|---|
| Combined figure | How the four ideas fit together | [00_combined_overview.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Model%20view/00_combined_overview.md) | ✅ Authoritative |
| ① Pipeline | Baseline (one static slice → test) vs. ours (n slices, one per viewpoint → train → inference → test), both feeding one **compare** | [01_pipeline_baseline_vs_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Model%20view/01_pipeline_baseline_vs_solution.md) | ✅ Authoritative |
| ② Orbit camera rig | Cameras on a sphere around the object; **every viewpoint is measured** and gets its own optimal partition | [02_orbit_camera_viewpoint_sampling.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Model%20view/02_orbit_camera_viewpoint_sampling.md) | ⚠ **Concept authoritative; sampling layout superseded** (see §2) |
| ③ Bunny splits | The same mesh with the same algorithm admits different valid splits; which one is best depends on the view | [03_bunny_view_dependent_splits.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Model%20view/03_bunny_view_dependent_splits.md) | ✅ Authoritative |
| ④ Model 2 vs. Model 1 | One pose → split interface, two training goals: memorize (LUT, hopefully filling missing views) vs. generalize | [04_model1_vs_model2.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Model%20view/04_model1_vs_model2.md) | ✅ Authoritative |

### 1.1 Precedence rules
1. **Intent beats specification.** If a spec, plan, or todo entry contradicts the *concept or flow* of a figure panel, the figure wins and the document must be corrected.
2. **Description corrections beat figure labels.** The description documents flag drawing slips (for example, "Three" splits when two are drawn, and axis labels that contradict the plane names). Those corrections are the intent; the slip is not.
3. **Exception: viewpoint sampling (§2).** Panel ②'s latitude-ring layout is **not** the intended sampling method.
4. **Specs own the details the figure leaves open**: cost metric, feature vector, tensor names, offset ranges. These are frozen through `spec-contract-reconciliation` in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md).

### 1.2 Intent obligations derived from the figure
- **Fair comparison (①):** both pipelines end in the *same* `test` and feed one `compare`, which means one shared harness, identical views, and identical metrics.
- **One slice per viewpoint (①, ②):** ground truth is generated per view, by measurement, not by heuristic.
- **Non-unique optima are expected (③):** several splits can be valid for a view, so training and evaluation must tolerate near-ties (`cost-aware-loss`, `full-cost-vector-export`).
- **Model 2 gap-filling is a stated hope (④):** Model 2's accuracy on *unseen* views between memorized ones must be **measured and reported** (`model2-learned-lut` → `off-trajectory-probe`), not assumed to be poor.

### 1.3 Measured status of the view-aligned root-split hypothesis (2026-10-06)

> Evidence: `.ignore/benchmark_results/view_depth_root_plane_report.md` (CTest `bunny_view_depth_headroom`, 137,057 checks, 0 failures; three real meshes, per-mesh oracle parity, degenerate roots excluded from both families).

Panel ③'s third cut — a front/back plane orthogonal to the view axis — was carried as a *hypothesis that a view-aligned root split can beat a world-axis root split*. **Measured on all three real meshes in this repository, the hypothesis is NOT supported:**

| Mesh (root family vs best world-axis root, 3 axes × 19 offsets) | box tests (mean) | composite cost (mean) |
|---|---|---|
| Stanford Bunny (48 poses) | **−5.52%** | −4.64% |
| Elongated diagonal beam (16 poses) — the mesh built for oriented splits | **−10.13%** | −12.50% |
| Stacked plates, high depth complexity (16 poses) | **−7.28%** | −0.94% (median +8.22%) |

> **Correction (2026-11-05, added with the owner's permission):** the table above quotes numbers from before the `forced-root-child-order-bias` builder fix, so don't cite them. Under the fixed builder, the best view plane costs more composite cost than the best world axis on every mesh: bunny +3.9 %, elongated beam +9.0 %, stacked plates +12.6 %. The conclusion stands: view-aligned roots do not beat world-axis roots. Current figures, with box-test counts: `.ignore/benchmark_results/view_depth_root_plane_report.md`, section 3 (c). Other statements in this section may also quote pre-fix figures; that report takes precedence.

- **The plane itself is the dominant cause.** On the elongated beam the view family's own 19 candidates span only 13.7% yet its best trails the axis family by 11.8% composite cost, while the axis family matches the *unconstrained* SAH root within 0.3%. The deficit survives a log-spaced in-band sweep fix (76→0 degenerate candidates), so it is not the sweep's empty-AABB waste.
- **The one positive cell is guard-tainted:** stacked-plates top quartile, +8.65% mean composite cost (4/4 poses) — but all four winners are sliver planes that the production `ValidateSplit` 5% guard would refuse (worst-side 2.1–3.1%); under the guard-respecting log sweep the cell disappears (−8.93%).
- **What stays authoritative:** panel ③'s core claim — *which split is best depends on the view, and optima are non-unique* — is untouched by this measurement; the bunny's own candidate spread (41%) versus the ≤6% family gap confirms root identity is largely washed out by SAH recursion. What is retired is the stronger reading that the view-aligned **root** plane should beat world-axis roots on traversal cost. If a view-aligned cut is ever to win, it must be justified on grounds other than root-level traversal reduction (e.g. front-to-back ordering, early-Z), which this harness does not measure.

---

## 2. Superseded: Panel ② Sampling Layout → Fibonacci Lattice + Repulsion Relaxation

| | Panel ② (original sketch) | **Current method (intended)** |
|---|---|---|
| Layout | Viewpoints (✕) on discrete latitude rings plus the poles | Fibonacci sphere lattice, refined by 50–100 annealed repulsion (Thomson/Tammes) steps |
| Coverage | Over-samples the poles, under-samples between rings | Near-uniform area per sample, maximized minimum spacing |
| Collinearity | Points lie on circular paths, so the network can overfit rings | Non-collinear, so the network must interpolate in every direction |
| Determinism | — | Deterministic from N (+ seed for relaxation) |
| Spec | — | [camera_viewpoint_sampling.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Camera%20sampling/camera_viewpoint_sampling.md) §2.1–§3 |

**What panel ② still defines (kept as intent):** a single bounding sphere around the object; every camera looks at the object's center; viewpoints cover **both hemispheres and the poles**; **metrics are collected at every viewpoint** to pick that view's optimal partition. Separately from the sampled set, continuous **orbit paths** (rings, helices) are still generated for trajectory replay, Model 2 training, and the smoothness loss (`camera-orbit-generator` → `trajectory-mode`).

---

## 3. Target Mesh: Stanford Bunny (Canonical Asset)

| Property | Value |
|---|---|
| Source URL | <https://graphics.stanford.edu/~mdfisher/Data/Meshes/bunny.obj> (Matthew Fisher's mesh collection; a decimated version of the Stanford 3D Scanning Repository bunny) |
| Local path | `external/3d/bunny.obj.txt` |
| Format | ASCII Wavefront OBJ, CRLF line endings; `v` and `f` records only (**no normals, no UVs**); all faces are triangles with 1-based indices |
| Size | **2,503 vertices · 4,968 triangles** (the full-resolution scan has ~69k triangles; this is the decimated variant) |
| Up axis | **+Y** (y ∈ [0.0333, 0.1870]), which matches Raylib's Y-up convention |
| AABB extents (x, y, z) | 0.1552 × 0.1537 × 0.1204 |
| AABB center | (−0.0168, 0.1102, −0.0015) |
| Bounding-sphere radius `R = ½‖b_max − b_min‖` | 0.1247 |
| SHA-256 (prefix) | `e4bfe098950c61c4` |

### 3.1 Handling notes
- **The `.txt` extension is deliberate**: the repository `.gitignore` ignores `*.obj` (compiled object files on MSVC). Raylib's `LoadModel` dispatches on the file extension, so **it will not recognize `.obj.txt`**. The NOSP loader (`mesh-asset-pipeline` → `headless-load-path`) must parse this file directly as OBJ, ignoring the extension.
- **Not version-controlled:** `external/*` is git-ignored. `scripts/setup_dependencies.ps1` should download it from the source URL to this path and verify the SHA-256 above.
- **No normals:** compute face normals at load if lighting needs them. Slicing and traversal only need positions.
- **Small world-space scale (R ≈ 0.125):** normalize the mesh to a unit bounding sphere at load, or scale the camera distance, near plane, and epsilons by `R`. Fixed absolute epsilons tuned for unit-scale scenes will misbehave.
- **Axis naming for panel ③** in this file's frame: the horizontal cut (Split A) is the **XZ plane, normal +Y**; the vertical left/right cut (Split B) is the **YZ plane, normal +X**.
