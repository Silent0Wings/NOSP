# Plan: idea 75's per-view root split over tinybvh's 8-wide tree (idea 90)

**Plan Status:** BLOCKED 2026-11-11: INCOMPLETE twice, the A/A control just over its ratio limit on 2 meshes.

**Source:** owner rounds 39 to 41. Backlog: `root-split-wide-tree`. Folder: `playground/90_root_split_wide_tree/`.

## 1. Why

Idea 75's per-view root split beats the default SAH by 2-7 % at the median (ideas 75, 80, 81, 88). Idea 86 showed that tinybvh's 8-wide CPU tree is 0.23-0.40 x the default SAH, view-independently. This idea asks whether view dependence still pays once the tree is already fast: idea 75's picked plane at the root, a BVH8_CPU under each side, against one plain BVH8_CPU over the whole mesh.

## 2. Gate (declared before any code or run)

Declared by the owner in the goal of 2026-11-11 (round 41), with round 40's share (8 of 9 meshes).

for at least 8 of idea 72's 9 meshes (bunny, dragon_res4, dragon_res3, high_depth_complexity, ellipsoid_cluster, suzane_lvl_1, curved_torus, elongated_diagonal, crytek_sponza), on the held-out unseen directions (cap_holdout): pooled median traversal time of idea 75's per-view root split with a tinybvh BVH8_CPU under each side / pooled median traversal time of a plain tinybvh BVH8_CPU over the whole mesh < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with every arm traced from its own tree object and two arms of one tree never timed back to back. An A/A control of two separately built plain BVH8_CPU trees must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: `at_least` 8 `mesh`, 9 units expected, `model_scored=False` (the picks come from idea 76's kNN lookup, reported with its parameters, as in ideas 80 and 81). Row criteria: `ratio_vs_plain8 < 1`, `ci_upper_vs_plain8 < 1`.

## 3. Recipe (fixed before any run)

- **Meshes and views:** idea 72's 9 meshes, their poses and cap split, 216 cap views per mesh, 64 x 64 rays from the engine's `GenerateRayGrid`, jitter 0, closest hit (as idea 86).
- **Picks:** idea 81's `picks_stage` (source "75"): idea 76's kNN lookup tuned and fitted on training rows, checked against idea 75's recorded ratio. A rejected plane is traced as a separately built plain BVH8_CPU (as ideas 80 and 81 time a rejected pick as its own copy of plain).
- **Arms (each its own tree object, built once per mesh, single-threaded):**
  - `sah`: our default SAH tree, our kernel (`TraverseCountedTree<false>`). The correctness reference; reported.
  - `plain8` and `plain8_b`: two separately built tinybvh BVH8_CPU over all triangles. `plain8` is the gated baseline; `plain8_b / plain8` is the A/A control.
  - `split8`: the view's picked plane from idea 75's 153 AxisFamily(50) candidates; triangles split exactly as idea 80's `BuildJoined` does (`MeshSplitter::ClassifyTriangles`, `ValidateSplit`); one BVH8_CPU per side. Per view, the side holding the camera is traced first and the far side second, with each ray's closest-hit distance carried over, so the far side is pruned by the near hit. One BVH8 pair per distinct picked plane.
- **Order:** idea 80's rule, order seed 20261120: each round a shuffle from one `std::mt19937`, redrawn until no two arms of one tree are adjacent, across rounds too. 20 warm-up and 50 timed rounds per view; the statistic is the median pass.
- **Correctness:** every arm's closest-hit distance is compared with `sah`'s on every ray (1e-4 relative, a miss equals a miss). `sah` must be clean against itself; the BVH8 arms follow round 33 (at most one differing ray per view, at most 1e-4 of an arm's rays per mesh, all reported).
- **Timing:** one thread, `std::chrono::steady_clock`, AC power at the start and end, through `playground\run_measured.bat`.
- **CI:** idea 56's whole-direction bootstrap, 10000 resamples, seed 20261109, level 0.95.

Quick mode: the bunny only, 5 timed rounds, never a verdict.

## 4. Reported, not gated

`split8 / sah`, `plain8 / sah`, the share of views whose pick was rejected, distinct picked planes, tree bytes and build times, differing rays per arm.

## 5. Interfaces (frozen for the workers)

Tool `nosp_x90_split_timer`, built into `build-variants/x90/` by `cpp/build_tool.bat`, a standalone CMake project like idea 86's (links `build/nosp_core.lib`; tinybvh in one AVX2 translation unit, `src/x90_tinybvh.cpp`; no nosp or raylib header beside tinybvh).

```
nosp_x90_split_timer --self-check
nosp_x90_split_timer --poses CSV --views FILE --out CSV [--mesh OBJ] --rays M --bucket N --bins N --ct X --ci X
                     --warmup W --repeats R --order-seed S [--allow-battery]
```

- `--views FILE`: header `view,plane`, then one line per view: the pose row and the picked plane id 0..152, or -1 for a pick the flow already knows is rejected.
- `--out CSV`: `#` header lines exactly as idea 86's tool writes them (`power_start`, `power_end`, `order_seed`, `adjacent_same_tree`, `rays`, `warmup`, `repeats`, and the rest of idea 86's keys), then rows `view,arm,median_ns,min_ns,hits,mismatches`, arms `sah`, `plain8`, `plain8_b`, `split8`.
- `<out>_views.csv`: `view,plane,rejected,near_high,low_triangles,high_triangles` (rejected 1 when the plane is -1 or `ValidateSplit` refuses it; then split8 traces the plain copy and the counts are 0).
- `<out>_trees.csv`: `tree,bytes,build_ns` with trees `sah`, `plain8`, `plain8_b`, `plain8_c` (the copy rejected views use) and `plane<id>_low`, `plane<id>_high` for each distinct non-rejected plane. build_ns: median of 3 builds for sah, plain8 and plain8_b; one build elsewhere.
- Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without `--allow-battery`.

## 6. Limits

One laptop, one thread, AVX2. Both sides of the split are traced for every ray (with the near hit pruning the far side), so a ray that misses the near side pays two tree entries; a production tracer would test the far side's box first. The picks are idea 75's, chosen for bvh-index under the root, not for BVH8: a PASS shows the plane still helps; a FAIL does not show that no plane would.

## 7. Execution log

2026-11-11, full run 2 (the one re-run the goal allows, after the fresh-copies fix): INCOMPLETE, recorded BLOCKED. The watcher again reached its limit 4 times (Antigravity IDE), so the run went ahead under load. The fix removed most of the bias: A/A ratios 0.9987-1.0026, half-widths 0.10-0.32 %, but two meshes sit just over the 0.25 % ratio limit (elongated_diagonal 1.0025, dragon_res3 1.0026). No gate is read. Reported, not a verdict, and far outside the control's bias: split8 / plain8 is above 1 on all 9 meshes, from 1.057 (crytek_sponza, CI upper 1.068) to 1.664 (elongated_diagonal), median 1.27 (bunny 1.272, dragon_res4 1.276, suzane_lvl_1 1.258). plain8 / default SAH is 0.22-0.37, as idea 86 found. Reading: on top of tinybvh's 8-wide tree, idea 75's per-view root split costs 6-66 % more time; tracing two 8-wide trees per ray (the far side pruned by the near hit) loses to one tree, so the view-dependent root split does not survive the move to a wide tree, at least with idea 75's picks.

2026-11-11, full run 1: INCOMPLETE. The quiet watcher reached its limit 4 times (Antigravity IDE held about one core), so the run went ahead under load, as the goal allows; the timing took 3 minutes. The A/A control's half-widths were fine (at most 0.33 %), but its ratio sat 0.9-2.7 % from 1 on 4 meshes (elongated_diagonal 1.027, dragon_res3 1.018, bunny 0.991, crytek_sponza 0.991): a fixed bias between two trees built once per mesh, which points at memory placement. The gate asks for fresh tree copies, and the tool built each tree once per mesh, so this was a defect of the tool. Fix: every BVH8 a view traces is rebuilt over its stored vertices before the view, untimed, in an order shuffled from its own stream. The tool was rebuilt and re-pinned, its self-check passes, and the one allowed re-run follows. Not a result, but far outside that bias: split8 / plain8 read 1.05 (crytek_sponza) to 1.67 (elongated_diagonal) on every mesh.

2026-11-11: written by two workers (tool and flow), built by the main session, self-check 0 differing rays over 3 cameras and 6 accepted planes, both near orders. An independent read-only audit found no S0 and no S1. Fixed: a relinked tool that no longer matches its pin ends INCOMPLETE (re-pin), not ERROR; the summary says that rejected views trace a plain copy (ratio near 1 by construction); README pins text. 23 unit tests pass, static integrity OK. Quick run: every stage ran on the bunny (split8 / plain8 1.27), INCOMPLETE on a 5-round A/A, never a verdict.

2026-11-11: gate declared by the owner (round 41).
