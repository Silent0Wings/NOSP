# Plan: a learned refit-or-rebuild decision per tree node in moving scenes (idea 118)

**Plan Status:** PLANNED 2026-11-13. Implementation only; the gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Backlog: `refit-or-rebuild`. Folder: `playground/118_refit_or_rebuild/`.

**Source:** the spatial-partition picks of 2026-11-13 (`.ignore/ideas_spatial_x_picks_2026-11-13.md`, item 13, the odd one out that learns from object motion instead of camera views), not yet confirmed by the owner. Owner's line: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X". X here is the tree update cost.

## 1. Why

A tree over moving objects must be updated every frame. Refitting the boxes is cheap but the boxes grow loose as groups move, so queries slow down; rebuilding the tree keeps it tight but costs far more. Engines use one fixed rule for the whole tree (refit each frame, rebuild everything when the tree has grown too loose). A network that reads each node's recent motion and loosening decides, per node, whether its refit is good enough or its subtree must be re-split. Only the nodes that need it pay the rebuild.

## 2. Gate (PROPOSED; the owner confirms or changes it before any run)

PROPOSED 2026-11-13, not yet confirmed by the owner. The sentence is the one written in `playground/118_refit_or_rebuild/scripts/refit_or_rebuild_core.py` (`GATE`), which the tests compare with this section.

> for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on idea 96's 9 merged meshes, on 8 held-out deterministic moving-object motion paths per mesh (32 frames each: paths 16 to 23 of split_motion_paths, the 12 training and 4 calibration paths excluded), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over paths and frames of the CPU time per frame of the learned refit-or-rebuild update (refit every node's box, then rebuild the subtrees below the network's top-most nodes whose refit-ok probability is below tau) / the same pooled sum of the baseline update (refit every frame, rebuild the whole tree when its SAH sum has grown past 1.2 times its value after the last rebuild) < 1, and the upper end of its 95 % bootstrap CI over whole motion paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Both updates are timed single-thread by idea 118's tool (build-variants/x118). Per tier, a pooled A/A control (the baseline timed twice, baseline_b / baseline) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the GPU named by nvidia-smi is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Tree quality (the SAH sum against a fresh rebuild) and the correctness checks are reported only.

Reported, never gated: the SAH sum of each arm against a fresh rebuild on the same frame (tree quality), the rebuilt roots and nodes per frame, the network's inference time per path (numpy, CPU, outside the timed update), and the correctness checks (every group in one leaf, every box containing its children).

## 3. Design (frozen interfaces for the workers)

### 3.1 Shared basis (frozen)

- Idea 96's 9 merged meshes (T100k, T250k, T500k), read through idea 96's flow by path as idea 97 and idea 100 do (`F96.F95`, `F96.F93`, `F96.F92`, `F96.G`, `F96.Z`). Idea 95's prepare table `07_prepare/<mesh>/groups.csv` (columns group, removable, cx, cy, cz, nx, ny, nz, cone, area, triangles) is read through idea 100's flow (`read_groups`, `save_tree`, `load_tree`) and its `node_core.py` (`build_tree`, `Tree`), loaded by path in `refit_or_rebuild_core.py`.
- Idea 93's `pooled_core` (`P.pooled_median_ci`, `P.pooled_control`), idea 56's bootstrap draws (`K.split_bootstrap_draws`), idea 73's CI constants (`BAR`), through idea 96's flow.
- Timing recipe of idea 92 (warm-up 5, timed rounds 20, quick 3, the A/A limits of idea 97, the order rule of idea 80 as idea 92 copies it). The AC-power check is `src/tools/PowerStatusWin.cpp` (compiled by path, as idea 97 does).
- Group boxes: idea 79's groups.csv has no triangle boxes. Each group's box is a cube of side sqrt(area) centred on its centroid (`group_boxes_from_table`). This is a stated stand-in (section 4).

### 3.2 Data (frozen: `split_motion_paths`, seeded)

- Per mesh, 24 paths of 32 frames: `split_motion_paths(boxes0, paths=24, frames=32, seed=20261118, slab_share=0.25, turn=0.3, shift=0.05)`. Path p uses `np.random.default_rng(seed + p)`: a slab of 25 % of the groups (by centroid order along a random axis) turns by 0.3 rad (sine in time) about a random axis through the slab centre and moves by 5 % of the scene size along a random direction. Frame 0 equals the input boxes. Groups outside the slab never move.
- Split of the paths: 0 to 11 training (12), 12 to 15 calibration (4), 16 to 23 held out and timed (8). The gate's bootstrap units are the 8 held-out paths.
- Output: `motion.bin`, int32 P, F, G, then float32 (P, F, G, 6) row-major (min xyz, max xyz).

### 3.3 Baseline (frozen; a fair named rule)

The usual engine rule for a moving tree: each frame, refit every node's box from its groups (bottom-up, same topology); compute the tree's SAH sum (the sum of the surface areas of its inner boxes); if it exceeds 1.2 times the value recorded after the last rebuild, rebuild the whole tree (re-split every subtree by median of the group centroids along the longest axis, the node shape kept), refit again and record the new value. The baseline arm and the A/A arm (`baseline_b`) run the same code, timed in separate rounds.

### 3.4 Learned rule and the tool (frozen)

- Labels and network are in section 3.5. Per frame, the network gives each node a refit-ok probability p. The rule: the top-most inner nodes with p below tau are rebuild roots; every root's subtree is re-split (as in 3.3, with the frame's group boxes), then all boxes are refit. Leaves are never roots (a one-group subtree has nothing to re-split).
- The rebuilt-roots choice is `learned_rebuild_roots` (pure, Python) and `ChooseRoots` (C++, the same breadth-first walk: a node under a chosen root is skipped, its children are marked covered).
- The probabilities are computed offline (numpy) and read by the tool as a file; the tool times only the update.

### 3.5 Labels, features and the network (frozen)

- Per path and frame, `frame_tables(tree0, boxes)` (tree0 = the frame-0 tree of idea 100's build_tree on the frame-0 centroids): `sa_refit` (the tree0 topology refit to the frame's boxes), `sa_fresh` (idea 100's build_tree on the frame's centroids, topology checked equal to tree0's, then refit), and the label `good = sa_refit <= 1.2 * sa_fresh` on inner nodes.
- Five features per node: log(1 + triangles / mean leaf triangles), depth / max depth, log growth of the node's SAH since frame 0, the centre's move since the previous frame over the frame-0 diagonal, and log(1 + frame). Plus a bias: a logistic regression (`fit_logistic`, class-balanced, 500 plain gradient steps, rate 0.1, l2 1e-4, zero start). Seeds 1337, 2024, 7 (the seed names the run; the fit itself is deterministic).
- Threshold per seed: `choose_refit_tau(probs_calib, good_calib, budget=0.05)`: the largest tau such that at most 5 % of the refit-ok inner nodes on the calibration paths fall below it (are rebuilt).
- Output: `probs_<seed>.bin`, int32 P, F, N, then float32 (P, F, N) probabilities for all 24 paths.

### 3.6 Tool CLI and output (frozen)

Tool `nosp_x118_refit_or_rebuild` (standalone C++20, MSVC, no GL, no engine library; `cpp/src/nosp_x118_refit_or_rebuild.cpp`, `cpp/src/x118_tree.hpp`, `cpp/src/x118_tree.cpp`, and `src/tools/PowerStatusWin.cpp` by path).

    nosp_x118_refit_or_rebuild --self-check
    nosp_x118_refit_or_rebuild --tree FILE --motion FILE [--probs NAME=PATH]... [--arm NAME=SPEC]...
                               --path-ids a,b,c --warmup W --repeats R --order-seed S --out PREFIX [--allow-battery]

- `SPEC` is `baseline` or `learned:PROBSNAME:TAU`. The arms of the gate are `baseline`, `baseline_b` and `learned_seed<S>`.
- Tree file: int32 N, then left[N], right[N], group[N], float32 box_min[3N], box_max[3N] (the flow writes it from idea 100's tree). Motion and probs files as in 3.2 and 3.5.
- Timing: `steady_clock` around each arm's update of one frame (the baseline's SAH check and the learned walk are inside). Each round visits every held-out path, resets each arm's tree to the frame-0 state (untimed), then runs the frames; within a frame the arms run in an order drawn from `mt19937` seeded with the order seed, the round, the path and the frame, redrawn until no two arms of one family are adjacent (`baseline_b` shares the family of `baseline`). Warm-up rounds are not recorded.
- Exit codes: 0 PASS (file written), 1 error, 2 bad input or usage, 3 on battery without `--allow-battery`.
- Output `PREFIX_update.csv`: `#` header lines (tool, order_seed, warmup, repeats, path_ids, frames, groups, nodes, sah_factor, ac_power, allow_battery, timer), then columns `path,frame,arm,rebuilt_roots,rebuilt_nodes,update_ns_median,update_ns_min,sah_sum`. The median and minimum are over the timed rounds; the roots, nodes and SAH sum are from the first timed round.

### 3.7 Flow (`scripts/run_flow.py`)

- Stages: `source` (pins and idea 96's and idea 95's recorded outputs, read), `tool` (pin, `--self-check`), `tree` (per mesh: boxes, idea 100's build_tree, tree files), `motion` (3.2), `train` (3.5, per mesh and seed), `timing` (3.6, per mesh: baseline, baseline_b, one learned arm per seed; the GPU name is checked by nvidia-smi first), `score` (per tier: pooled A/A control and pooled worst-seed median with its joint CI, as idea 97), `summary` (GateSpec, one row per tier, `gate_summary.md`).
- Configuration `configs/refit_or_rebuild.json`: the sizes, seeds, recipe (warm-up 5, repeats 20, quick 3, order seed 20261318), the A/A limits (0.5 %, 0.25 %), the renderer name, and empty pins and `tool_sha256` (an empty pin ends the run INCOMPLETE).
- Quick mode: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.

## 4. Limits

- The denominator is the usual engine rule, not the best possible one. A gain over it says nothing about a tuned engine.
- Group boxes are cubes of side sqrt(area) around idea 79's centroid, not triangle boxes. The tree shape and the moving-box behaviour are therefore approximate.
- Motion is synthetic (rigid slabs turning and sliding), not a game's animation. The network sees the motion history only through its features.
- Labels come from fresh builds on the never-rebuilt frame-0 topology. The learned arm's own tree states after its rebuilds are not relabelled (TODO(main session): consider regenerating labels from the learned arm's states after a first run).
- The probabilities are computed offline in numpy. Their cost is reported, not inside the timed update; a shipped rule would compute the features inside the update, and that cost is not in this gate.
- The label build does a fresh tree build per frame in Python (minutes per mesh). It is correct but slow; a vectorised build would be a side benefit.
- CPU only. The RTX 3080 clause is a hardware record (the GPU name of the laptop), not a GPU measurement.
- Eight timed paths give a bootstrap over eight units; the CI will be wide.

## 5. Execution log

2026-11-13: planned and implemented by one worker (Python core, flow, tests, C++ tool, configuration, README); nothing built, run, trained or tested. The gate in section 2 is PROPOSED; the owner confirms it (multiple choice) before any run. The main session fixes every TODO(main session) before any build.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 118 is written (not built, not run). Files, all under `C:\Users\Gica\Github_Clones\NOSP-\`:
> 
> - `.ignore\implementation\plan_refit_or_rebuild.md`
> - `playground\118_refit_or_rebuild\scripts\refit_or_rebuild_core.py`, `scripts\run_flow.py`
> - `playground\118_refit_or_rebuild\cpp\src\nosp_x118_refit_or_rebuild.cpp`, `cpp\src\x118_tree.hpp`, `cpp\src\x118_tree.cpp`, `cpp\CMakeLists.txt`, `cpp\build_tool.bat`
> - `playground\118_refit_or_rebuild\configs\refit_or_rebuild.json`, `tests\test_refit_or_rebuild.py`, `run_all.bat`, `README.md`
> 
> Gate (PROPOSED): per tier, median over meshes of learned/baseline update CPU time < 1, with the 95 % path-bootstrap CI upper < 1; A/A half-width ≤ 0.5 %; RTX 3080 hardware record.
> 
> TODOs:
> - `cpp\CMakeLists.txt`: confirm PowerStatusWin.cpp links with kernel32 alone.
> - `run_flow.py`: labels use frame-0 topology.
> - Group boxes are an area-based stand-in.
> - Owner has not confirmed the pick or the gate.
