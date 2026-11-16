# Plan: a frustum test that stops early on tree nodes fully inside the view (idea 120)

**Plan Status:** REDESIGNED 2026-11-13 (owner round 51, item 5: "move to camera positions or scenes where the baseline does real work and gate on the right metric"). The gate in section 2 is tagged [ambigious] [need revision] for the owner to read; not built, not run; a fable re-audit comes before any run. Folder: `playground/120_frustum_early_stop/`. Backlog entry: to be added by the main session as a speculative entry, not yet in `.ignore/todo/todo.md`.

**Source:** the main session's list of 2026-11-13 (the "spatial x picks" list, `.ignore/ideas_spatial_x_picks_2026-11-13.md`, pick 15): a frustum test that stops early on nodes fully in view. Owner's line: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X". This idea cuts node box tests (frustum culling) and uses camera views.

## 1. Why

A hierarchical frustum walk tests every reached node's box against the six view planes (Ericson, *Real-Time Collision Detection*, ch. 7). A node whose box is fully inside the view needs no test for its children, and that stop is exact. A network that reads the camera position and look direction can say, before any test, that a node is surely inside the view; those nodes are accepted with no box test at all. The gain is the test cost that is left; the cost of a wrong accept is extra kept groups (overdraw), reported and not gated.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

Second redesign after the fable re-audit (NEEDS REDESIGN: band empty on T100k_3; off-distribution training views; inference outside the metric). Redesigned by the main session after the owner's answer (round 51, item 5: camera positions or scenes where the baseline does real work, the right metric, the network-must-decide guard, a constant or distance ablation). The owner reads this tagged sentence before any run; the fable re-audit comes first. The earlier PROPOSED gate (denominator: the standard walk, on idea 89's far cap views at 2, 4 and 8 unit radii) is withdrawn: at those cameras the whole mesh lies in the view, so the baseline culls nothing and the exact early stop accepts the root at once, and the ratio measured the exact stop, not the network.

> for every size tier of idea 95 (T100k, T250k, T500k) where meshes apply, on idea 96's 9 merged meshes, on 48 of idea 95's measured camera poses per mesh (each kept where the exact early-stop walk tests between 5 % and 80 % of the tree's nodes, drawn with seed 20261121), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the frustum walk with the learned early stop (a node whose keep_prob is at least tau_hi is accepted with no box test, and a node whose box is fully inside accepts its subtree) / the same pooled sum for the exact early stop alone (a node whose box is fully inside accepts its subtree) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1; and the same two numbers for the standard hierarchical frustum walk (every reached node's box tested against the six planes) in place of the exact early stop, both < 1. Per tier, a pooled A/A control (the hierarchical walk timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the learned output is degenerate on any mesh and seed (the same on every view, keeps or drops every node, or changes no decision beyond the exact early stop), the verdict is INCOMPLETE, recorded BLOCKED. The distance-rule ablation, the extra kept groups and the missed kept groups are reported only; the learned walk plus its inference per view against the exact early stop is reported beside the gate, and a PASS whose learned walk plus inference is not faster, or whose distance rule is at least as fast as the learned walk, is marked unearned in the summary.

Reading of the sentence (for the owner, [ambigious]): (a) the "right metric" is the learned walk against the exact early stop, because the network's own contribution is what is left after the exact stop; the standard walk is kept as a second criterion, so the learned walk must also beat it. (b) "the baseline does real work" is the 5 % to 80 % band of the exact early-stop walk's tested nodes (re-audit S0-1: the standard walk's share is 0 or 1 at these cameras), chosen from geometry only, before training (no network, no timing). (c) "degenerate" is read as in the owner's rule 3, with "changes nothing beyond the baseline" taken as "changes no box test beyond the exact early stop" (the baseline of a learned arm is the exact stop it extends). (d) Extra kept groups (wrong accepts) are reported, not gated, as the common rules say; the training shells cover the evaluated shell so the threshold is calibrated where it is used (audit S0-3, option 2).

Baseline: the standard hierarchical frustum walk over the same tree (Ericson 2005, ch. 7; positive and negative vertex tests) and the exact early stop (the same walk with an inside box accepting its subtree), both timed on the same views in the same rounds. CPU only, so the renderer is not part of the gate (no GPU is timed).

Ablation (report only): the distance rule, a keep probability per node of 1 - d / d_max (d the camera to the box centre, d_max the largest such distance in the view), with the same threshold rule and the same calibration views.

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses through idea 96's flow, loaded by path as idea 97 does; idea 100's tree (`node_core.build_tree`) over idea 79's groups; idea 100's `train_node_net` and `predict_keep` (ONNX); idea 93's `pooled_core` for the per-tier pooled median and joint CI; idea 92's bootstrap constants (K, BAR).

### 3.1 Data and tree (per mesh, pure)

- Leaves are this idea's own triangle groups (`morton_groups`), not idea 79's: idea 79's `groups.csv` has a centroid per group but no bounds and no triangle membership (its `groupOf` is in memory only), so its groups cannot be rebuilt or bounded from the files. The groups are read from idea 96's merged OBJ (idea 95's `04_merge/<mesh>.obj`, path in idea 96's state as the `--mesh` argument; triangle count checked against the state): triangles sorted by the Morton code of their centroid within the mesh box (10 bits per axis, ties by triangle index), cut into runs of 64 triangles (`group_triangles`). Each group has the mean of its triangle centroids (for the topology) and the bounds of its triangle vertices (for the boxes), so the boxes are conservative.
- `build_tree` (idea 100, unchanged) gives the topology over the group centroids, with the triangle counts; `bound_boxes(left, right, group, group_lo, group_hi)` gives each node's box bottom-up (leaf: its group's bounds; inner: union of the children).
- The tree file (`tree.bin`, layout in 3.4) is read by the tool.

### 3.2 Views (per mesh, seeded)

- Evaluated views: idea 95's measured poses of the mesh (`05_costs/<mesh>/poses.csv`: eye, real look target, fovy 45 as idea 96's state records it; the rows are read by index). A pose is a candidate when the exact early-stop walk tests between 5 % and 80 % of the tree's nodes (`band`, chosen from geometry before training; the standard walk's share is 0 or 1 at these cameras, so it was not usable); candidates exist only where the baseline culls a real share. 48 are drawn from the candidates with `pick_views` (seed 20261121). Fewer candidates than 48 is BLOCKED. The poses of idea 95 are geometry only; no network or timing enters the choice. Idea 96's far cap views are no longer used (the whole mesh lies in their frustum; the baseline culls nothing there).
- Training views: `split_views` (a uniform direction, a uniform radius in the range of the kept candidates' distances to the rig (per mesh, in unit radii, from geometry only), the look point at the rig centre (target_frac 0.0, second re-audit: the unit is 3 mesh radii, so a 0.2-unit look ball put the look point 0.6 mesh radii off-centre while the evaluated poses look at the rig), seed 20261122). Their labels are `classify_nodes(...) == INSIDE` (a node whose box lies fully inside the view). The radii are matched to the kept poses, so the training distribution covers the evaluated one (re-audit S0-2: with radii [0.15, 0.6] and a 0.5-unit look ball the INSIDE share was 0.18 against 0.6 to 0.9 on the evaluated poses, which look at the rig). The INSIDE share of the training, calibration and evaluated views is reported for every mesh; a large gap between them is a finding, not hidden.
- Calibration views: the same generator with seed 20261124, 300 views per mesh, their own INSIDE labels. The threshold tau_hi and the distance rule's threshold are chosen on these, not on the early-stopping split of training (audit S2-11).
- Unit radius per mesh: `unit_radius_from_distances` (idea 96's shell distances; the far shells are the radius scales 2, 4 and 8, so the unit is the first distance over 2; the ratios are checked). The unit is 3 mesh radii (about 3 times the mesh's bounding radius), so all distances in unit radii are small fractions of the scene.
- View planes: `view_proj` (OpenGL, the pose's fovy, aspect of idea 95's image, near 0.05 and far 10 unit radii) then `frustum_planes` (Gribb and Hartmann). Stored as float32 (V, 6, 4).
- Direction ids for the joint bootstrap: the evaluated view index 0 to 47 in every mesh (one view per direction; the meshes are independent, so the shared index set is a resampling device only).
- Synthetic content: the training and calibration views and the look points come from the seeded `split_views` function (repo rule 9). Nothing else is synthetic: the meshes and poses are idea 95's and idea 96's.

### 3.3 The walk (C++ tool and the pure reference)

- The baseline `hier`: from the root, every reached node's box is classified (Outside, Intersect, Inside); an Outside node drops its subtree; every other node's children are reached; a reached leaf that is not Outside keeps its group. Box tests counted.
- `exact` (the exact early stop): as `hier`, but an Inside node accepts its subtree (every leaf under it kept, no further test). Exact: the kept set equals `hier`'s.
- `net_seedS` (the learned early stop): as `exact`, plus a node whose keep probability is at least `tau_hi` is accepted with no box test. Can keep groups outside the view (extra kept groups); can never drop a group that `hier` keeps (checked by the tool: missed groups must be 0). Each probability accept is counted in its own column (`prob_accepts`), so a degenerate arm is detectable (audit S0-2).
- `dist` (ablation, report only): the same walk with the distance rule's probabilities and its own threshold.
- Probabilities per view: `predict_keep` of the network on the evaluated view features (float32 (V, N), row-major), computed offline in the flow and read by the tool.
- Timed work: the kept array is cleared once per view outside the timing and is not cleared inside the walk (audit S3-13); the timed walks only write 1s into it.

### 3.4 Network, threshold and binary files

- Network: idea 100's `train_node_net` (MLP, three hidden layers of 128 (was 256; the output layer of N nodes dominates the cost, see section 5), Adam, full batch, early stop on a held-out tenth of the training views, at most 1500 steps, patience 150), seeds 1337, 2024, 7; features are 8 floats per view: unit(camera - rig) (3), log(|camera - rig| / unit_radius) (1), bias (1), the unit look direction (3). Labels: INSIDE per node (multi-label, BCE with a positive weight). Idea 100's module declares 5 features; the flow sets `N_FEATURES` to 8 on its own private instance of that module (asserted to be 5 first). Idea 100's file is not edited.
- Threshold `tau_hi` per seed: `choose_accept_tau(probs, inside, budget 0.001)` on the calibration views (section 3.2): the lowest tau whose accepted nodes are wrong (not fully inside) for at most 0.1 % of the accepted nodes; inf when none qualifies.
- Network-must-decide guard (owner rule 3), per mesh and seed, before any timing: BLOCKED (INCOMPLETE, never a verdict) when (a) the evaluated output is the same on every view (largest spread of any node over the views at most 1e-6), or (b) it keeps or drops everything at tau_hi (accepted share 0 or 1, tau_hi inf included). After timing, also BLOCKED when (c) the learned arm accepts no node by probability on any view, or (d) its box tests equal the exact arm's on every view (no decision beyond the exact early stop).
- Distance rule (ablation, report only): `distance_probs` (1 - d / d_max per view, d the camera to each box centre), tau by the same `choose_accept_tau` on the calibration views; no guard.
- `tree.bin`: int32 N; then left, right, group (int32, N each); then box_min and box_max (float32, (N, 3) row-major each). Little endian. Size 4 + 36 N bytes.
- `planes.bin`: float32 (V, 6, 4) row-major, 24 values per view: n_x, n_y, n_z, d per plane, planes in the order left, right, bottom, top, near, far.
- `probs_seedS.bin`: float32 (V, N) row-major, keep probability per view and node.

### 3.5 Tool CLI and output CSV (`nosp_x120_frustum_early_stop`, CPU only, no GL)

- `--self-check`: the walk on a three-node tree, by hand (expected counts in the source). Exit 0 on pass.
- `--tree FILE --planes FILE [--probs NAME=PATH]... --arm NAME=KIND ... --out PREFIX [--warmup W] [--repeats R] [--walks K] [--order-seed S]`. KIND: `hier`, `exact`, or `learned:PROBSNAME:TAUHI`.
- Timing: per view, each arm's walk is run `K` times per timed sample (`walks`, 64), `R` timed samples after `W` warm-up samples (`warmup` 5, `repeats` 20); each sample is the mean walk time in ns. The order rule (idea 80's, owner rule 4): a seeded shuffle of the arms per (view, repeat) (SplitMix64, order seed 20261120); a shuffle whose first arm is the arm that ran last in the previous repeat (across views too) is drawn again, so no arm runs twice in a row (audit S2-9).
- Inference cost (re-audit S1-3): the network's own cost is timed one view per call (ONNX, one thread; about 1.6 M MACs per view against a walk of about 30 us), stored per view, and added to the learned walk's time per view for the reported line "learned + inference / exact" (not gated; see section 2 and the summary marks).
- Summary marks (re-audit): a PASS is marked UNEARNED as a saving when the learned walk plus inference is not faster than the exact stop (ratio at least 1), and as UNEARNED when the distance rule is at least as fast as the learned walk.
- Extra kept groups (re-audit S2-4): mean and per-view maximum are reported per mesh.
- Power: the header records `# power,ac|battery|unknown` (Windows AC line status, read once before the timed loops; audit S2-12). The flow requires `ac`.
- Output `PREFIX_walk.csv`: `#` header lines (tool, order_seed, warmup, repeats, walks, nodes, groups, views, power, sink), then the columns `view,arm,box_tests,accepted_nodes,prob_accepts,kept_groups,extra_groups,missed_groups,cpu_ns_median,cpu_ns_min`. The counts come from one untimed walk per arm, from a cleared kept array; extra and missed are counted against the `hier` walk of the same view.
- Self-check: the three-node tree, with the expected counts of all three walks, including `prob_accepts` of the learned walk.

### 3.6 The flow (`scripts/run_flow.py`)

- Stages: `source` (pins, idea 96's mesh list read), `tool` (pin, `--self-check`), `tree` (3.1), `views` (3.2), `train` (3.4, three seeds), `probs` (3.4: ONNX per view, timed; tau_hi on the calibration views; the guard), `timing` (3.5 per mesh; header, rows, missed groups, the learned-arm guard), `score` (per tier: idea 93's pooled medians against the exact stop and against the standard walk, joint CIs, A/A control of `hier_b` over `hier`), `summary` (GateSpec decide with four criteria, `gate_summary.md`, the distance rule and the per-mesh figures reported).
- `configs/frustum_early_stop.json`: all pins empty, `tool_sha256` empty, the two `state_sha256` empty. An empty pin ends the run INCOMPLETE at the source stage.
- `tests/test_frustum_early_stop.py`: pure tests only (gate verbatim in this plan, gate spec consistency, frustum math on a view, the view and pick draws, the triangle groups and their bounds, the OBJ reader, the walk semantics on a three-node tree, the threshold on a hand case, the distance rule, the guard, the binary layouts, the stage list, the network width override, the no-push_back and no-clear rules of the walk).

Cost estimate (the first full run, this laptop, CPU only, no GPU memory): training is the long stage, 27 networks of 128-wide layers over about 360 fit rows and up to about 15,000 node outputs, at most 1500 full-batch steps each, about 1 to 3 minutes each, so about 0.5 to 1.5 hours; the walks are 9 meshes times 48 views times 7 arms times 25 repeats times 64 walks, a few hundred walks of at most about 0.3 ms each, about 15 minutes; the views stage walks 1440 poses per mesh for the band, about 1 minute per mesh. Total about 1.5 to 2.5 hours, under the 6-hour limit. Resident memory: the trees and labels a few hundred MB at most on the CPU; no GPU.

### 3.7 Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/120_frustum_early_stop/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x120_frustum_early_stop.cpp`, `cpp/src/x120_walk.hpp`, `cpp/src/x120_io.hpp`, `cpp/src/x120_io.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/frustum_early_stop_core.py`, `scripts/run_flow.py`, `configs/frustum_early_stop.json`, `tests/test_frustum_early_stop.py`, `run_all.bat`, `README.md` |

Written by the main session's implementation pass on 2026-11-13. The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 4. Limits

- Ceiling (second re-audit): an oracle that knows every node's inside/outside answer cuts about 18 % of the exact walk's box tests on these views; the learned walk cannot cut more than that share of its tests, and the summary's box-test columns show how much of the ceiling it reaches.
- The gate's denominator is the exact early stop, so the gate credits the network only with what it adds beyond the exact stop; the standard walk is the second criterion, and both ratios are reported with the exact-over-standard figure.
- CPU time of a walk, hot and in cache, repeated on one view. A real frame's walk is colder and interleaved with other work; the number is a floor on the walk's cost, not a frame time.
- A wrong accept is overdraw, not a visible error by itself; the frame cost of the extra groups is not timed here (no draw is timed; idea 92's draw tool would be needed for that).
- The network sees the camera and the look direction only. A moving object, a changed mesh or a new light needs new views, labels and training.
- The threshold is calibrated on held-out training views of the same mesh; a new mesh needs its own tree, views and network.

## 5. TODO(main session), before the first run

Closed by the 2026-11-13 fix pass (worker; see section 6):
- The group reader: own Morton groups from idea 96's merged OBJ (3.1); idea 79's groups cannot be bounded from its files.
- The poses reader: the `# poses=` line is skipped; the columns are the header's (`index, px, py, pz, tx, ty, tz, fovy, ...`).
- The unit radius: per mesh from idea 96's shell distances (`unit_radius_from_distances`); the config key is removed.
- The network width: the flow sets 8 on idea 100's private module instance (asserted 5 first); idea 100 is not edited.
- The power check: the tool writes `# power,ac|battery|unknown`; the flow requires `ac`.
- The order rule: idea 80's rule as the brief states it (no arm twice in a row, across rounds and views); the tool implements it (3.5).

Still open (main session, before the first run):
- Pins: the six `pins` entries of this idea's config (idea 96's and 95's code, configs and the pooled and node modules) and the two `state_sha256` values are empty; fill them after reading each file and state.json.
- `tool_sha256`: empty until `cpp/build_tool.bat` has built the tool; fill with its digest after the build and self-check.
- The Windows AC check and the self-check are only run in the flow; no build or run was made in this pass.
- The fable re-audit of this redesign (owner round 51 item 5): no run before it reports no S0 or S1.

## 6. Execution log

2026-11-13: planned; implementation only (no build, no run, no training, no git). The gate is PROPOSED; the owner has not confirmed it. Files written: section 3.7.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 120 is written, nothing built or run.
> 
> **Files** (all under `C:\Users\Gica\Github_Clones\NOSP-\`):
> - `.ignore\implementation\plan_frustum_early_stop.md`
> - `playground\120_frustum_early_stop\`: `cpp\src\` (main tool, `x120_walk.hpp`, `x120_io.hpp/.cpp`), `cpp\CMakeLists.txt`, `cpp\build_tool.bat`, `scripts\frustum_early_stop_core.py`, `scripts\run_flow.py`, `configs\frustum_early_stop.json`, `tests\test_frustum_early_stop.py`, `run_all.bat`, `README.md`
> 
> **Gate (PROPOSED):** learned early-stop CPU time over the standard hierarchical frustum walk, per size tier, worst of 3 seeds; median ratio < 1 and bootstrap CI upper < 1; A/A half-width ≤ 0.5 %.
> 
> **TODO(main session):**
> - `read_groups` (idea 79 groups and triangle bounds): stubbed, so the flow stops INCOMPLETE.
> - `view_cameras` poses layout and `unit_radius`.
> - Idea 100's `train_node_net` asserts 5 features; this needs 8.
> - AC power check missing.
> - Pins and `tool_sha256` left empty.
> - Owner must confirm the gate.

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Idea 120 audit (read-only). Trees are 2.7k-13.8k nodes, so every heavy stage is minutes; cost is not the problem. The verdict design is.**
> 
> **S0**
> 1. Gate credits the exact early stop, not the learned one. `net_seedS` = `exact` + prob accepts, but the denominator is `hier` (plan §2; `score_stage` `pooled(sums, nets, "hier", ...)` run_flow.py:394). Held-out views sit at 2/4/8 unit radii (idea 89 `SHELL_SCALES`, far_shell_indices 3,4,5): the unit-radius mesh is wholly inside a 60° frustum, so `exact` accepts the root after 1 test while `hier` tests all ~13k nodes. Ratio ≪ 1 regardless of the network. Fix: denominator `exact`, and keep `exact/hier` as the reported line.
> 2. No degenerate-arm guard. `tau_hi = inf` (choose_accept_tau when nothing meets the budget) makes `net_seedS` byte-identical to `exact`; `accepted_nodes` mixes prob and box accepts, so it cannot be detected. Fix: a separate `prob_accepts` CSV column (x120_walk.hpp:87, tool line 312) and INCOMPLETE when it is 0 on every view for a seed.
> 3. Wrong accepts are rewarded: an over-accepting network skips tests and drops the timed cost; extra groups are "reported only". Training radius [1,3] vs eval radius 4 and 8 (`train_radius` config, `SHELL_SCALES`) means tau is calibrated off-distribution. Fix: gate also an extra-groups cap, or train on radii that cover the eval shells.
> 
> **S1**
> 4. `view_cameras` run_flow.py:135 reads `view,eye_x,eye_y,eye_z` and no `#` skip; poses.csv is `# poses=...` then `index,px,py,pz,...` (idea 100 `read_poses` run_flow.py:121-132 is the working reader). Crashes with KeyError.
> 5. `read_groups` run_flow.py:119 stubbed, and no file has per-group triangle bounds: idea 79 writes only `groups.csv` (centroid, normal, area, triangles) and `bucket.csv`; no triangle-to-group membership exists. Needs a new x79 prepare output or a re-grouping in Python; not a file-name confirmation.
> 6. `train_node_net`/`predict_keep` assert `N_FEATURES = 5` (train_nodes.py:52,157); the flow feeds 8 → ValueError at train. Needs idea 100's width generalised (its pin then changes).
> 7. Pins/`tool_sha256`/`unit_radius` empty; `unit_radius` should come from idea 95 `info["distances"]`/rig, not a manual constant.
> 8. `run96.get("input_pins", {})` run_flow.py:165: idea 96's config has `mask_pins`, so the source stage silently pins nothing of idea 95's data.
> 
> **S2**
> 9. Order rule: independent Fisher-Yates per (view, rep) lets an arm run last in rep r and first in rep r+1 (tool lines 272-278); violates idea 80's no-twice-in-a-row rule. Fix: reject shuffles whose first equals the previous last.
> 10. Views use fovy 60 and look-at-rig jitter; idea 95's poses carry fovy 45 (`info["fovy"]`) and real targets. The "idea 89 held-out views" claim is only their eye positions. Use `info["fovy"]` at least.
> 11. tau calibrated on the same held-out tenth used for early stopping (probs_stage:293) — mildly optimistic.
> 12. `power` header is "unchecked"; the flow never records host power state.
> 
> **S3**
> 13. `Walk` memsets `kept` (G bytes) per walk inside the timed loop for all arms; small, equal, but dilutes the ratio.
> 14. `test_config_pins_empty_until_confirmed` asserts the stale unpinned state; it will fail once pins are filled.
> 15. CSV `# sink` after rows is handled, fine; `# power` text not checked.
> 
> C++ compiles as written (C++20 span, no `near`/`far` macros, includes present). Self-check expectations match the walk. Memory trivial.
> 
> **NEEDS REDESIGN** — the gated ratio measures the exact box early stop, not the learned one, and nothing stops an inert or over-accepting network from passing.

2026-11-13: owner round 51, item 5 (redesign answer): "move to camera positions or scenes where the baseline does real work and gate on the right metric; add the network-must-decide guard and a constant/distance ablation". Gate rewritten in section 2 (tagged [ambigious] [need revision]); no run.

2026-11-13: fixes after the pre-run audit (worker). Implementation only; nothing built, run, trained or committed.
- Gate (section 2): the denominator is the exact early stop, and the standard walk is a second criterion (four criteria, one row per tier). Views are idea 95's measured poses where the exact early-stop walk tests 5 % to 80 % of the nodes (48 drawn, seed 20261121). Degenerate learned output is BLOCKED (same on every view; keeps or drops everything; no probability accept; no decision beyond the exact stop). Distance-rule ablation reported only.
- S0-1 (denominator on the exact stop): done. S0-2 (no degenerate-arm guard): `prob_accepts` column in the tool and the guard in the flow. S0-3 (wrong accepts, off-distribution tau): training shells 0.15 to 0.6 unit radii cover the evaluated poses; tau on fresh calibration views; extra kept groups reported.
- S1-4 (poses layout): the `# poses=` line is skipped; columns read by header name. S1-5 (no triangle bounds): own Morton groups of 64 triangles from idea 96's merged OBJ, bounds from the triangle vertices, triangle count checked. S1-6 (5 features): the flow sets 8 on idea 100's private module instance (asserted 5 first); idea 100 not edited. S1-7 (unit radius): per mesh from idea 96's shell distances. S1-8 (`input_pins`): the source stage reads idea 96's `mask_pins`.
- S2-9 (order rule): the tool rejects a shuffle whose first arm is the previous repeat's last arm (across views too). S2-10 (fovy and targets): the poses' own fovy and look targets; the far cap views are dropped. S2-11 (tau on the early-stop split): calibration views with their own seed. S2-12 (power): the tool writes `# power,...`, the flow requires `ac`.
- S3-13 (kept memset in the timed loop): cleared once per view, outside the timing. S3-14 (stale test): the config test now checks the redesign. S3-15 (power text): checked by the flow.
- Config: walks 64 (was 256); network 128 wide, 3 layers, at most 1500 steps, patience 150; 400 training and 300 calibration views per mesh.
- Cost estimate: about 1.5 to 2.5 hours on this laptop, CPU only, no GPU memory (section 3.6). Under the 6-hour limit.
- Open: pins and the two state digests (main session, after reading each file); `tool_sha256` after the build; the fable re-audit before any run.

2026-11-13: second re-audit: READY, with polish (worker, code only, nothing built or run): target_frac 0.0 (look point at the rig, as the evaluated poses); the summary reports the distance rule's prob accepts per mesh; plan section 4 records the oracle ceiling (about 18 % of the exact walk's box tests); a power state other than ac is BLOCKED (Incomplete), not a StepFailed; the unit is 3 mesh radii, stated here and in the README.

2026-11-13: fable re-audit (second): NEEDS REDESIGN. Fixes made (worker, code only, nothing built or run):
- S0-1 (empty 20-80 % band on the standard walk): band now on the exact early-stop walk's tested share, 5 % to 80 %, from geometry before training; gate sentence rewritten (section 2, REDESIGNED heading, tagged).
- S0-2 (off-distribution training): training radii matched per mesh to the kept poses' distances; look points within 0.2 unit radii; INSIDE shares of training, calibration and evaluated views reported.
- S1-3 (inference outside the metric): inference timed one view per call; "learned + inference / exact" reported beside the gate; PASS marked UNEARNED as a saving when that line is at least 1, and UNEARNED when the distance rule is at least as fast as the learned walk.
- S2-4: per-view maximum of extra kept groups reported.
- S3-6: stale pins test replaced (pins are empty or sha256). S3-7: unused `min_free_gb` removed. S3-8: run_all.bat text updated. Views stage reads tree.bin (`read_tree_bin`), not a rebuild.
- Cost: unchanged in order of magnitude (about 1.5 to 2.5 hours); the per-view inference timing adds 48 calls per seed per mesh.

2026-11-15 (main session): built, pinned, quick PASS unearned (wiring only). FAIL 2026-11-15 (full run, hardware record VALID), 1/3 tiers: learned walk / exact early stop (pooled, worst seed) 0.9221 (CI upper 0.9319) at T100k (pass), 1.0129 (1.0332) at T250k, 0.9848 (1.0077) at T500k (fail); learned / hierarchical 0.21-0.32 (68-79 % faster), but the exact early stop alone is 0.22-0.32 of the hierarchical walk, so nearly all the gain is the early stop, not the network; with inference counted the learned walk is 4.9-5.6 x the exact early stop (mark 'saving' in every tier); the distance rule is 1.01 x exact (mark 'ablation' at T250k); pooled A/A 0.9998-1.0003, half-width 0.05-0.09 %.
