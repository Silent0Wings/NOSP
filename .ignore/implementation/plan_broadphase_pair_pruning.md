# Plan: a collision broad phase with learned pair pruning per region (idea 116)

**Plan Status:** PLANNED 2026-11-13. Implementation only; the gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Backlog: `broadphase-pair-pruning` (to be added by the main session). Folder: `playground/116_broadphase_pair_pruning/`.

**Source:** the owner's request of 2026-11-13: ideas that use a tree built once over the mesh plus data from many views (or object motion) to train a small model that cuts X. This idea cuts candidate collision pairs. It learns from object motion, not from camera views, so it is a separate line from the camera-view ideas.

## 1. Why

A collision broad phase finds the pairs of bodies whose boxes overlap before the narrow phase tests the shapes. The usual engine broad phase, sort-and-sweep on one axis, tests every body against its neighbours in sorted order each frame, so the candidate pairs and the sort grow with the body count. Most bodies in a frame are far from most others and never touch. A network that reads the recent motion of the bodies in each region of a tree built once over the mesh can say which regions hold no overlapping pair in the next frame; those bodies are left out of the sweep. The cost is missed overlaps, so the threshold is chosen on held-out motion to keep missed overlapping pairs at or below 0.1 % of all overlapping pairs.

## 2. Gate (PROPOSED; the owner confirms or changes it before any run)

Proposed by the main session on 2026-11-13, not yet declared by the owner. The owner's multiple-choice confirmation is the step before any run.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on held-out body motion (16 test scenes of 100 frames, 512 bodies each, split seed of the test split), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled CPU time per frame of the learned broad phase (per body the region of its centre in the mesh's tree cut, the keep table of the region network at its threshold, then sort-and-sweep over the bodies in kept regions) / the pooled CPU time per frame of sort-and-sweep over all bodies, the same boxes < 1, and the upper end of its 95 % bootstrap CI over whole test scenes (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (sort-and-sweep over all bodies timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the timing host's CPU is not the one named in configs/broadphase_pair_pruning.json, the verdict is INCOMPLETE, recorded BLOCKED. Missed overlapping pairs (correctness) are reported only.

Reported, never gated: candidate pairs (learned / sort-and-sweep), missed overlapping pairs and their share, kept bodies per frame, the region count per mesh, and the network's inference time per frame (measured in Python, not in the timed loop, see section 5).

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their tier and triangle counts through idea 96's flow, loaded by path as idea 97 does. Idea 100's `build_tree` and `Tree` (`playground/100_occlusion_node_pruning/scripts/node_core.py`, loaded by path) build the tree once per mesh over idea 79's group centroids. Idea 93's `pooled_median_ci` and `pooled_control` (P), idea 56's `split_bootstrap_draws` (K), idea 73's CI constants (BAR), idea 92's timing recipe (warm-up rounds, timed repeats, a seeded arm order per round), idea 95's `gate_spec`. The renderer is not used: this is CPU work only.

### 3.1 Scenes and motion (pure, `split_motion`)

- Splits and seeds (frozen): `train` 20261116, `calib` 20261117, `test` 20261118. Scene s of a split is drawn from `numpy.random.default_rng([split_seed, s])`.
- Full run: train 8 scenes of 150 frames, calib 4 scenes of 100 frames, test 16 scenes of 100 frames; 512 bodies per scene. Quick run: train 4 of 60, calib 2 of 40, test 4 of 40.
- Bodies are axis-aligned boxes of half size `half_frac` (0.02) times the diagonal of the mesh's root box. Each body is pulled towards one of 3 attractors (drawn per scene, drifting slowly), with noise of `speed_frac` (0.01) times the diagonal per frame, reflected at the root box's walls. Positions at frame 0 are uniform in the root box.
- Output of `split_motion`: float32 (scenes, frames, bodies, 6), min corner then max corner.

### 3.2 The regions (pure, `tree_cut`, `region_ids`)

- The tree is idea 100's `build_tree(group centroids, group triangles)` per mesh. The regions are the tree cut at depth `region_depth` (6): nodes at that depth, and leaves above it. `tree_cut(left, right, depth)` returns the node ids in increasing order.
- A region's box is the tree node's box (the bounds of the group centroids under it).
- `region_ids(centres, box_min, box_max)`: for each body centre, the region whose box is nearest (squared distance, 0 inside a box, computed in float64), the lowest index on a tie. Centres are the midpoints of the body boxes, computed in float64 from the float32 values.

### 3.3 The network (pure numpy, `fit_logistic`, `predict`)

- Label, per frame t and region r: 1 when some overlapping pair at frame t has a body in region r (computed from the body positions at t).
- Features, per frame t and region r, from frames t-1 and t-2 only (the broad phase at frame t must not need frame t): `log1p(count_{t-1})`, `log1p(count_{t-2})`, their difference, the mean body speed in region r at t-1 (|centre_{t-1} - centre_{t-2}|), and `log1p` of the region box's diagonal. Standardised with the training mean and deviation. Bodies counts are per region.
- Model: logistic regression, full batch, `epochs` 300, learning rate 0.1, L2 1e-4, positive-class weight equal to negatives over positives. Initial weights from `split_init(seed)` (a seeded normal draw, scale 0.01). Seeds 1337, 2024, 7 (quick: 1337).
- Output: probabilities float32 (scenes, frames, regions) for calib and test scenes.

### 3.4 The threshold (pure, `choose_tau`)

- A region is kept at frame t when its probability is at least tau (compared in float32).
- A pair is reported by the learned pass only when both bodies are in kept regions. Missed share = 1 - reported / all overlapping pairs, on the calib scenes.
- `choose_tau(probs, body_region, pair_frames, pair_i, pair_j, budget)` returns the largest candidate tau (the unique probabilities, sorted) whose missed share is at most `hole_budget` = 0.001. Missed share is non-decreasing in tau, so the search is a bisection. With no overlapping pair on the calib scenes it raises ValueError (the flow ends INCOMPLETE).

### 3.5 Binary files (frozen layout, written by the flow, read by the tool)

- Regions `PREFIX_regions.bin`: int32 R, then R boxes (float32, 6 per box: min x y z, max x y z).
- Bodies `bodies_<split>.bin`: int32 S, int32 T, int32 K, then S x T x K boxes (float32, 6 each), scene-major then frame-major.
- Probabilities `probs_<split>_seedS.bin`: int32 S, int32 T, int32 R, then S x T x R float32, scene-major then frame-major.

### 3.6 Tool `nosp_x116_broadphase_pair_pruning` (C++, CPU only)

CLI:

    nosp_x116_broadphase_pair_pruning --regions PATH --bodies PATH --probs NAME=PATH [--probs ...]
        --arm NAME=sap [--arm NAME=sap] [--arm NAME=learned:PROBSNAME:TAU ...]
        --warmup W --repeats R --order-seed S --out PREFIX [--dump-regions PATH] [--self-check]

- `sap`: sort-and-sweep over all bodies (the baseline). `learned:P:TAU`: region of each body, keep the bodies whose region has probability at least TAU at this frame, sort-and-sweep over the kept bodies. The region lookup is inside the timed pass.
- Per (scene, frame): the overlapping pairs of all bodies are counted once outside the timed loop (`true_pairs`). Then `warmup + repeats` timed rounds; each round runs every arm once in a seeded order (splitmix64 seeded from the order seed, the scene, the frame and the round, Fisher-Yates). Warm-up rounds are not recorded. `cpu_ns_median` is the sorted sample at index repeats / 2; `cpu_ns_min` is the smallest.
- Zero allocation in the timed passes: `Scratch::Size` sizes the buffers once; a pass writes into them and never calls push_back, resize or new.
- `--dump-regions PATH` writes int32 (scenes, frames, bodies) region ids for all bodies, untimed, for the flow's exact check against `region_ids`.
- `--self-check`: a fixed four-body scene; exit 0 when the sweep reports the two true pairs, the learned pass with a keep table that drops one region reports one of them, and the region rule matches the hand answer.
- Exit codes: 0 ok, 1 error (bad file, bad argument, a dimension mismatch), 2 self-check failed.
- Output `PREFIX_broadphase.csv`: `#` header lines `tool`, `host_cpu` (the CPU brand string), `order_seed`, `warmup`, `repeats`, `scenes`, `frames`, `bodies`, `regions`; then the columns

    scene,frame,arm,candidates,reported_pairs,true_pairs,kept_bodies,cpu_ns_median,cpu_ns_min

  one row per (scene, frame, arm).

### 3.7 Flow (`scripts/run_flow.py`)

Stages, in order: `source` (pins: idea 96's flow, its state and inputs, idea 100's `node_core.py`, idea 93's pooled core; the group table per mesh), `tool` (pin, `--self-check`), `tree` (3.2, the regions file per mesh), `motion` (3.1, the test and calib bodies files), `train` (3.3, per seed; writes the probability files for calib and test), `tau` (3.4, per mesh and seed, into `taus.json`), `timing` (the tool per mesh with the sap arm, `sap_b` (A/A) and one learned arm per seed; the header, the rows and the dump are checked), `score` (per tier: idea 93's pooled statistic with sort-and-sweep over all bodies as the denominator, the A/A control, reported figures), `summary` (the gate, one row per tier).

Config `configs/broadphase_pair_pruning.json`: every pin and `tool_sha256` empty; `region_depth` 6, `bodies` 512, `half_frac` 0.02, `speed_frac` 0.01, `hole_budget` 0.001, the MLP settings above, `warmup` 5, `repeats` 20, `quick_repeats` 3, `order_seed` 20261316, the A/A limits 0.5 % and 0.25 %, `cpu_required` empty.

Pure tests in `tests/` (no binaries run): the gate text against this plan, the GateSpec consistency, `tree_cut` on a hand tree, `region_ids` ties, `overlap_pairs`, `choose_tau` on a hand case, `split_motion` shape and determinism, the reader of the tool's CSV, and the stage list of `run_flow.py` read as text.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/116_broadphase_pair_pruning/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x116_broadphase_pair_pruning.cpp`, `cpp/src/x116_io.hpp`, `cpp/src/x116_io.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/broadphase_pair_pruning_core.py`, `scripts/run_flow.py`, `configs/broadphase_pair_pruning.json`, `tests/test_broadphase_pair_pruning.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Limits

- The network runs offline in the flow; its inference is not in the timed loop. In an engine the per-frame cost of the network (or its lookup table) is an extra cost the gate does not charge. The inference time is reported only.
- The region lookup is timed, but the probability table is read from memory as a table, not computed by the network.
- Synthetic motion: three attractors pull the bodies together, so overlaps cluster. A real scene with other motion needs its own data and labels; the gate only says what happens on these scenes.
- The bootstrap resamples whole test scenes (16 units per tier). Frames inside a scene are correlated, so the CI is only as good as 16 scenes allow.
- The A/A control may not reach a 0.5 % half-width on a laptop with 16 scenes; if it does not, the verdict is INCOMPLETE, not a failure of the idea.
- The baseline is sort-and-sweep, one axis. A uniform grid or a dynamic BVH may be faster than both; they are not in this gate.
- Power state (AC or battery) is not recorded by the tool in this plan; the TODO in `cpp/CMakeLists.txt` names the check to add.

## 6. Execution log

2026-11-13: planned; implementation only (no build, no run, no training). The gate in section 2 is proposed by the main session and waits for the owner's confirmation.

Worker outputs (2026-11-13), recorded by the main session after the workers finish:

- Worker A (C++ tool): pending.
- Worker B (Python): pending.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Files written, nothing built or run.
> 
> - Plan: `C:/Users/Gica/Github_Clones/NOSP-/.ignore/implementation/plan_broadphase_pair_pruning.md`
> - Folder: `C:/Users/Gica/Github_Clones/NOSP-/playground/116_broadphase_pair_pruning/` (cpp/src tool and x116_io, CMakeLists.txt (standalone, no engine libs), build_tool.bat, scripts/ core and run_flow, configs, tests, run_all.bat, README.md)
> 
> Gate (PROPOSED): learned-pass CPU time per frame / sort-and-sweep over all bodies, per tier on idea 96's 9 meshes, worst of 3 seeds, pooled median < 1 with CI upper < 1, A/A half-width ≤ 0.5 %, missed pairs reported only.
> 
> TODOs (main session):
> - Idea 79 group table per mesh (`group_table`, `groups_file`).
> - `cpu_required` (laptop CPU name) and the AC-power check.
> - Source pins and tool sha256 are empty.
> - Backlog entry, catalog and README card are not written.
