# Plan: mouse picking, the child the network keeps is entered first (idea 114)

**Plan Status:** REDESIGNED 2026-11-13 (owner round 51, item 5: "redesign: a baseline that does real work, the network-must-decide guard, a constant or distance ablation, a way for the learned arm to win"). The new gate in section 2 is tagged [ambigious] [need revision] for the owner to read; it is run only after a fable re-audit finds no S0 or S1. Backlog: `pick-ray-first-node` (speculative). Folder: `playground/114_pick_ray_first_node/`.

**Source:** the owner's line "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X", with X = picking ray cost. Pick 9 of the main session's list in `.ignore/ideas_spatial_x_picks_2026-11-13.md`.

## 1. Why

A mouse pick casts one ray from the camera through the pixel under the cursor and finds the closest triangle it hits. The usual engine technique walks a bounding-volume tree from the root, visits the nearer child first and prunes any box beyond the closest hit found so far. A network that reads the camera position can say, per tree node, which child is more likely to hold the hit. The learned arm enters that child first. The walk stays exact: the pruning by the best hit found so far is the same for every child order, so only the number of boxes and triangles tested changes. The first version of this idea (test the K most-kept leaves before the walk) was redesigned: a ray hits one leaf at most, so K leaves per view almost never hold the hit (audit item 3), and the child order uses the whole tree at no extra test.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

Written into this plan before any run. Owner to read and confirm or change it (multiple choice) before the first run.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per ray of the learned pick (the same near-first tree walk, entering first the child of each node that the network keeps more) / the pooled sum over views of the CPU time per ray of the standard near-first tree walk (no network) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the standard walk timed twice, each with its own sample order) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. A network output that is the same on every view, that keeps or drops every node on every view at the network's calibrated threshold tau (idea 100's train stage), or whose child-order flip share (flips over the inner nodes with both children hit) is below 1 % on any view, on any mesh and seed, ends the run BLOCKED (degenerate). The pick is exact, so the correctness counts (picks whose hit differs from the standard walk), the two ablations (a constant child order, a camera-distance child order), the tinybvh reference arm, the order flips, the flip shares and the hit shares are reported only.

Common rules kept from the first version: worst of 3 seeds, 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109) resampled jointly across a tier's meshes, a pooled A/A control or INCOMPLETE. Reported, never gated: the two ablations per tier (pooled ratio to the standard walk, with CI), the order flips per view, the baseline's hit count, the correctness counts, the network time per view (CPU, Python, ONNX session warm), and the per-mesh worst-seed ratio.

**Degenerate guards (plan 2, the owner's network-must-decide rule):** the flow ends `Incomplete("BLOCKED: degenerate ...")`, never a verdict, when (a) on any mesh and seed the keep output is the same on every view, (b) at the network's own calibrated threshold tau (idea 100's train stage, `models[mesh][seed].tau`; a node is kept when keep_prob >= tau, as idea 100's walk does) every node of every view is kept or every node is dropped, (c) on any mesh and seed the learned arm's flip share (order flips over the inner nodes with both children hit, per view) is below 1 % on any view (the learned order changes nothing there), or (d) the standard walk hits nothing on every view (the baseline does no work at the evaluated cameras).

**PASS marking (owner, round 51):** a PASS is recorded as `PASS (unearned: ...)` in `gate_summary.md` and the gate note when, in any tier, the constant or camera-distance ablation's pooled ratio is at most the learned ratio: the learned order then wins nothing a rule without a network does. The verdict itself is not changed.

**Reported, never gated, added 2026-11-13 (audit S2-3):** the tinybvh reference arm (`reference=tinybvh`, tinybvh's binary BVH closest hit on the same rays, the same wrapper pattern as idea 103; its tests and flips are zero by construction), its pooled ratio per tier, and its hit agreement with the baseline.

## 3. Design (frozen interfaces for the workers)

### 3.1 Shared basis (frozen)

- Idea 96's 9 merged meshes (T100k, T250k, T500k) and their cap views, read through idea 96's flow, loaded by path as idea 97 does (its `F96.F95`, `F96.F93`, `F96.F92`, `F96.G`, `F96.Z`). Idea 95's mesh source (`F95.MS`) is bound to this mode's outputs, as idea 100 does, for the poses (`measured_dir(mesh)/poses.csv`, the rows idea 100's network was trained on).
- Idea 100's `build_tree` and `camera_features` from `playground/100_occlusion_node_pruning/scripts/node_core.py`, loaded by path. Nothing of idea 100 is edited.
- Idea 93's `pooled_core` (per-tier pooled median, joint CI, A/A control) and idea 56's bootstrap draws, through idea 96's flow as idea 97 does.
- Idea 92's tool timing recipe: warm-up 5 rounds, 20 timed rounds (quick: 3), idea 80's order rule carried across views and arms, `steady_clock` around the timed loop, the RTX 3080 renderer check and the AC-power check.
- Synthetic scene content: none. The pick pixels are generated by `split_pick_pixels` with a fixed seed (pixel seed 20261114), shared by every arm and view. No lights, probes, instances or moving objects; a picking pass has no shading.

### 3.2 The tree (built once per mesh)

- Leaves are idea 79's groups. The groups are built twice, identically: the flow reads idea 95's `07_prepare/<mesh>/groups.csv` (columns `group,removable,cx,cy,cz,nx,ny,nz,cone,area,triangles`; the centroids and triangle counts only), and the tool calls idea 79's `AnalyseTopology` + `BuildGroups(tris, topo, max_group)` on the mesh itself (`max_group` = idea 95's `size_tiers.json` value, passed as `--max-group`). Membership exists only in C++ (`Groups.groupOf`), so the tool owns it.
- `build_tree(centroids, triangle counts)` from idea 100's `node_core.py`: a binary median-split tree, breadth-first ids, deterministic. This is the same tree idea 100's network was trained on (same inputs, same function).
- Tree file (written by the flow, read by the tool), all little-endian int32: `N`; `left[N]`; `right[N]`; `group[N]` (-1 for inner nodes); `G` (number of leaves); `counts[G]` (triangles of each group, as groups.csv names them). The tool checks that its own groups number `G`, that each group's triangle count equals `counts[g]`, and that every group id is on exactly one leaf; then it builds the per-group triangle lists from `groupOf`.
- The tool recomputes every node's box bottom-up from its leaves' triangles, and each node's box centre (used by the camera-distance ablation).

### 3.3 The network's keep file (per mesh, per seed, per view)

- The network is idea 100's trained network, one per mesh and seed (ONNX, input `camera` (batch, 5), output `keep_prob` (batch, N), sigmoid). It is not retrained here. Each mesh's ONNX file, its sha256 and its calibrated tau are pinned in `configs/pick_ray_first_node.json` under `models[mesh][seed]`: the 9 full meshes x 3 seeds, and the quick pair with seed 1337 only (the quick run's seed). An empty pin, or a missing tau, ends the run INCOMPLETE. The tau values are idea 100's state.json, stage train, `trained[mesh][seed].tau`.
- Per mesh and seed, offline in the flow (outside every timed region): `camera_features` at each cap view's camera position (idea 95's poses rows), one ONNX inference, the result checked by the guard in section 2 (a) and (b), then written as `keep_seedS.bin`: float32 little-endian, (views, N) row-major, row k for the k-th row of the view-rows file. The inference time per view is recorded.

### 3.4 The pick (C++, tool `nosp_x114_pick_ray_first_node`)

- Per view: the camera pose (its `Camera3D`, fovy checked against `--fovy`), the pixel rays from the shared pixel file (`x,y` lines, 512 pixels), built before any timing.
- One walk for every arm: from the root with a fixed stack, the two children of an inner node are tested for their box entry; a pending node whose entry is beyond the best hit found so far is dropped; leaves test their group's triangles (Moller-Trumbore); the closest hit is kept. The walk is exact for every child order, because the pruning uses only the best hit found so far.
- The child order of an arm (when both children are hit):
  - `bvh` (baseline, the standard walk): the child whose box the ray enters first.
  - `const` (ablation): always the left child.
  - `camdist` (ablation, a distance rule without a network): the child whose box centre is nearer the camera position.
  - `order:PATH` (learned): the child with the higher keep probability of the view (node id indexes the keep row); ties go to the ray-entry rule.
  - `tinybvh` (reference, reported only): tinybvh's own binary BVH closest hit (`x114_tinybvh.cpp`, the only translation unit that includes tiny_bvh.h), built once outside the timing, on the same rays; it counts no tests and no flips.
- Every walk arm counts `both_hit` (inner nodes with both children hit) and `order_flips` (those where the arm entered first the child the ray-entry rule would not). The flip share per view is flips over both_hit. For `bvh` the flips are zero by definition.
- Arms: `baseline=bvh`, `baseline_b=bvh` (the A/A control, its own sample order), `constant=const`, `distance=camdist`, `learned_seed{S}=order:PATH` for each seed, `reference=tinybvh` (reported only).
- No allocation inside the ray loop (fixed `std::array` stack, preallocated ray vector). The policy is built outside the timed region.

### 3.5 Tool CLI and output (frozen)

    nosp_x114_pick_ray_first_node --self-check
    nosp_x114_pick_ray_first_node --mesh OBJ --max-group G --tree FILE --poses CSV --view-rows FILE --pixels FILE --out PREFIX
        --width W --height H --fovy F --warmup W --repeats R --order-seed S
        --arm NAME=bvh|const|camdist|order:PATH [--arm ...] [--no-discrete] [--allow-battery]

Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power without `--allow-battery`.

`PREFIX_pick.csv`: `# ` header lines (renderer, vendor, discrete flags, power start and end, allow_battery, order seed, adjacent_same_arm, warmup, repeats, rays, width, height, fovy, max_group, triangles, groups, views, arms, seconds, sink), then the columns:

    view,arm,rays,hits,tri_tests,box_tests,both_hit,order_flips,median_ns,min_ns,hit_checksum

`median_ns` and `min_ns` are per ray (the steady_clock time of one round over all of the view's rays, divided by the ray count). `hit_checksum` is the sum over rays of (triangle index + 1, or 0 for a miss), read only to compare arms. The flow reads the file with its own reader (`read_pick_csv`) and checks the header keys (`pick_header_problems`).

### 3.6 The flow (`scripts/run_flow.py`)

Stages: `source` (pins; idea 96's inputs and check and idea 95's prepare and costs read, not re-run), `tool` (pin, `--self-check`), `tree` (3.2 per mesh), `hints` (3.3 per mesh and seed, with the guard), `pick` (3.5 per mesh, header and rows checked, the two work guards), `score` (per tier: pooled A/A control, pooled worst-seed median of the learned pick over the standard walk with its joint CI, the ablations), `summary` (GateSpec decide, `gate_summary.md`).

Configs: `configs/pick_ray_first_node.json`: the source pins (copied from idea 100's config, which pins the same idea 95 and idea 96 files), the models per mesh and seed (empty), the tool and its `tool_sha256` (empty), `rays` 512, `pixel_seed` 20261114, `order_seed` 20261314, warm-up 5, 20 timed rounds (quick: 3), the A/A limits 0.5 % and 0.25 %, renderer RTX 3080, battery refused.

### 3.7 Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these) |
|---|---|
| A: C++ tool | `playground/114_pick_ray_first_node/cpp/src/nosp_x114_pick_ray_first_node.cpp`, `cpp/src/x114_bvh.hpp`, `cpp/src/x114_bvh.cpp`, `cpp/src/x114_gl_info.hpp`, `cpp/src/x114_gl_info.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/pick_ray_first_node_core.py`, `scripts/run_flow.py`, `configs/pick_ray_first_node.json`, `tests/test_pick_ray_first_node.py`, `run_all.bat`, `README.md` (all under `playground/114_pick_ray_first_node/`), and this plan |

The main session then builds, reviews, has a fable re-audit, asks the owner to confirm the gate (multiple choice), and only then runs.

### 3.8 Cost estimate (2026-11-13 redesign, not measured)

- Per mesh: 8 arms x (5 warm-up + 20 timed) rounds x 512 rays per cap view, a few microseconds per ray on this laptop, so under a second per view; the cap view count per mesh comes from idea 96's finished run (not read yet). Plus the mesh load and the group build (tens of seconds at 500k triangles) and the ONNX inference (milliseconds per view).
- Full run (9 meshes, 3 seeds): estimated well under one hour of CPU time. Limit 6 hours: met with a wide margin.
- GPU memory: none for timing; the hidden window's GL context is the only GPU use (well under 1 GB). Host memory: one mesh, its groups and its keep files at a time, a few hundred MB.

## 4. Limits

- The denominator is the standard near-first walk, which is the usual engine technique; a faster engine walk (for example one with a ray packet or a flat BVH) would change the denominator, so the gain is only claimed against this baseline.
- The child order is set per camera view, not per mouse position: the pixels of one view share one set of keep values. A pointer far from the view's typical hit gains nothing.
- The network sees the camera position only (idea 100's features) and was trained on visibility labels, not on pick hits. Whether its order beats the ray-entry rule, the constant rule and the camera-distance rule is what the gate and the two ablations test; a learned arm that does not beat the ablations is recorded as such.
- The pick is timed hot (one view's rays back to back, the tree in cache), so it is a floor on a real frame's pick, not a ceiling.
- The renderer check and the AC-power check are about the GL context of the hidden window and the laptop's throttling. The walk itself is CPU only; no GPU work is timed.

## 5. Execution log

2026-11-13: planned; the main session asked for implementation only (no build, no run, no training, no git). Workers A and B to write the files listed in 3.7; nothing built, run or tested.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 114 is written as planned: the plan, the tool sources and the flow, with nothing built, run, trained or committed.
> (The gate sentence of that report is superseded by the redesign entry below.)

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Idea 114 audit (read-only)**
> 
> **S0 (verdict unearned or impossible)**
> 
> 1. `configs/pick_ray_first_node.json:24-28` + `run_flow.py:176-182`: one ONNX pin per seed, but idea 100 trains one network **per mesh and seed** (`100/run_flow.py:324-334`, output `(batch, N)` with N = that mesh's node count). One model per seed would feed every mesh the wrong N; `hint_rows` raises for 8 of 9 meshes. Fix: `models[mesh][seed] = {path, sha256}` (9 x 3 pins), looked up by mesh in `hints_stage`.
> 2. `run_flow.py:151-153` + `read_groups` (line 91): the tree file needs per-leaf triangle index lists, but idea 79's `groups.csv` (`nosp_x79_buckets.cpp:359-366`) holds only `group,removable,cx,cy,cz,nx,ny,nz,cone,area,triangles` (a count). Membership exists only in C++ (`Groups.groupOf`, `x79_contract.hpp:60`). The design cannot be filled in as written. Fix: the tool (which already compiles `x79_groups.cpp`) calls `AnalyseTopology` + `BuildGroups(tris, topo, maxGroup)` with idea 95's `max_group`, builds `offsets/tris` from `groupOf`, and checks the group count equals the tree file's `G`; the tree file drops the tris table. Pass `--max-group`.
> 3. Gate semantics: idea 100's `keep_prob` is "node contains a visible group", not "likely hit by this pixel's ray". With K=8 of ~1.3k-7k leaves and 512 uniform pixels, most rays miss every hinted leaf and pay 8 x maxGroup extra triangle tests. The design predicts ratio > 1; no guard reports it. At minimum add a per-row `hint_hits` column (rays whose final hit lies in a hinted leaf, plan section 2 promises "hint's hit share") and end INCOMPLETE when it is 0 on every view.
>
> **S1 (must fix before any run)**
> 
> 4. `run_flow.py:212,258` use `G.read_draw_csv`, which requires exactly `view,entry,arm,kept_triangles,median_ns,min_ns` (`gpu_core.py:27,85`); the tool writes `view,arm,rays,hits,tri_tests,box_tests,median_ns,min_ns,hit_checksum` → ValueError on every mesh. Fix: own reader in `pick_ray_first_node_core.py` using `G.split_header` + `csv.DictReader` with the pick columns.
> 5. `run_flow.py:216` `G.header_problems` demands `adjacent_same_mesh` (`gpu_core.py:29,145`); the tool writes `adjacent_same_arm` (line 598) → "header lacks". Fix: write `adjacent_same_mesh` (as idea 100's tool) or write a local check.
> 6. `configs:10` `unit_radius` is a single null; it is per mesh (`100/run_flow.py:225`, `prep95[m]["unit_radius"]`). Fix: read idea 95's state.json prepare outputs in `source_stage` and carry `unit_radius` per mesh.
> 7. `read_groups` (line 95) and `read_view_cameras` (line 102) raise Incomplete unconditionally. Fix: copy idea 100's `read_groups`/`read_poses` pattern (`100/run_flow.py:121-153`, columns `index,px,py,pz`).
> 8. Pose path: `hints_stage` does `fc.REPO / info["poses"]` on an absolute string; works only by accident of `Path /` semantics. Use `Path(info["poses"])`.
>
> **S2**
> 
> 9. ONNX inference time per view (plan section 2) is never recorded; add timing around `sess.run` to `hints` outputs.
> 10. `score_stage:264` `worst_seed_ratio` recomputes what `P.pooled_median_ci` already does; fine, but `hint_k`, K and inference time never reach `scores.json`.
> 11. Renderer/RTX-3080 and battery gates apply to a pure-CPU test; the window open is needed only for the header. Harmless, but state it in the plan's limits.
>
> **S3**
> 
> 12. `tests:151-154` assert the pins are empty: fails the moment they are filled. Replace with a shape test.
> 13. `x114_bvh.hpp:7`, `nosp_x114...cpp:682`: resolved, `Triangle` is `using spatial::Triangle` (`x79_contract.hpp:24`), aggregate `v0,v1,v2`; raymath reaches via `Core.hpp`. Remove the TODOs.
> 14. `README.md:26` says "coded by haiku workers"; plan 3.7 says nothing of the sort.
>
> **NEEDS REDESIGN**: the group membership and per-mesh model wiring (items 1-2) change the tree file, tool CLI and config, and item 3 means the learned arm as specified has no mechanism to beat the baseline.

2026-11-13: fixes after the pre-run audit (worker). Owner's answer: redesign (round 51 item 5). Changes, by audit item:

- Items 1 and 6: models are per mesh and seed (`models[mesh][seed]`, 10 x 3 empty pins); `unit_radius` is read per mesh from idea 95's prepare outputs; the source stage reads idea 95's prepare and costs stages and pins them as idea 100 does.
- Item 2: the tool builds the groups itself (`AnalyseTopology` + `BuildGroups`, `--max-group`) and checks them against the tree file's group counts; the tree file no longer carries the triangle table.
- Item 3 and the no-mechanism note: the learned arm is now the child order of the exact walk (keep probability per node, the view's row), not a hint of K leaves; the guards are in section 2 (a) to (d); the constant and camera-distance ablations are reported.
- Items 4, 5 and 7: the flow reads the pick CSV with its own reader and checks its own header keys; the pose reader is idea 100's pattern; the poses are the measured-dir rows idea 100 used.
- Item 8: paths are not joined to absolute strings.
- Items 9 and 10: the ONNX time per view is recorded and reported per mesh; K is gone.
- Item 11: stated in section 4.
- Items 12 to 14: the tests check shapes and the redesign tags; the TODOs in the tool and the bvh header are removed; the README no longer names workers.
- The gate sentence is rewritten (section 2) and tagged [ambigious] [need revision]; the owner confirms it before any run.

2026-11-13: re-audit fixes (worker, coordinator's message; code and plan only, nothing built or run):

- S1-1 (tau): guard (b) no longer uses 0.5. Each model's calibrated tau (idea 100's train output) is pinned in `models[mesh][seed].tau`; `keep_problem(keep, tau)` tests keeps-everything and drops-everything at that tau. Plan section 2(b) and the gate sentence are updated.
- S2-2 (flip share): the tool writes `both_hit` per row; the flip share per view is flips over both_hit; the flow ends BLOCKED when any view of a learned arm is below 1 %. Reported per view in the summary.
- S2-3 (reference): `x114_tinybvh.hpp/.cpp` (idea 103's wrapper pattern, TINYBVH_IMPLEMENTATION in one translation unit) and the arm `reference=tinybvh`, reported only with its own per-tier ratio and CI.
- S3: plan 3.3 corrected to 9 x 3 plus the quick pair with seed 1337 only; `test_config_shape` requires seed 1337 only for quick_pair; the README note line is updated (the generated card above it still comes from the catalog and is not edited here).
- Summary: a PASS is marked `PASS (unearned: ...)` when a tier's constant or camera-distance ablation is at least as fast as the learned order; the verdict is not changed.
- Tests: updated to the tau guard, the flip share, both_hit, the reference arm and the wrapper's single include.

2026-11-15 (main session): built into build-variants/x114, 44 pins filled; fix inside the idea: the self-check's order case {7, 7, 8} was infeasible across rounds (now {7, 8, 9}; the run uses unique arm keys). Quick run INCOMPLETE (the no-choice guard: seed 1337 flips under 1 % of its both-hit nodes on one quick view). BLOCKED 2026-11-15 (full run, hardware record VALID; stopped at the hints stage before any timing): the network-must-decide guard: idea 100's seed-1337 network keeps or drops every node on every view on T100k_1 (tau 2.5928e-06), the same network that blocked ideas 121 and 122. Re-run on idea 134's networks (the usable-network rule), as for 121, 122 and 125.

2026-11-16 (owner goal, owner_decisions items 56-57): now reads idea 136's networks (idea 100's networks with the usable-network rule; T100k_1 seed 1337 is train seed 1340); gate unchanged.

2026-11-16 (owner decision 58): the flip floor is read over the views pooled (>= 1 % of both-hit nodes pooled and >= 90 % of views with a non-zero flip share), not per view; gate unchanged.
- 2026-11-16 (tools/runq/record_verdict.py): full run INCOMPLETE, BLOCKED (T500k: pooled A/A control failed, median 1.0011, half-width 0.526 % (limits 0.25 % from 1, 0.50 %)): median_ratio_vs_baseline 1.0490 at T100k, 1.0230 at T250k, 1.0105 at T500k; ci_upper_vs_baseline 1.0741 at T100k, 1.0352 at T250k, 1.0190 at T500k; pooled A/A ratio 0.9993-1.0015, half-width 0.0025-0.0053. Hardware record VALID. owner_decisions item 63.
