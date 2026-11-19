# Plan: idea 75's recipe on a wider mesh set (idea 78)

**Plan Status:** Done 2026-11-09: **FAIL 20/25**.

**Source:** the owner's goal of 2026-11-09, owner rounds 16 and 17. Backlog: `wider-mesh-root-bvh-idea`, and `mesh-test-set`. Folder: `playground/78_root_bvh_wider_meshes/`.

## 1. Why

Idea 75 passed on nine meshes. This idea re-tests the same recipe on 24 meshes from Objaverse 1.0 and one generated uneven-detail scene, under round 16's stricter bar.

## 2. Gate (declared before any code or run)

for every mesh measured, at least 20 meshes, on the held-out unseen directions (cap_holdout): pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost below more than half of the measured panel members, and pooled cost below both bvh-index and the better of the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each chosen on training views only), on the same views and rays.

GateSpec: every `mesh`, at least 20 units, `model_scored=False`. Row criteria: `ratio_vs_sah < 1`, `ci_upper < 1`, `panel_beaten_fraction > 0.5`, `ratio_vs_bvh_index < 1`, `ratio_vs_best_fixed < 1`. Interleaved is reported, not gated.

## 3. Recipe (fixed before any run)

| Item | Value |
|---|---|
| Meshes | the 24 in `external/downloads/objaverse/manifest.json`, copied to `configs/meshes.json` with their sha256, plus `uneven_detail_scene` |
| Attribution | `external/downloads/objaverse/ATTRIBUTION.md` is copied to the idea's `configs/ATTRIBUTION.md`. Meshes are never committed |
| Uneven-detail scene | generated deterministically by the flow into the output folder: `external/3d/bunny.obj.txt`, with its diagonal D, centred on a floor of 800 triangles (20 x 20 quads) of side 40 D, with four walls of 2 triangles each, height 2 D, open on top. Sha256 recorded |
| Views | idea 72's recipe: `nosp_datagen`, 240 directions, seed 1337, radius scales 0.4,0.6,1,2,4,8, rays 64, through the shared dataset cache with a tag holding the first 8 digits of the mesh sha256; poses from `--dump-poses` with the same options |
| Panel | `playground/72_baseline_panel/scripts/baseline_panel.py` `panel_run`, both configs, called and never edited |
| Joined trees | `build-variants/x75/bin/nosp_x75_root_bvh.exe`, idea 75's tool, called and never edited: `--rays 64 --bucket 4 --bins 16 --ct 1 --ci 1.2` |
| Split and selection | as idea 75: `make_splits(..., "cap_holdout")`, `priced = np.where(isfinite(joined), joined, plain[:, None])`, `knn_core.tune` and `fit_predict`, a rejected pick costing plain bvh-index |
| Mesh data | a local loader builds `bar_core.MeshData` from the idea's own dataset and poses, then calls `bar_core.bar_row`, `inner_cap_rows` and `interleaved_rows`. The panel passed to `bar_row` is this idea's own, masked by the cap rows |
| Parity | plain bvh-index from idea 75's tool equals the panel's bvh-index within 1e-6 of pooled cost; default SAH equals `sahCost` within 0.001 pooled, else `StepFailed` for that mesh |
| Skip rule | a mesh projected over 2 hours, by linear scaling in triangles from the previous mesh's measured seconds (datagen, tool and panel projected separately, as idea 72), is recorded as skipped with the evidence. Disk stop below 5 GB |
| Order | cheapest first, by triangles |

Fixed-plane arms: `best constant over SAH trees` is the single `costVector` cell with the lowest pooled cost over training views, rejected cells costing SAH; `best static root over bvh-index` is the single joined-tree plane with the lowest pooled cost over training views, a rejected plane costing plain bvh-index. `ratio_vs_best_fixed` divides by the lower of the two pooled costs on the cap.

## 4. Reported, not gated

Per mesh and per category (lowpoly, interior, clutter, thin, architecture, organic, generated): best constant, oracle over SAH trees, oracle over joined trees, rank against every panel member, the result against the best member, ratio to plain bvh-index, per-shell ratios, interleaved ratios, a not-charged row, and the skipped list.

Quick mode: the three cheapest meshes, never a verdict.

## 5. Limits

Tags select the categories roughly, so the category labels are approximate. Counted cost only. All views are exterior. [ambigious] [need revision]

## 6. Execution log

Old verdict: none. New verdict: **FAIL 20/25** under round 16's stricter bar. Cost / default SAH on the cap is below 1 on 24 of 25 meshes (0.119 to 0.983), and the CI upper end is below 1 on those 24. Five meshes fail: lowpoly_100ca2e9 (1.0023 vs SAH), and four that beat SAH but not a stronger check, namely lowpoly_08f98aac, thin_de99909c and interior_64566aa3, which miss the best fixed plane by 0.1 to 0.3 %, and uneven_detail_scene, which ties plain bvh-index because every pick was a rejected plane. Counted cost only. Path: `playground/_output/78_root_bvh_wider_meshes/full/verdict.json`. Final: not to be re-run for a different result.
