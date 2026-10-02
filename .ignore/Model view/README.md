# Model / View Figure Descriptions (Design Intent)

This directory holds the panel-by-panel descriptions of the author's model/view figure (`Untitled.png`, kept in the COMP490 repository at `COMP490/model view/Untitled.png`). **These documents are the authoritative statement of NOSP's design intent.** Precedence rules and the single exception live in [design_intent.md](../design_intent.md).

---

### Core Documents

0. [00_combined_overview.md](00_combined_overview.md)
   - **Scope**: The composite figure: layout, reading order, cross-panel consistency, and file properties (transparent background; flatten on white before reuse).
   - **Intent status table**: Which panels are authoritative and which part is superseded.

1. [01_pipeline_baseline_vs_solution.md](01_pipeline_baseline_vs_solution.md) — ✅ Authoritative
   - **Experiment design**: The baseline (one static slice → test) vs. our solution (n slices, one per viewpoint → train models → inference → test), both feeding one `compare`.
   - **Binding implications**: A shared test harness, identical views, and identical metrics.

2. [02_orbit_camera_viewpoint_sampling.md](02_orbit_camera_viewpoint_sampling.md) — ⚠ Concept authoritative, layout superseded
   - **Kept**: A bounding sphere around the object, cameras aimed at its center, full-sphere coverage, and metrics collected at every viewpoint.
   - **Superseded**: The latitude-ring ✕ layout is replaced by a Fibonacci lattice + repulsion relaxation ([camera_viewpoint_sampling.md](../Camera%20sampling/camera_viewpoint_sampling.md)).

3. [03_bunny_view_dependent_splits.md](03_bunny_view_dependent_splits.md) — ✅ Authoritative (with the label corrections in §3)
   - **Concept**: The same mesh and the same algorithm admit different valid splits; the best one depends on the view.
   - **Asset**: The real target mesh, `external/3d/bunny.obj.txt` (2,503 vertices / 4,968 triangles, +Y up).

4. [04_model1_vs_model2.md](04_model1_vs_model2.md) — ✅ Authoritative
   - **Model 1**: Generalizes the optimal split to every viewpoint.
   - **Model 2**: An overfit lookup table that may also fill in missing views. That capability must be measured.

---

> **Sync note:** the originals also exist in the COMP490 repository (`COMP490/model view/0*.md`). Edit them **here**; this copy is the one the NOSP specs and tracker reference.
