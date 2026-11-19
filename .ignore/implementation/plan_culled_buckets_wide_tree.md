# Plan: idea 89's culled buckets over tinybvh's 8-wide tree (idea 91)

**Plan Status:** BLOCKED 2026-11-11: INCOMPLETE three times, the last on a quiet machine; 2 of 35 per-mesh A/A controls fail by chance, on different meshes each run.

**Source:** owner rounds 39 to 41. Backlog: `culled-buckets-wide-tree`. Folder: `playground/91_culled_buckets_wide_tree/`.

## 1. Why

Idea 89 counted the cost of a bvh-index tree over each ball's kept triangles. This idea times the same kept meshes with tinybvh's BVH8_CPU, the fastest CPU tree we have (idea 86), against one BVH8_CPU over the full mesh: does view culling still pay in time once the tree is fast?

## 2. Gate (declared before any code or run)

Declared by the owner in the goal of 2026-11-11 (round 41), with round 40's share (31 of 35 meshes).

for at least 31 of idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking the worst of 3 seeds: pooled median traversal time of a tinybvh BVH8_CPU over idea 89's network-arm kept triangles of each view's entry / pooled median traversal time of a tinybvh BVH8_CPU over the full mesh < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with every arm traced from its own tree object and two arms of one tree never timed back to back; idea 89's 10 % hole limit (the worst-view hole share of the network arm, recorded by idea 89) must hold on every mesh. An A/A control of two separately built full-mesh BVH8_CPU trees must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: `at_least` 31 `mesh`, 35 units expected, `model_scored=True` (idea 89's network masks, with their provenance). Row criteria, the worst of 3 seeds: `ratio_vs_full8 < 1`, `ci_upper_vs_full8 < 1`. The hole limit is checked on every mesh before the gate.

[ambigious] [need revision] "holds on every mesh" is read strictly (round 40: safety limits apply to every mesh). Idea 89 recorded 4 meshes above 10 % (high_depth_complexity, architecture_31ef4e67, lowpoly_9668b200, lowpoly_da4100e5), so the verdict is FAIL whatever the timing shows; the timing is still run and every figure reported. The other reading, where a mesh over the limit counts as one failing unit of the 35, is reported beside it.

## 3. Recipe (fixed before any run)

- **Inputs:** idea 89's full run (`playground/_output/89_view_culled_closed_meshes/full/`): the gated, not demoted meshes, the prepare outputs (rig centre, shell distances, fovy), the network masks of seeds 1337, 2024 and 7, idea 89's recorded worst-view hole share per mesh and seed, and idea 89's mesh adapter for data, poses and mesh files (as idea 87 after round 37).
- **Kept meshes:** per entry and arm exactly as idea 87's tool builds them from idea 79's sources (`MarkBackfaceRemoval`, `AddGroupRemoval` for a network arm, `ApplyBallVeto`). An entry that removes nothing or everything uses the full mesh, and so does a view in no ball.
- **Arms per view:**
  - `full8` and `full8_b`: two separately built BVH8_CPU over the full mesh, the baseline and the A/A control.
  - `back8`: BVH8_CPU over the entry's exact back-face kept triangles; reported.
  - `net8_seed<s>` for the 3 seeds: gated, worst seed.
  - One BVH8 per distinct kept mesh, built once per mesh.
- **Rays:** idea 79's measure rays: the engine's `GenerateRayGrid` of each view's camera, 64 x 64, jitter 0, closest hit.
- **Correctness:** `full8` against our default SAH tree's closest hit, round 33's rule. The kept-mesh arms may lose hits by design (that is the hole share), so they are not compared; their hit counts are reported.
- **Order:** idea 80's rule, order seed 20261121. 20 warm-up and 50 timed rounds; the median pass. One thread, AC power at both ends, through `playground\run_measured.bat`.
- **CI:** idea 56's whole-direction bootstrap, 10000 resamples, seed 20261109, level 0.95.

Quick mode: idea 89's cheapest gated mesh, one seed, 5 timed rounds, never a verdict.

## 4. Reported, not gated

`back8 / full8`, `net8 / back8` per seed, kept triangles per arm, BVH8 bytes and build times, views served by the full mesh, hits per arm, and the count of meshes passing under the other reading of the hole limit.

## 5. Interfaces (frozen for the workers)

Tool `nosp_x91_culled_wide_timer`, built into `build-variants/x91/` by `cpp/build_tool.bat`. It is idea 87's tool (`playground/87_gpu_draw_culled_buckets/cpp/`) with the drawing replaced by CPU traversal timing. It compiles by path, pinned and never edited: idea 79's `x79_topology.cpp`, `x79_groups.cpp`, `x79_bucket.cpp` and `x79_removal.cpp`, and idea 86's `x86_tinybvh.cpp` (AVX2, one translation unit).

```
nosp_x91_culled_wide_timer --self-check
nosp_x91_culled_wide_timer [--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N --max-group N --margin X
                           --poses CSV --view-rows FILE --out PREFIX --rays M --fovy F --bucket N --bins N --ct X --ci X
                           --warmup W --repeats R --order-seed S --arm NAME=backface --arm NAME=net:MASKPATH [--allow-battery]
```

- The geometry arguments are idea 79's and idea 87's, in the same form. `full8` and `full8_b` are always timed.
- `PREFIX_time.csv`: `#` header lines in idea 86's key format (`power_start`, `power_end`, `order_seed`, `adjacent_same_tree`, `rays`, `warmup`, `repeats`, ...), then rows `view,entry,arm,kept_triangles,median_ns,min_ns,hits`.
- `PREFIX_trees.csv`: `entry,arm,kept_triangles,bytes,build_ns`.
- `PREFIX_check.csv`: `view,full8_mismatches` (full8 against our SAH tree).
- Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power.

## 6. Limits

One laptop, one thread. The kept meshes are built per ball offline; a renderer would switch trees as the camera moves (idea 79's paths report that cost; this idea does not). The hole share is idea 89's record, not remeasured.

## 7. Execution log

2026-11-11, full run 3 (owner round 42, Performance plan restored, watcher limit 1.5 cores): the watcher reported QUIET, pre-flight PASS on load (7.9 %) and power. INCOMPLETE, recorded BLOCKED. The A/A control failed on 2 of 35 meshes, and on different meshes than run 2 (architecture_31ef4e67 half-width 0.803 %, ratio 1.0052; interior_8160094e). Failures that move between meshes on a quiet machine are idea 85's finding again: with 35 separate per-mesh controls at these limits, one or two fail by chance in every run; a pooled control (as idea 88's) is the way to a verdict. Reported, not a verdict: net8 / full8 median 0.993, below 1 on 32 of 35, CI upper below 1 on 26. Run 2's output is kept as `full_run2`.

2026-11-11, full run 2 (the one re-run the goal allows; no code change, the fresh-copies rule was already in): INCOMPLETE, recorded BLOCKED. The watcher reached its limit 4 times again, so the run went ahead under load; the pre-flight also flagged the power plan (P3), after the owner switched the laptop's thermal mode to manual. The A/A control failed on 2 of 35 meshes (run 1: 4), both small lowpoly meshes (lowpoly_9750bf60: half-width 0.574 %, ratio 0.9909; lowpoly_1cdc1bd3). No gate is read. Reported, not a verdict, and close to run 1: net8 / full8, worst of 3 seeds, median 0.991 (0.973 to 1.004), below 1 on 33 of 35, CI upper below 1 on 28; back8 / full8 median 0.996. Run 1's output is kept in `_output/91_culled_buckets_wide_tree/full_run1/`.

2026-11-11, full run: INCOMPLETE, recorded BLOCKED. The quiet watcher reached its limit 4 times (Antigravity IDE held about one core), so the run went ahead under load, as the goal allows; it took about 5 minutes. The A/A control (two full-mesh BVH8 copies, rebuilt fresh per view) failed on 4 of 35 meshes by small margins: ratios 1.0034 (lowpoly_722cec53) and 0.9967 (architecture_62609419), and half-widths up to 0.64 % (thin_718f759b). No gate is read. [ambigious] [need revision] Not re-run: the goal allows one re-run after a fix, and no defect was left to fix (the fresh-copies rule was already applied before this run); the failures come from the load, which a second run in the same session would face again. Reported, not a verdict: the network arm's BVH8 over the full-mesh BVH8, worst of 3 seeds, median 0.991 (0.943 thin_718f759b to 1.013), below 1 on 30 of 35 meshes, CI upper below 1 on 24; the exact back-face arm's BVH8 over the full-mesh BVH8, median 0.996 (0.944 to 1.016); network over back-face, median 0.996. Under the strict hole reading the verdict would have been FAIL in any case (4 meshes of idea 89 above 10 %). Reading: over tinybvh's 8-wide tree, view culling saves about 1 % at the median, a fraction of idea 89's 4 % in counted cost; the wide tree already traces the hidden triangles cheaply.

2026-11-11, quick run: every stage ran on high_depth_complexity (net8 / full8 0.975), never a verdict. Before it: an independent read-only audit found two S0 and one S2, all fixed: the units were idea 89's 39 gated meshes instead of the 35 not demoted; the tool's order-rule text did not match idea 80's header check; and every entry's trees were built and held, not only those the timed views use. After the quick run, and before the full run, each view's trees are rebuilt fresh in a shuffled order (the gate's fresh-copies rule, following idea 90's first run). Tool rebuilt and re-pinned, self-check passes, 31 unit tests pass.

2026-11-11: gate declared by the owner (round 41).
