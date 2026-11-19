# Plan: a level of detail per tree node from the camera position (idea 102)

**Plan Status:** DONE 2026-11-13: FAIL (the network chose one level for the whole mesh at the root; ties the distance rule). Was PLANNED 2026-11-13. Implementation only (owner, 2026-11-13: "no running, just coding"). The gate in section 2 was declared by the owner in round 50. Backlog: `occlusion-node-lod`. Folder: `playground/102_occlusion_node_lod/`.

**Source:** the owner's request of 2026-11-13: ideas that use spatial-partition data plus views from the camera to optimise X (occlusion queries, level of detail, ray tracing, draw order, streaming); "same flow, new sub agents, wire the new ideas, no running, just coding".

## 1. Why

Level of detail usually follows distance only. Hidden or grazing parts of a mesh can take a coarse version too. A network reads the camera position and picks a level per tree node; the frame must keep its image quality.

## 2. Gate (declared by the owner in the goal of 2026-11-13, round 50, before any run)

Declared word for word by the owner (round 50); first written by the main session.

> for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU draw time (N = 512 draws per timer query) of the mesh with the network's level per node / that with the distance-only level rule fitted on the training views, < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, where a view whose image is below 40 dB PSNR against the full-detail render counts at the full mesh's time for that arm. Per tier, a pooled A/A control (two uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. PSNR per view is reported.

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses through idea 96's flow, loaded by path as idea 97 does; idea 100's tree over idea 79's groups (`playground/100_occlusion_node_pruning/scripts/node_core.py`: `build_tree`, `node_labels`, `walk`, `camera_features`) and its per-pose ray-visibility labels (its tool's `--mode labels`); idea 93's pooled_core for the per-tier pooled median and joint CI; the RTX 3080 with idea 92's power, renderer and order-rule checks. Holes are reported only.

- Levels: per idea 79 group, level 0 (full), 1 (about 50 % of its triangles), 2 (about 20 %), made once by a deterministic vertex-clustering decimator in C++ (`x102_decimate.cpp`: snap the group's vertices to a grid sized from the group's box, search the cell size so the count lands near the target, drop collapsed triangles). A level chosen for a tree node applies to every group under it.
- Labels (`--mode labels`): per training pose, render the full mesh, then greedily from the root try the coarsest level per node that keeps the image at 40 dB PSNR (glReadPixels of the 1024 x 1024 colour buffer; the default material with one fixed directional light so geometry changes show); write (views, N) uint8 levels.
- Network: input idea 100's camera_features, output N x 3 logits (cross-entropy), trained like idea 100's trainer; a pure `choose_levels(logits, tree)` walks the tree and stops descending where one level covers the subtree.
- Baseline: a distance rule (level by camera distance to the node's box, two thresholds) fitted by a pure `fit_distance_rule(train_views)`: the largest thresholds that keep every training view at 40 dB.
- Draw (`--mode draw`): idea 92's timing with per-view meshes built from each arm's levels (arms `full`, `full_b`, `distance`, `learned_seedS`); each view also rendered once per arm for its PSNR against `full`. Output idea 92's draw.csv columns plus `psnr_db`.
- Flow (`scripts/run_flow.py`): stages `source` (pins), `tool` (pin, `--self-check`), the idea's data stages, `train` where a network is trained (seeds 1337, 2024, 7, idea 100's trainer style), the timing stage, `score` (per tier, idea 93's pooled_core), `summary` (GateSpec decide). Config `configs/node_lod.json` with empty pins. Pure tests only in `tests/`.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/102_occlusion_node_lod/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x102_node_lod.cpp` (plus any `cpp/src/x102_*.hpp/.cpp` it needs), `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/lod_core.py`, `scripts/run_flow.py`, `configs/node_lod.json`, `tests/test_node_lod.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Execution log

2026-11-13: implemented by two haiku workers (C++ and Python); nothing built, run or tested. The main session fixes every TODO(main session) and assumption below before any build (round 50).

Worker report (verbatim):

> Worker B files for idea 102 are written in `playground/102_occlusion_node_lod/`. Nothing was built, run or tested; the tests are written but not executed.
> 
> Files: `scripts/lod_core.py`, `scripts/run_flow.py`, `configs/node_lod.json`, `tests/test_node_lod.py`, `run_all.bat`, `README.md`.
> 
> Stages: source, tool, tree, labels, distance, train, levels, draw, score, summary.
> 
> Assumptions to confirm (the plan does not fix these):
> - Tool CLI beyond the plan's `--mode labels`, `--mode draw` and `--self-check`: I assumed `--tree` (text file: node count, then `left right group` per node), `--level-targets 1,0.5,0.2`, `--psnr-min 40`, and `--arm distance=levels:PATH` (uint8 group levels, views x G). Labels output is `_levels.bin` (views x N). Draw output is idea 92's CSV plus `psnr_db`. `full` and `full_b` are assumed to be the tool's fixed arms.
> - "Largest thresholds" in the plan reads as coarsening only where the labels allow it, so I implemented the smallest safe thresholds. Please confirm.
> - Gate criteria are `median_ratio_vs_distance` and `ci_upper_vs_distance`, because the ratio is against the distance rule, not the full mesh.
> - Order seed 20261320 is my choice; the plan gives none.
> - Trainer hyperparameters are copied from idea 100's config. Loss is cross-entropy over node levels.
> - Idea 100's node box is the centroid bounds, which I used as the node box.
> - All pins and the tool hash are empty, so the flow ends INCOMPLETE until filled.

2026-11-13: planned; workers started on implementation only (no build, no run, no training).

2026-11-13: CLI alignment by a haiku worker (flow side only; nothing built or run), report verbatim:

> Idea 102's flow now builds every tool call from flags the C++ tool accepts. Nothing was built, run or tested. I read the C++ tool but did not edit it.
> 
> Mismatches fixed (flow line -> tool flag):
> - Labels call: `--level-targets` removed; `--psnr-min` -> `--psnr-floor`.
> - Labels output: `_levels.bin` -> `_labels.bin`.
> - Tree file: now the tool's `PARENT G,G,...` subtree form (`lod_core.tool_tree_lines`), replacing the node-count and `left right group` format.
> - Draw call: idea 92's `tool_arguments` replaced by an explicit list with `--mode draw`, `--tree`, `--max-group`, `--order-seed`, `--warmup`, `--repeats`, `--draws`; `--target`, `--shell-distances`, `--directions`, `--margin`, `--level-targets` dropped.
> - Arm files: `distance` and `learned_seed*` now write node levels (views x nodes, uint8) via `distance_node_levels` and `node_levels`, not group levels.
> - Config: `order_seed` is 20261320, not null, so unchanged. PROPOSED wording replaced in the `_comment`. `DECLARED` and the gate sentence untouched.
> - Tests: updated the DECLARED assertion; added a test that every quoted `--flag` in the flow is in the tool source, plus tree-text and node-level tests.
> 
> Not resolved or left as TODO:
> - README still needs the round 50 wording. I did not edit it because it is outside scripts/configs/tests.
> - `run_all.bat` and the tool path `build-variants/x102/...` were not checked.
> - `level_targets` in the config is no longer passed to the tool, which uses fixed 1, 0.5, 0.2 fractions.
> 
> Files: `C:\Users\Gica\Github_Clones\NOSP-\playground\102_occlusion_node_lod\scripts\run_flow.py`, `...\scripts\lod_core.py`, `...\configs\node_lod.json`, `...\tests\test_node_lod.py`.

2026-11-13 (main session, round 50): first build: the tool's self-check failed (its tree tests ran on a tree the rejected-parse tests had reset; fixed). Audit (fable, read-only): two S0, three S1, all fixed by a redesign written by two haiku workers and checked by the main session. S0: (1) the distance baseline was fitted so it never coarsened (the full mesh on almost every view), so the gate would have compared the learned arm with the full mesh; it is now a grid search over (t1, t2) on node-distance quantiles for the most removed triangles with every training pose's estimated error within the 40 dB budget; a guard ends the run INCOMPLETE when any arm is the full mesh on every view; (2) the labels rendered up to two images per visited node per pose (about 1000 hours per 500k mesh); they now render six images per pose (the full mesh, every group at level 1 and at level 2, each with a group-id pass), attribute each pixel's squared error to its group, and pick the levels by a greedy over the tree against the additive error budget 3 W H 255^2 / 10^(40/10) on the CPU. S1: (3) the decimator now snaps every group with one mesh-wide grid per level, so shared vertices stay identical (no cracks); (4) back-face culling is off in every render (clustering can flip triangles); (5) the level network is trained with class weights (labels are mostly level 0). Two of the new self-check expectations and one test were wrong (cover count, cell mean with a vertex counted per use, a triangle count) and were corrected; 53 tests pass. The 40 dB check on the measured draw images stays the gate's (the additive budget is only the labels' estimate). Inherited rules: pin mismatches, no AC power, the renderer, the free-disk limit, a tier with fewer than 3 meshes, a failed A/A, the full-mesh guard; none enforces holes.

2026-11-13, full run: **FAIL**. Full run 2026-11-13 FAIL, 0/3 tiers: pooled learned levels / fitted distance rule 1.0000 (CI upper 1.0000) at T100k, 0.9857 (CI 0.9642-1.0000) at T250k, 1.0000 (1.0000) at T500k; pooled A/A 1.0000-1.0004, half-width 0.05-0.06 % (hardware record INVALID: foreign load up to 14 % from an IDE installer during samples 51-52 and 63; kept as FAIL because the ratios are exact ties and the A/A holds, as for idea 99). The network decided at the root only (the walk visited 1.0-1.1 nodes per view): one level for the whole mesh per view, the same draw as the distance rule on 87-100 % of views. Per mesh, worst seed 0.94-1.11. Both level-of-detail arms draw at 34-45 % of the full mesh's time (reported). The network did decide something (level shares differ from the distance rule) but never per node, so the idea's claim (a level per node) was not tested.

2026-11-14: Re-time 2 (2026-11-14, draw stage, one clean chain): FAIL again, pooled learned / distance 1.0000 (CI upper 1.0000) at T100k, 0.9854 (1.0000) at T250k, 1.0000 (1.0000) at T500k; pooled A/A 0.9996-0.9999, half-width 0.046-0.059 %. Hardware record INVALID again: the foreign load was this session's own git commits (about 110 % of a core at 5 samples) and its read-only/coding agents during the timing (owner rule broken by the main session, not by the run). The verdict stays FAIL with an INVALID record; a third quiet re-time is queued after idea 104, with no commits or agents during the timing.

2026-11-14: Re-time 3 (2026-11-14, draw stage, silent watcher, no session turns during the timing): FAIL again, pooled learned / distance 1.0000 (CI upper 1.0000) at T100k, 0.9858 (1.0000) at T250k, 1.0000 (1.0000) at T500k; pooled A/A 0.9999-1.0001, half-width 0.044-0.053 %. Hardware record INVALID on one sample of 15: 8.6 % (limit 8 %) at 13:50:45Z, two seconds before the run ended, from `git` started by the Claude desktop app when the run wrote its output files; the other 14 samples were clean (at most 2 %). Reading taken [ambigious] [need revision]: the record stays INVALID as run_measured writes it and the verdict stays FAIL (the same in all three re-times); no further re-time of 102 unless the owner asks (the app's refresh on output writes cannot be avoided from inside this session).

2026-11-14: Re-time 4 (2026-11-14, owner asked for a re-run; silent watcher, no session turns): FAIL again, pooled learned / distance 1.0000 (CI upper 1.0000) at T100k, 0.9856 (1.0000) at T250k, 1.0000 (1.0000) at T500k; pooled A/A 0.9999-1.0002, half-width 0.050-0.069 %. Record INVALID again on the last two samples only (8.7 % at 17:12:21Z and 8.0 % at the end, 17:12:29Z): `git` from the Claude desktop app reacting to the run's final output writes; one such git call takes 0.2-0.4 s here but lands in the load sample. Samples 1-14 clean.

2026-11-14: Re-time 5 (2026-11-14, owner asked for another re-run; silent watcher): FAIL, now on a VALID hardware record: pooled learned / distance 1.0000 (CI upper 1.0000) at T100k, 0.9857 (1.0000) at T250k, 1.0000 (1.0000) at T500k; pooled A/A 0.9995-1.0001, half-width 0.051-0.054 %. The end-of-run sample (the desktop app's git) was 6.8 %, under the 8 % limit. The VALID record replaces the INVALID one (owner round 51 item 12); the verdict FAIL stands (five runs, the same tie). No run_measured change was needed (item 24 not used).
