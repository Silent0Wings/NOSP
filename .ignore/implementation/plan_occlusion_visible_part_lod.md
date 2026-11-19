# Plan: a level of detail per mesh part, chosen from what is visible (idea 124)

**Plan Status:** PLANNED 2026-11-13. A variant of idea 102 (FAIL), in its own folder. The gate in section 2 is DECLARED (owner, 2026-11-14). Backlog: `occlusion-visible-part-lod`. Folder: `playground/124_occlusion_visible_part_lod/`.

**Source:** the owner, 2026-11-13: "write and code it, don't run anything", after idea 102 tied the distance rule.

## 1. Why

Idea 102 lost because on far views both the network and the distance rule chose one coarse level for the whole mesh at the tree root: nothing was left to decide. A distance rule knows only how far a part is; idea 100 showed a network reading the camera position also knows which parts are hidden (3-18 % faster than exact back-face culling). Here every part (idea 79 group) gets its own level, hidden or barely visible parts can go coarsest or be dropped, and the test includes near and mid views where parts need different levels.

## 2. Gate (DECLARED 2026-11-14 by the owner)

> for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out cap views at all of idea 95's distance shells, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU draw time (N = 512 draws per timer query) of the mesh with the network's level per idea 79 group (0 full, 1 about 50 %, 2 about 20 % of the group's triangles, 3 dropped) / that with the per-group distance rule (level by the camera's distance to the group's box, thresholds fitted on the training views), < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, where a view whose image is below 40 dB PSNR against the full-detail render counts at the full mesh's time for that arm. Per tier, a pooled A/A control (two uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the renderer is not the RTX 3080, or the network decides nothing (on any mesh and seed: one level for every group on more than 90 % of views, the same levels on every view, or levels equal to the distance rule's on more than 90 % of group-views). PSNR and holes per view are reported only.

Reported, never gated: idea 100's pruning alone (its network's kept groups at level 0); idea 100's pruning plus the per-group distance rule (`pruned_distance`; a PASS is marked unearned when this arm is at least as fast as the network, owner round 51 item 8); a constant level map (the training mean level per group, the same on every view); the full mesh; the share of groups per level; the share of views floored at 40 dB.

## 3. Design (frozen interfaces for the workers)

Base: a copy of idea 102's folder (`playground/102_occlusion_node_lod/`), changed as below; idea 102 itself is never edited. Reused by path, never edited: idea 96's flow (meshes, poses), idea 100's `node_core.py` (`camera_features`, `split_*`) and trainer style, idea 100's trained networks and taus (for the reported pruning arms), idea 93's `pooled_core`, idea 79's groups.

- **Levels:** per group 0, 1, 2 from idea 102's decimator (copied as `x124_decimate.*`), plus 3 = the group not drawn. Levels are chosen per group directly, no tree walk, so the decision is never one level for the whole mesh.
- **Labels (`--mode labels`):** idea 102's additive SSE attribution per group and level (its 6-render scheme), extended with level 3 (the group removed); the label is the cheapest level per group whose summed added SSE keeps the view at 40 dB PSNR, greedy by triangles saved per unit of SSE. Hidden groups add no SSE at any level, so they label 3.
- **Network:** input idea 100's 5 camera features; output G x 4 logits (cross-entropy with class weights as idea 102); one network per mesh and seed (1337, 2024, 7), idea 100's trainer style, 8 threads. `choose_levels(logits)` is the per-group argmax.
- **Baseline:** `fit_distance_rule(train_views)`: per group, level by the camera's distance to the group's box, two thresholds t1 < t2 shared by all groups, binary search as idea 102's re-audit fix, the cheapest feasible pair keeping every training view at 40 dB; the rule never drops a group (levels 0-2).
- **Arms (`--mode draw`):** `full`, `full_b` (A/A), `distance`, `learned_seedS`, and reported `pruned_seedS` (idea 100's kept groups, level 0), `pruned_distance_seedS`, `constant`. Per-view meshes built from each arm's levels, uploaded untimed before the view, every arm the same way (no first-upload bias). Idea 92's timing, 512 draws per query, idea 80's order rule across rounds, PSNR per view per arm. Output idea 92's draw.csv columns plus `psnr_db`, `triangles`, `level_counts` (4 integers).
- **Views:** idea 89's held-out cap rows at every shell (not only the far shells), read through idea 96's state as idea 102 reads its far rows.
- **Guards (flow):** the network-must-decide guard of section 2 runs before the draw; holes and PSNR are reported, never a stop.
- **Flow:** stages `source`, `tool`, `tree` (groups), `labels`, `train`, `levels` (per arm per view), `draw`, `score`, `summary`. Config `configs/visible_part_lod.json` with empty pins. Pure tests only.
- **Cost:** expect about idea 102's 2.4 h (7 timed arms instead of 5 on more views); the flow estimates it after `labels` and blocks above 6 h.

## 4. Work split (pure implementation; no worker builds, runs, trains or uses git)

| Worker | Files (only these), in `playground/124_occlusion_visible_part_lod/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x124_part_lod.cpp`, `cpp/src/x124_*.hpp/.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` (output `build-variants/x124`) |
| B: Python | `scripts/part_lod_core.py`, `scripts/run_flow.py`, `configs/visible_part_lod.json`, `tests/test_part_lod.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate, and only then runs.

## 5. Execution log

2026-11-13: planned (owner request: write and code it, run nothing).

2026-11-14: coded by two haiku workers (C++ tool, Python flow); nothing built or run; 43 pure tests pass. Open for the main session before any build: (1) the label for level 3 treats a removed group's pixels as background, ignoring what it would reveal behind; (2) group boxes are centroids (groups.csv has no extents); (3) all-shell cap rows come from idea 95's mesh source (idea 96's state records far rows only); (4) cost: 13 timed arms (3 learned, 3 pruned, 3 pruned_distance, distance, constant, full, full_b) likely exceed 6 h at idea 102's rate, so the reported arms must be cut (e.g. pruned and pruned_distance for one seed only) before any run [ambigious] [need revision]; (5) the tool is uncompiled; a fable read-only audit runs before any run.

2026-11-14: DECLARED 2026-11-14 (owner, multiple choice: confirm the gate as written). Arms cut to fit 6 h (owner, multiple choice): the 3 learned seeds stay; the reported pruned and pruned_distance arms run for one seed only (idea 100's first seed), 9 timed arms, about 4.3 h at idea 102's rate; a PASS is recorded unearned when that pruned_distance arm is at least as fast as the worst learned seed [ambigious] [need revision]. Arm cut coded the same day (`arm_names`, the draw stage's pruning for the first seed only, the unearned ratio against each seed's learned arm); 43 pure tests pass; not built or run.

2026-11-14: first audit (fable, read only): READY AFTER FIXES. Applied: S0-1 draw CSV has the tool's 9 columns; S1-2 the 6 h check also runs at the end of labels (before training); S1-3 unearned from the pooled worst-seed ratio; S1-4 a distance rule that is the full mesh on every view blocks before the draw; S2-5 PROPOSED text replaced; the unearned mark is on the Decision line. Idea 124 second arm cut (owner, multiple choice, 2026-11-14): the first audit found the draw covers all 6 distance shells (twice idea 102's views), so 9 timed arms would take about 7.2 h; the pruning arms are dropped: 7 timed arms (full, full_b, distance, learned x3, constant), about 5.6 h; the unearned mark now uses the constant map (learned worst seed / constant at least 1) [ambigious] [need revision]. Not applied: direction-id check in the guard, per-group triangle counts (S2-7), measured label and train time (S2-9), S3 notes. 45 pure tests pass; not built or run.

2026-11-16 (owner goal, owner_decisions items 56-57): now reads idea 136's networks (idea 100's networks with the usable-network rule; T100k_1 seed 1337 is train seed 1340); gate unchanged.
- 2026-11-18 (tools/runq/record_verdict.py): full run FAIL 1/3: median_ratio_vs_distance 0.8071 at T100k, 1.0065 at T250k, 1.0948 at T500k; ci_upper_vs_distance 0.8649 at T100k, 1.0326 at T250k, 1.1014 at T500k; pooled A/A ratio 1.0000-1.0003, half-width 0.0003518-0.0007128. Hardware record INVALID: measured under foreign load (load samples #42, 55, 69 over the 8 % limit (8.4-17.3 %, during stage train); worst sample during #42 17.3 % at 2026-11-18T05:16:56Z: AUEPMaster 113.5 % of a core, git 105.8 % of a core, GitHubDesktop 26.4 % of a core). owner_decisions item 120.
