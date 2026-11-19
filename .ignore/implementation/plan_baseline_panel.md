# Plan: baseline panel on varied meshes (idea 72)

**Plan Status:** Done 2026-11-09: **PASS 9/9** (full run finished 2026-11-09T05:41:18Z).

**Source:** the owner's goal of 2026-11-08 and round 13 of `.ignore/owner_decisions.md`. Backlog: `mesh-and-baseline-diversity` (`mesh-test-set`, `add-missing-partitioners`, `baseline-panel`). Folder: `playground/72_baseline_panel/`.

## 1. Why

Most ideas ran on the bunny against one SAH. The audit showed that `flatbvh-sah` is weak and that the room for gain varies about fivefold across meshes. This idea measures a panel of partitioners on a varied mesh set, on the same views and rays, so new gates can compare against more than one SAH. It makes no claim that any method is faster. Recorded verdicts stand; this applies to new gates only.

## 2. Gate (declared before any code or run)

for every mesh measured, at least 8 meshes: every countable panel member has a counted cost on every view, on the same poses and rays; the default SAH tree counted here reproduces the dataset's sahCost (pooled ratio within 0.001 of 1, worst view within 0.01 of 1); and the LBVH tool's own flatbvh-sah column equals nosp_structsel's within 1e-6 of the pooled cost.

This is a measurement check, not a performance claim. Which member is best per mesh is reported, never gated.

GateSpec: every `mesh`, at least 8 units, `model_scored=False`. Row criteria: `members_missing_views == 0`, `default_sah_pooled_error <= 0.001`, `default_sah_worst_view_error <= 0.01`, `flatbvh_tool_pooled_error <= 1e-6`, where each error is the absolute difference from 1 of the ratio.

## 3. Recipe (fixed before any run)

| Item | Value |
|---|---|
| Meshes, cheapest first | high_depth_complexity (192), elongated_diagonal (260), ellipsoid_cluster (720), curved_torus (768), suzane_lvl_1 (1968), bunny (4968), dragon_res4 (11102), dragon_res3 (47794), crytek_sponza, rungholt |
| Mesh paths and sha256 | in `configs/panel.json`; the downloaded meshes are in `external/downloads/<name>/unpacked/`, git-ignored, never committed |
| Views | `nosp_datagen`: 240 directions, seed 1337, radius scales 0.4,0.6,1,2,4,8, rays 64, through the shared dataset cache; poses from `nosp_datagen --dump-poses` with the same options |
| Config A (idea 14's) | `nosp_structsel --no-nosp-oracle --rays 64 --bucket 8 --depth 12 --bins 16 --ct 1 --ci 1.2` |
| Config B (default SAH's) | the same with `--bucket 4 --depth 48`; here the `flatbvh-sah` column is the default SAH tree |
| LBVH | new tool `nosp_x72_lbvh` in `cpp/`, run at both configs |
| Panel table | default SAH (B), flatbvh-sah (A), tinybvh, bvh-index, uniform-grid, rtree, pca-oriented, LBVH, all at B. All config A columns are kept in the CSV |
| Cost | counted composite, Ct 1.0, Ci 1.2, as a ratio to the default SAH, pooled over views |

## 4. LBVH tool

`cpp/` holds a standalone CMake project, built into `build-variants/x72` with the MSVC toolchain that built `build/nosp_core.lib`, and linked against that library. It is not added to the root `CMakeLists.txt` and never writes to `build/bin`.

It uses `StructureSelector` with its own `entrantBuilder`: id 3 (`FlatBvhSah`) delegates to `BuildCountedEntrant` as a cross-check, id 10 (the unused quadtree slot) is LBVH, and every other id is `NotApplicable`. Rays and costs come from the same selector and the same `GenerateRayGrid` call as `nosp_structsel`.

LBVH: 30-bit Morton codes of triangle AABB centroids, sorted; each range split at its highest differing bit, or at the median when all codes are equal; leaf at `bucket` primitives or fewer or at `depth`. Output is a `CountedTree` with both children placed together after their parent, the layout `ValidateCountedTree` requires, with `AssignNearFirstHints` applied, so it passes `ValidateCountedTree`.

## 5. Module for future ideas

`scripts/baseline_panel.py` provides `panel_costs(...)`: given a mesh, a pose CSV and an output folder, it returns one per-view counted-cost array per member. It runs only the tools above, and a future idea imports it by path.

## 6. Risks and limits

- **`octree` and `kdtree` cannot be counted.** `nosp_structsel` records them as status 1 (Uncounted), with reasons in `entrants.csv`. Fixing that is an engine edit, so they are reported as not measured, with the tool's reason, and are not in the gate's countable set. [ambigious] [need revision]
- **Timing:** `spp_build_timer` has no mesh option, so the meshes are not timed and that part of `baseline-panel` stays open.
- **Rungholt** has about 6.7 million triangles. A mesh projected to take over 2 hours, by linear scaling in triangles from the previous mesh's measured seconds, is recorded as skipped with that evidence.
- **Disk:** the flow checks free space before each mesh and stops as INCOMPLETE below `min_free_gb` in the config (5, the owner's figure).
- **Missing case:** the set has no teapot-in-a-stadium mesh for uneven detail. Rungholt and sponza cover architecture and occlusion only if they are measured. [ambigious] [need revision]

## 7. Execution log

Old verdict: none. New verdict: **PASS 9/9: every countable member was measured on every view, default SAH reproduced the dataset's sahCost, and the two tools agreed. Rungholt was skipped: projected 117178 s against the 7200 s limit.** `playground/_output/72_baseline_panel/full/verdict.json`. A measurement check, not a performance claim.

Pooled counted cost, ratio to the default SAH (lower is cheaper), 1440 views per mesh:

| mesh | default-sah | flatbvh-sah | tinybvh | bvh-index | uniform-grid | rtree | pca-oriented | lbvh | octree | kdtree | best |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| high_depth_complexity | **1.000000** | 1.028854 | 1.000000 | 1.033991 | 6.161353 | 3.621197 | 2.069907 | 1.229499 | not measured | not measured | default-sah |
| elongated_diagonal | 1.000000 | 1.089572 | **0.970881** | 0.994174 | 1.526613 | 3.734413 | 1.135907 | 1.231396 | not measured | not measured | tinybvh |
| ellipsoid_cluster | 1.000000 | 1.090836 | **0.986321** | 0.992778 | 1.112170 | 5.013106 | 1.249260 | 1.045801 | not measured | not measured | tinybvh |
| curved_torus | 1.000000 | 1.104078 | 1.052728 | 0.967627 | **0.946575** | 3.950523 | 1.138378 | 1.111323 | not measured | not measured | uniform-grid |
| suzane_lvl_1 | 1.000000 | 1.064951 | 0.981424 | **0.973324** | 1.006175 | 6.881201 | 1.333987 | 1.079273 | not measured | not measured | bvh-index |
| bunny | 1.000000 | 1.059301 | 0.996948 | **0.987654** | 1.006959 | 5.878181 | 1.465722 | 1.132614 | not measured | not measured | bvh-index |
| dragon_res4 | 1.000000 | 1.052659 | 1.013038 | **0.984205** | 1.127407 | 6.079619 | 1.511498 | 1.173582 | not measured | not measured | bvh-index |
| dragon_res3 | 1.000000 | 1.290533 | 1.017423 | **0.983474** | 1.467432 | 6.640440 | 1.588618 | 1.197933 | not measured | not measured | bvh-index |
| crytek_sponza | 1.000000 | 1.775063 | 0.936549 | 0.937900 | **0.472490** | 9.801179 | 2.952910 | 1.642484 | not measured | not measured | uniform-grid |

Reading it: bvh-index at leaf 4 is the cheapest tree on the bunny and both dragons, by 1.2-1.7 %. `uniform-grid` on crytek_sponza (0.472) and curved_torus (0.947) is counted by a DDA, whose steps are not box tests, so these two wins should not be read as speed. LBVH costs 1.05-1.64 x the default SAH, as expected for a builder that does not optimise surface area. `flatbvh-sah` at bucket 8, depth 12 is 1.03-1.78 x. `octree` and `kdtree` could not be counted. No mesh was timed. [ambigious] [need revision]
