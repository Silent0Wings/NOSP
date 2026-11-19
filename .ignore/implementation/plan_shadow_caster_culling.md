# Plan: shadow-caster culling learned from the light view (idea 109)

**Plan Status:** DONE 2026-11-15: BLOCKED (the baseline keeps 94.5 % of groups at shell 1.75 on T100k_3). Was: REDESIGNED 2026-11-13 (owner round 51, items 5 and 6). Implementation fixed after the pre-run audit; the gate in section 2 is REDESIGNED and tagged [ambigious] [need revision] for the owner to read before any run; a fable re-audit must find no S0 or S1 before the run. Backlog: `shadow-caster-culling`. Folder: `playground/109_shadow_caster_culling/`.

**Source:** the main session's spatial picks of 2026-11-13 (pick 4, `.ignore/ideas_spatial_x_picks_2026-11-13.md`), not yet confirmed by the owner. The owner's line it belongs to: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X". Here the data are light views instead of camera views, and X is the triangles drawn into shadow maps.

## 1. Why

A shadow map is rendered once per light and per frame from the light's point of view. Every triangle inside the light's frustum is drawn into it, even the ones hidden behind other casters or lying where no receiver can see a shadow. Engines cut this with a test of each group's box against the light's frustum. That test ignores what the light actually sees. A network that reads the light's direction and distance can say which tree nodes cast into the shadow map at all, so one test removes a whole subtree of casters before the draw.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

Redesigned by the main session after the pre-run audit of 2026-11-13 (fable, read-only). The audit found that the frustum baseline at the old cameras (field of view 90 degrees, distance shells 2, 4 and 8) kept every group, so the baseline arm was a no-op, and that the holes were never measured on held-out poses. The owner's answer (round 51, item 5): move to light positions where the baseline does real work, gate on the right metric, add the network-must-decide guard and a constant or distance ablation. The new gate sentence is below; the owner reads it before any run.

> for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the held-out light poses (split_light_poses, seed 20261114, distance shells 1.25 and 1.75 times the mesh's bounding radius R about its rig centre, field of view 30 degrees, so the light frustum covers part of the mesh), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over light poses of the GPU time of the shadow-map pass drawing the learned kept mesh (its kept groups from the shadow-caster network at the light pose) / the same pass drawing the light-frustum culled mesh (every group's box tested exactly against the light's view frustum at the pose, the usual engine technique for shadow casters) < 1, and the upper end of its 95 % bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. A run is BLOCKED, never a verdict, when on any mesh and seed the network keeps every group, keeps none, keeps the same groups on every view, keeps exactly the light-frustum groups, or when the light-frustum culling keeps more than 90 % on any shell of the groups. A PASS is unearned, and recorded with the PASS verdict kept, when a calibrated ablation (the constant or the distance rule, each calibrated inside the light frustum to the hole budget) is at least as fast as the network. Per tier, a pooled A/A control (two separate uploads of the full mesh, drawn in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The calibrated constant and distance ablations and the light-visible groups the network drops (holes) are reported only, never a reason to stop the run.

Guards (BLOCKED, never a verdict; the flow raises `Incomplete("BLOCKED: ...")`, checked per mesh and seed):
- the network keeps every group, keeps none, keeps the same groups on every view, or its output is the same on every view (masks stage);
- the network keeps exactly the light-frustum groups on every view (guard stage);
- the light-frustum culling keeps more than 90 % of the groups on any shell, or none (guard stage, per shell: the baseline must do real work). The numpy frustum must agree with the tool's baseline mask.

Unearned, recorded with the PASS verdict kept (owner round 51 item 8): a PASS where a calibrated ablation (constant or distance, each calibrated inside the light frustum to the hole budget) is at least as fast as the network stays a PASS in the decision, and the decision note and gate_summary.md record it as UNEARNED.

Reported, never gated, never a reason to stop: the holes on the held-out poses, the calibrated ablations' k, the nodes tested per light pose, the ONNX inference time per light pose (CPU, Python), the kept groups, and the ratio against the full mesh.

## 3. Design (frozen interfaces for the workers)

### 3.1 Shared basis

- Meshes: idea 96's 9 merged meshes (T100k, T250k, T500k) and their mesh arguments and rig centre, read through idea 96's flow loaded by path (as idea 97 does). Only the mesh and its geometry are used; idea 96's camera views and draw CSVs are not.
- Tree: idea 100's `node_core.build_tree` over idea 79's groups (centroids from idea 79's prepare output under idea 95's `07_prepare/<mesh>/`), loaded by path. The flow writes the tree arrays as a binary file for the tool.
- Pooled statistic and joint CI: idea 93's `pooled_core` (`P.pooled_median_ci`, `P.pooled_control`) and idea 56's draws, through idea 96's loaded modules as idea 97 does.
- Timing recipe: idea 92's (warm-up 5, repeats 20, the idea 80 order rule with one `std::mt19937` stream seeded by `order_seed`), the GL timer of idea 97 (`x97_gl_timer.hpp`, loaded by path, not copied), the RTX 3080 and AC-power checks of idea 92.

### 3.2 Synthetic light poses (deterministic, `scripts/shadow_caster_culling_core.py`)

- Lights are absent from the meshes, so they are generated by `split_light_poses(rig_centre, unit_radius, shells, directions, seed, split)`: `directions` points on a golden-spiral sphere (no random draw), rotated once by a random rotation from `numpy.random.default_rng(seed)`; each direction at each shell distance (1.25 and 1.75 times the mesh's bounding radius R, config) from the rig centre, aimed at it. R is the largest vertex distance from the rig centre, measured by the tool's groups mode. Idea 95's shell radius (`unit_radius`) is about 3.1 times R (audit S0-1, re-audit) and is not used.
- Train split: 256 directions per shell, 512 poses, seed 20261113 (was 64 per shell: audit S2-9). Held-out split: 64 directions per shell, 128 poses, seed 20261114.
- The light's view is a perspective frustum from its position aimed at the rig centre, field of view 30 degrees (config; was 90, under which the baseline kept every group), square shadow map 1024 x 1024, near 0.05 and far 20 times R. Re-audit (2026-11-13): at the earlier shells (2 and 4 times idea 95's radius) the 30 degree frustum still contained 100 % of the vertices; the baseline is now checked in numpy by a test (it must remove at least 10 % of the groups at both shells).

### 3.3 The labels (C++, `nosp_x109_shadow_caster_culling --mode labels`)

- Visible means "owns at least one shadow texel" at the shadow map's own resolution: a depth prepass draws every group, then one `GL_SAMPLES_PASSED` query per group draws that group with depth writes off. A group is visible when some of its fragments pass against the prepass depth, i.e. it is the front-most surface at one texel.
- Run on the training poses (labels for the network and tau) and on the held-out poses (labels for the hole share only).
- Output `PREFIX_visible.bin`: uint8 (poses, G) row-major, 1 = visible. The rows are the `--lights` rows in order.
- Changed 2026-11-13 from the 128 x 128 ray grid of the first plan: the texels are the exact definition, and the grid could miss a thin caster that a texel sees.

### 3.4 The network (idea 100's trainer, `train_node_net`, called by the flow)

- Input per light pose, 5 floats (`light_features`): unit(light - rig) (3), log(|light - rig| / unit_radius), and 1.0 (bias). Light position only; no per-node feature.
- Output: one logit per tree node (multi-label, BCE), the node labels being `node_labels` of the visible groups over idea 100's tree. Three hidden layers of 256, seeds 1337, 2024, 7, idea 100's learning rate, patience, validation fraction and threads; the trainer and its ONNX export (input "camera", output "keep_prob", both read from the session by the flow) are idea 100's, called by path. The sha256 of each export is recorded in the run (the run's record, not a pin).
- Threshold per seed: `choose_threshold` returns the largest tau whose walk drops at most `hole_budget` (config 0.001) of the visible groups over the held-out tenth of the training poses (idea 100's split), so tau is not fitted on the poses the network was trained on. The walk is idea 100's `walk_batch`, passed in.

### 3.5 The walk, the masks, the guards and the ablations (pure, `shadow_caster_culling_core.py` plus idea 100's `walk_batch`)

- For each held-out light pose: ONNX inference at the light features (timed, reported), the walk at tau, and the row written to `heldout_seed{S}_mask.bin`: uint8 (poses, G), 1 = the group is drawn into the shadow map, in the order of the light rows file.
- Guards (section 2): `degenerate_reasons` in the masks stage; `baseline_reasons` and the "changes nothing beyond the baseline" check in the guard stage. Holes are reported only (re-audit S1-4: holes never stop the run).
- Ablations, first seed only (re-audit 2: calibrated inside the light frustum, because the unrestricted k collapsed to the whole mesh): `constant` keeps, per view, the k most often visible groups (fit tenth of the training labels) among the groups the light frustum keeps for that view; `distance` keeps, per view, the k frustum groups nearest the light. k is the smallest whose pooled drop share on the calibration tenth is within the hole budget (`smallest_budget_k`, a bisection; the share is monotone in k). The same k is drawn on the held-out views. Both are reported, never gated; the time comparison makes a PASS unearned when an ablation is at least as fast (section 2).

### 3.6 The draw (C++, `--mode draw`)

- Per held-out light pose: the arms are uploaded once (outside the timer); then the arms are timed in rounds (5 warm-up, 20 timed) in idea 80's order (no arm twice in a row, also across rounds). Each timed query is 64 draws of the arm's kept mesh; the shadow map is cleared and the light matrices set before the query starts, so the timed region is the draws only.
- The pass is depth only: colour writes off, depth test and depth writes on (audit S1-6).
- Arms: `full` and `full_b` (A/A: two separate uploads of the full mesh), `lightfrustum` (the baseline: groups whose box meets the light's view frustum, six planes, field of view 30 degrees), `net_seed{S}` (the mask of 3.5 for each seed), `const_ablation` and `dist_ablation` (3.5).
- Output `PREFIX_shadow.csv`: columns `pose,arm,casters,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median`, with `#` header lines (one key=value per line): tool, renderer, vendor, power_start, power_end, allow_battery, adjacent_same_mesh (0), order_seed, warmup, repeats, draws, map, near, far, poses, groups, discrete_exports. The flow reads it with its own reader (`read_shadow_csv`) and checks the header (`header_problems`), the renderer (RTX 3080) and the row count.
- Power: the AC-line check (`src/tools/PowerStatusWin.cpp`, compiled by path) at the start and the end; exit 3 when the start is not on AC, unless `--allow-battery`.
- `PREFIX_lightfrustum_keep.bin`: the baseline's mask (uint8, poses x G), read by the guard stage.

### 3.7 The flow (`scripts/run_flow.py`)

- Stages: `source` (pins and idea 96's recorded mesh inputs), `tool` (pin, `--self-check`), `tree` (the tool's groups mode, checked against idea 95's groups.csv; then node_core.build_tree over the centroids), `poses` (3.2, train and held-out, as CSV), `labels` (3.3, both splits), `train` (3.4), `masks` (3.4 to 3.5, guards), `draw` (3.6), `guard` (section 2), `score` (per tier, pooled_core: net over `lightfrustum`, and the full A/A control), `summary` (GateSpec decide, `gate_summary.md`).
- `configs/shadow_caster_culling.json`: light poses (shells 1.25 and 1.75 times R, field of view 30, 256 and 64 directions), draws 64, repeats 20 (quick 3), seeds, hole budget 0.001, order seed 20261309, empty pins and `tool_sha256`, the training steps.
- `tests/test_shadow_caster_culling.py`: pure tests only (the gate text in this plan, the spec, the light poses, the features, the threshold on a hand case, the guards, the ablations, the CSV reader and header checks, the stage list, the tool's text).

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/109_shadow_caster_culling/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x109_shadow_caster_culling.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/shadow_caster_culling_core.py`, `scripts/run_flow.py`, `configs/shadow_caster_culling.json`, `tests/test_shadow_caster_culling.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Limits

- The baseline is the usual engine test (box against the light's frustum). It is cheap on the CPU and removes nothing inside the frustum; the network must gain on what lies inside it. At a 30 degree field of view the frustum removes the groups off to the side; at 90 degrees (the first plan) it removed nothing.
- The network sees only the light position, so a moved light needs new labels only where its direction changes; a moving object or a changed mesh needs new labels and training.
- The labels are the texels of one 1024 x 1024 shadow map per light; a group that owns no texel from a light is labelled hidden, so its drop is not counted in the hole budget.
- One shadow map per light, no cascades; the shadow-map size is fixed at 1024.
- Synthetic light poses stand in for real lights; the owner's real light paths are not used.

## 6. Execution log

2026-11-13: planned; workers started on implementation only (no build, no run, no training, no tests, no git). The gate is PROPOSED; the owner must confirm it before any run. Open items are marked `TODO(main session)` in the code.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 109 is written as implementation only. Nothing was built, compiled, trained, tested or run.
> 
> Files:
> - `C:\Users\Gica\Github_Clones\NOSP-\.ignore\implementation\plan_shadow_caster_culling.md`
> - `C:\Users\Gica\Github_Clones\NOSP-\playground\109_shadow_caster_culling\` (scripts, configs, tests, cpp, run_all.bat, README.md)
> 
> Gate (PROPOSED, owner to confirm): per size tier, the learned shadow-caster kept mesh over the light-frustum culled mesh has a median ratio below 1 and a 95 % CI upper below 1, with the A/A control within 0.5 % half-width and 0.25 % of 1.
> 
> TODO(main session):
> - Read idea 79's prepare output (groups and triangle-to-group map).
> - Confirm idea 96's inputs carry `unit_radius`.
> - Wire idea 100's `train_nodes.py`.
> - Add idea 79's closest-hit code for labels mode.
> - Wire the AC-power check.
> - Match the header keys to idea 87's `read_draw_csv`.
> - Fill the tool and network pins after build and training.

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Idea 109 audit (read-only)**
> 
> **S0**
> 1. Baseline never acts. `run_flow.py:332-333` sets near 0.05u, far 20u; lights sit at 2u/4u/8u aimed at the rig centre with fovy 90 (`configs:36-39`). Half-width at the centre is >= 2u, so every group box passes `BoxMeetsFrustum` at every pose: `lightfrustum` == `full`, exactly idea 102's fitted-baseline failure. Fix: either name `full` in the gate honestly, or give the baseline work (light-side back-face per group as idea 100, or a frustum fitted to a receiver patch smaller than the mesh).
> 2. No held-out hole check. Labels exist only for train poses (`labels_stage` `:246`); `hole_share_calibration` is on the same 192 poses the net and tau were fitted on (`masks_stage:304,312`). A net overfit to 192 rows can drop light-visible casters on held-out poses and PASS. Fix: run labels on `heldout_lights.csv` too, report held-out hole share, raise `Incomplete` when it exceeds, say, 10x `hole_budget`.
> 3. No degenerate-arm guard. If tau = 0 (net keeps all) or the net mask equals `lightfrustum` on every pose, the flow still scores. Add an `Incomplete` in `masks_stage` when `kept.all()` or kept == baseline mask for every pose per seed.
> 
> **S1**
> 4. CSV columns mismatch: tool writes `pose,arm,casters,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median` (`cpp:480`); `G.read_draw_csv` (`gpu_core.py:85,106`) demands `view,entry,arm,kept_triangles,median_ns,min_ns` and raises ValueError. `draw_stage:343` and `score_stage:371` both die; `_direction_sums:154` reads `gpu_ns_median` from rows that would hold `median_ns`. Write an own reader in the core.
> 5. Header keys mismatch: `header_problems` (`gpu_core.py:29,141-153`) needs `vendor,power_start,power_end,adjacent_same_mesh`; tool writes none (`cpp:473-479`), so the draw stage always StepFails. Add `GetSystemPowerStatus` (idea 97 `nosp_x97_pick_cost.cpp:706-811`), `# power_start=.. power_end=.. allow_battery=..`, `# vendor=`, `# adjacent_same_mesh=0`, and exit 3.
> 6. Not a depth-only pass: `DrawShadowPass` (`cpp:304-313`) never calls `rlEnableDepthTest()` or `rlColorMask(false,...)` though the header claims both; BeginTextureMode leaves depth off, so it times a colour draw with no depth test. Add both after `BeginTextureMode`, restore after.
> 7. Labels mode is a stub (`cpp:363-368`, exit 2) -> `labels_stage:252` StepFails, run ends ERROR not INCOMPLETE. `_groups_for` (`run_flow.py:128`) raises Incomplete, and idea 100 reads only `groups.csv` (no triangle-to-group map); no idea 79 file for `group_of.bin` is identified. Train stage: idea 100's `train_node_net` (`train_nodes.py:41,128`) exports input name `"camera"`, takes node labels (N), not group labels (G); `_infer:147` feeds `"light"`. Convert with idea 100's `node_labels` and rename or feed `"camera"`.
> 8. Timer destroyed after `CloseWindow()` (`cpp:454,549`, `~GpuDrawTimer` at scope exit) -> GL calls without a context; scope the timer or close the window last.
> 
> **S2**
> 9. Training set is 192 poses (3 shells x 64), minus idea 100's val split, for a 5->256x3->N net: raise train directions (e.g. 256) or add shells.
> 10. `MakeFrustum`/`MatrixLookAt` world up (0,1,0) degenerate for near-vertical lights (`cpp:489,298`); pick up from the smallest |fwd| component.
> 11. Depth clear (`cpp:307`) sits inside the query for all arms; constant cost pushes ratios toward 1 (conservative, document or clear outside).
> 12. Test `test_tool_pin_and_digests_empty_until_built` (`tests:133-138`) asserts the stale empty pins and will fail once pinned.
> 
> **S3**
> 13. `allow_battery` in config but `--allow-battery` never passed; the tool's `--mode labels` receives no `--near/--far`; plan's "hole share on held-out poses" and idea 93 `min_free_gb` check are not wired.
> 
> Cost: labels trivial, training minutes, draw ~192 poses x 6 arms x 25 rounds x 64 draws ~1-2 h total; memory ~100 MB. Feasible.
> 
> NEEDS REDESIGN: the frustum baseline is structurally a no-op at these poses and held-out holes are never measured, so any PASS would be unearned regardless of the S1 fixes.

2026-11-13: fixes after the pre-run audit (worker)

- Redesign (owner round 51 items 5 and 6): the light fields of view are 30 degrees at shells 2 and 4 (the baseline now removes groups); the gate sentence is REDESIGNED and tagged [ambigious] [need revision]; a guard stage (baseline does work, network changes something) is added; the network guard and the held-out hole guard (above 10 x the budget) raise BLOCKED; the constant and distance ablations are reported.
- S0-1 (baseline a no-op): fixed by the field of view and shells above; `baseline_reasons` blocks a baseline that keeps more than 90 % or none.
- S0-2 (holes never measured on held-out poses): labels now run on the held-out poses too; the hole share there is reported and blocks above 10 x the budget.
- S0-3 (no degenerate-arm guard): `degenerate_reasons` in the masks stage (keeps all, none, the same on every view, output the same on every view) and the same-as-baseline check in the guard stage.
- S1-4 (CSV columns): the flow has its own reader (`read_shadow_csv`); the tool writes the columns it reads.
- S1-5 (header keys): the tool writes power_start, power_end, allow_battery, adjacent_same_mesh, vendor and the recipe keys; `header_problems` checks them; the power check is the repository's AC-line check (exit 3).
- S1-6 (not depth only): the pass sets depth test and depth writes on, colour writes off, and restores colour writes.
- S1-7 (labels a stub, train not wired): the labels mode is implemented (depth prepass and SAMPLES_PASSED queries, the map's own texels); the train stage calls idea 100's `train_node_net` on the node labels; the ONNX input and output names are read from the session.
- S1-8 (timer after CloseWindow): the timer is released before CloseWindow; the labels mode deletes its queries before CloseWindow.
- S2-9 (192 train poses): 512 training poses (256 directions per shell, 2 shells).
- S2-10 (degenerate up vector): the basis takes world z when the aim is near vertical; the view uses the same up.
- S2-11 (clear inside the timed region): the clear and the matrices are set before each query; the timed region is the draws only.
- S2-12 (stale test): the pin test checks that the pins are all empty or all set.
- S3-13 (near and far not passed to labels; allow_battery not passed): both passed now.
- Resolved 2026-11-13 (second pass, coordinator's request): (a) the triangle-to-group map is idea 79's grouping, computed by the tool's groups mode (idea 79's `AnalyseTopology` and `BuildGroups`, compiled by path, the same grouping idea 100 and 103 use); the flow checks its per-group triangle counts against idea 95's groups.csv group for group (`group_count_problems`), so no separate map source is needed; (b) `unit_radius` is read from idea 95's prepare state and the source pins follow idea 103's pattern (idea 96 and 95 states, group pins, verified against the files). No TODO(main session) remains in the flow or the tool.
- Cost estimate (not measured): labels, 640 poses x 9 meshes, minutes to under an hour; training, minutes per network on CPU; draw, 128 poses x 8 arms x 25 rounds x 64 draws, about 1 to 2 hours for all meshes; GPU memory about 150 MB at 500k triangles (kept meshes are freed per pose). Total under 6 hours on the RTX 3080 laptop, if the group count stays in the low thousands.
- Not built, not run, not trained. Nothing is pinned; the tool and networks are the main session's after the build.

2026-11-13: re-audit fixes (worker, owner's re-audit: NEEDS REDESIGN)

- S0-1 (baseline a no-op): the light shells are on the mesh's own bounding radius R (largest vertex distance from the rig centre, written by the tool's groups mode), at 1.5 R and 2.5 R, field of view 30 degrees; idea 95's shell radius (about 3.1 R) is no longer used. A numpy test (`box_meets_frustum`) asserts the baseline keeps at most 90 % of 400 surface boxes at both shells.
- S1-2 (raw line breaks in RunGroups string literals): fixed, `\n` escapes.
- S1-3 (`source95_root` undefined): defined from the config's idea 95 root.
- S1-4 (holes stopped the run): `hole_reasons` removed from the flow's raise and from the core; the held-out hole share is reported; the clause is out of the gate, this plan, the README and the tests.
- S1-5 (ablations tied by construction): the constant and distance ablations are calibrated to the hole budget on the calibration tenth (smallest k with drop share <= budget, `smallest_budget_k`), then the same k on the held-out poses; the summary records an unearned PASS when an ablation is at least as fast as the network.
- S2-6 (test pinned to the empty tool digest): the test accepts an empty pin or a 64-hex digest.
- Gate: REDESIGNED heading kept; tags kept; the new sentence is section 2 (the ablation and unearned rule added, the hole clause removed).
- Still open: the tool's pin (after the build, main session).

2026-11-13: second re-audit fixes (worker; owner: READY AFTER FIXES, S1-1, S1-2, S1-3, S3)

- S1-1 (baseline above 90 % on 6 of 9 meshes at 2.5 R): the shells are 1.25 R and 1.75 R (real-mesh keeps 29-69 % and 50-89 %); the guard is per shell (`baseline_reasons` on each shell's rows), and the numpy frustum must agree with the tool's baseline mask (0.1 % tolerance). The test uses the re-audit's real-mesh ranges (config re_audit_keep_ranges), not a unit sphere.
- S1-2 (calibrated ablations collapsed to the whole mesh at k of 99.3-99.9 % of G): the ablations are calibrated inside the light frustum: per view, the constant set and the nearest-centroid rule only take frustum groups (the tool's groups mode now writes the group boxes, `_boxes.bin`). The frustum-kept share and each ablation's kept share are recorded.
- S1-3 (unearned PASS blocked): the PASS verdict is kept; the decision note and gate_summary.md record UNEARNED. The gate sentence and this plan say so.
- S3 (stale 10 x text): removed from the flow, the README and the tests; the README card is redesigned, not proposed.
- Open: the tool's pin (after the build, main session).

2026-11-15 (main session): built into build-variants/x109; 17 pins, --self-check ok; the catalog gate_note still said PROPOSED (a test checks the card): set to REDESIGNED; the draw stage did not create its mesh folder (the tool could not write run_shadow.csv): fixed; 62 tests pass. Quick run (second, never a verdict): every stage ran; INCOMPLETE at the guard on the 1160-triangle quick mesh (light-frustum culling keeps 90.8 % of groups at shell 1.25, above 90 %). Full run next (plan: 1-2 h).

2026-11-15: BLOCKED 2026-11-15 (full run, hardware record VALID; the draw ran): the degenerate-baseline guard ended the run INCOMPLETE: on T100k_3 at light shell 1.75 the light-frustum culling keeps 94.5 % of the groups, above the 90 % limit (the baseline does almost no work there). The network decided (kept 47-76 % of groups per mesh and seed, held-out holes 0.06-0.11 %, reported). Reading taken [ambigious] [need revision]: round 51 item 9 allows loosening a stop-the-run guard step by step (logged, then confirmed on fresh views or seeds), but this guard enforces item 5 (a baseline that does real work), so it is not loosened without the owner; recorded BLOCKED. Owner option: loosen to 95 % for shell 1.75 and confirm on fresh seeds, or gate only the shells where the baseline culls.
- 2026-11-17 (tools/runq/record_verdict.py): full run FAIL 0/3: median_ratio_vs_lightfrustum 1.3346 at T100k, 0.9884 at T250k, 1.1852 at T500k; ci_upper_vs_lightfrustum 1.3898 at T100k, 1.0224 at T250k, 1.2424 at T500k; pooled A/A ratio 1.0000-1.0001, half-width 0.0001149-0.0002238. Hardware record VALID. owner_decisions item 108.
