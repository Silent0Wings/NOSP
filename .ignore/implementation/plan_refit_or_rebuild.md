# Plan: a learned refit-or-rebuild decision per tree node in moving scenes (idea 118)

**Plan Status:** REDESIGNED 2026-11-13 (owner round 51 item 5, answer "redesign": a baseline that does real work, the network-must-decide guard, a constant ablation, a way for the learned arm to win; synthetic deterministic scenes). Fixes after the read-only pre-run audit by one worker; not built, not run, nothing trained. The new gate in section 2 is tagged [ambigious] [need revision] for the owner. Backlog: `refit-or-rebuild`. Folder: `playground/118_refit_or_rebuild/`.

**Source:** the spatial-partition picks of 2026-11-13 (`.ignore/ideas_spatial_x_picks_2026-11-13.md`, item 13, the odd one out that learns from object motion instead of camera views). Owner's line: "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X". X here is the tree update cost.

## 1. Why

A tree over moving objects must be updated every frame. Refitting the boxes is cheap but the boxes grow loose as groups move, so queries slow down; rebuilding the tree keeps it tight but costs far more. Engines use one fixed rule for the whole tree (refit each frame, rebuild everything when the tree has grown too loose). A network that reads each node's recent motion and loosening decides, per node, whether its refit is good enough or its subtree must be re-split. Only the nodes that need it pay the rebuild.

Why the redesign: the first gate rewarded never rebuilding (a pure refit is cheaper than the baseline), so a network that did nothing could PASS; the learned arm also scored probabilities from a tree state it no longer had. The redesign adds the SAH sum to the gate, adds a guard that blocks a degenerate network or baseline, restricts rebuild roots to the top five levels, and computes the features inside the timed update from the arm's own tree.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

The sentence is the one written in `playground/118_refit_or_rebuild/scripts/refit_or_rebuild_core.py` (`GATE`, word for word; the test compares this section with it).

> for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on idea 96's 9 merged meshes, on 8 held-out deterministic moving-object motion paths per mesh (32 frames each: paths 16 to 23 of split_motion_paths, the 12 training and 4 calibration paths excluded), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over paths (each path's frames timed as one block) of the single-thread time of the learned refit-or-rebuild update (refit every node's box, compute each candidate node's refit-ok probability from the live tree, then rebuild the subtrees of the top-most candidate nodes, depth 4 or less, whose probability is below tau) / the same pooled sum of the baseline update (refit every frame, rebuild the whole tree when its SAH sum has grown past 1.2 times its value after the last rebuild) < 1, and the upper end of its 95 % bootstrap CI over whole motion paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, and the median over the tier's meshes of the learned update's pooled sum over paths and frames of the tree's SAH sum, divided by the baseline's, <= 1. Both updates are timed single-thread by idea 118's tool (build-variants/x118). Per tier, a pooled A/A control (the baseline timed twice, baseline_b / baseline) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the GPU named by nvidia-smi is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The network must decide: on any mesh and seed where the learned arm never rebuilds, rebuilds the whole tree on every frame, gives the same refit-ok probability to every candidate node on every frame, or matches the baseline's rebuilds and SAH sum on every frame, or where the baseline never rebuilds, the verdict is INCOMPLETE, recorded BLOCKED (degenerate). The constant ablations (always refit, always rebuild, a rebuild of the whole tree every 8 frames) and the SAH sum against a fresh rebuild are reported only.

Reported, never gated: the three constant ablations per tier (always refit, always rebuild, a rebuild of the whole tree every 8 frames: update time and SAH sum against the baseline); the SAH sum of each arm against a fresh rebuild on the held-out frames; the rebuilt roots and nodes per frame; the refit-ok probability range of the candidates; the network's fitted weights and tau per seed.

## 3. Design (frozen interfaces for the workers)

### 3.1 Shared basis (frozen)

- Idea 96's 9 merged meshes (T100k, T250k, T500k), read through idea 96's flow by path as idea 97 and idea 100 do (`F96.F95`, `F96.F93`, `F96.F92`, `F96.G`, `F96.Z`). Idea 95's prepare table `07_prepare/<mesh>/groups.csv` (columns group, removable, cx, cy, cz, nx, ny, nz, cone, area, triangles) is read through idea 100's flow (`read_groups`, `save_tree`, `load_tree`) and its `node_core.py` (`build_tree`, `Tree`), loaded by path in `refit_or_rebuild_core.py`.
- Idea 93's `pooled_core` (`P.pooled_median_ci`, `P.pooled_control`), idea 56's bootstrap draws (`K.split_bootstrap_draws`), idea 73's CI constants (`BAR`), through idea 96's flow.
- Timing recipe of idea 92 (warm-up 5, timed rounds 50, quick 3, the A/A limits of idea 97, the order rule of idea 80 as idea 92 copies it, carried across paths and rounds). The AC-power check is `src/tools/PowerStatusWin.cpp` (compiled by path, as idea 97 does).
- Group boxes: idea 79's groups.csv has no triangle boxes. Each group's box is a cube of side sqrt(area) centred on its centroid (`group_boxes_from_table`). This is a stated stand-in (section 4).

### 3.2 Data (frozen: `split_motion_paths`, seeded)

- Per mesh, 24 paths of 32 frames: `split_motion_paths(boxes0, paths=24, frames=32, seed=20261118, slab_share=0.25, turn=0.6, shift=0.1)`. Path p uses `np.random.default_rng(seed + p)`: a slab of 25 % of the groups (by centroid order along a random axis) turns by 0.6 rad (sine in time) about a random axis through the slab centre and moves by 10 % of the scene size along a random direction. Frame 0 equals the input boxes. Groups outside the slab never move.
- Changed from turn 0.3 and shift 0.05 by the redesign: the audit found the baseline may never reach the 1.2 times SAH trigger at the smaller amplitude. Doubling the amplitude is a guess, not measured; the baseline guard (section 3.8) blocks the verdict if the baseline still never rebuilds, and the quick run must show it.
- Split of the paths: 0 to 11 training (12), 12 to 15 calibration (4), 16 to 23 held out and timed (8). The gate's bootstrap units are the 8 held-out paths.
- Output: `motion.bin`, int32 P, F, G, then float32 (P, F, G, 6) row-major (min xyz, max xyz).

### 3.3 Baseline (frozen; a fair named rule)

The usual engine rule for a moving tree: each frame, refit every node's box from its groups (bottom-up, same topology); compute the tree's SAH sum (the sum of the surface areas of its inner boxes); if it exceeds 1.2 times the value recorded after the last rebuild, rebuild the whole tree (re-split every subtree by median of the group centroids along the longest axis, the node shape kept), refit again and record the new value. The baseline arm and the A/A arm (`baseline_b`) run the same code, timed in separate blocks.

### 3.4 Learned rule (frozen)

- Candidate rebuild roots: the root and the inner nodes at depth 4 or less (`max_root_depth` 4; 31 candidates on a full tree, the root among them). Leaves and deeper nodes are never roots.
- The learned update works on the candidates only: the refit of every box (needed by every arm), then the SAH, centre and move of the 31 candidates read from the box arrays, the triangle sums (kept current, recomputed only under rebuilt roots), and a second refit only when a root was chosen. The candidates' centres are stored after the final refit, so a node under a rebuilt root starts the next frame from its new centre.
- Per frame, the tool refits every box, then for each candidate computes the five features of 3.5 from its own live tree and the network's refit-ok probability p. The rebuild roots are the top-most candidates with p below tau; each root's subtree is re-split (3.3's rule, the frame's group boxes); every box is refit again. The move feature compares with the candidate's centre after the previous frame's final refit (the training labels use tree0's centres, which are the same while nothing is rebuilt).
- `learned_rebuild_roots` (pure Python) and `ChooseRoots` (C++) are the same breadth-first walk: a node under a chosen root is skipped.

### 3.5 Labels, features and the network (frozen)

- Labels on the training and calibration paths only (16 of 24), from tree0 (idea 100's `build_tree` on the frame-0 centroids). For each candidate k and frame: `good` is true when the subtree of k refit to the frame's boxes (the sum of its inner nodes' SAH) is at most 1.2 times the same groups re-split from their own centroids and boxes (`resplit_sah`, the tool's rule). The label therefore measures what `RebuildSubtree(k)` would change.
- Five features per candidate: log(1 + triangles under the node / mean triangles per group), depth / max depth, log growth of the node's SAH since frame 0, the centre's move since the previous frame over the frame-0 diagonal, and log(1 + frame). Plus a bias: six weights.
- Network per seed: class-balanced logistic regression, 500 plain gradient steps, rate 0.1, l2 1e-4, zero start, fitted on a bootstrap resample of the training rows drawn with `np.random.default_rng(seed)`. Seeds 1337, 2024, 7 give three networks (`train_logistic`).
- Threshold per seed: `choose_refit_tau(probs_calib, good_calib, budget=0.05)`: the largest tau such that at most 5 % of the refit-ok candidates on the calibration paths fall below it (are rebuilt).
- No probability file: the weights and tau are written into the tool's arm spec, and the tool computes the probabilities from its live tree (the honest cost of the rule).

### 3.6 Tool CLI and output (frozen)

Tool `nosp_x118_refit_or_rebuild` (standalone C++20, MSVC, no GL, no engine library; `cpp/src/nosp_x118_refit_or_rebuild.cpp`, `cpp/src/x118_tree.hpp`, `cpp/src/x118_tree.cpp`, and `src/tools/PowerStatusWin.cpp` by path).

    nosp_x118_refit_or_rebuild --self-check
    nosp_x118_refit_or_rebuild --tree FILE --motion FILE [--arm NAME=SPEC]...
                               --path-ids a,b,c --warmup W --repeats R --order-seed S --max-root-depth D --out PREFIX [--allow-battery]

- `SPEC` is one of `baseline`, `always_refit`, `always_rebuild`, `interval:K`, `learned:W0,W1,W2,W3,W4,W5:TAU` (the five feature weights then the bias). The gate's arms are `baseline`, `baseline_b` (A/A), `learned_seed<S>` per seed, and the ablations `always_refit`, `always_rebuild`, `interval_8`.
- Tree file: int32 N, left[N], right[N], group[N], float32 box_min[3N], box_max[3N], then int32 triangles[G] of each group (the flow writes it from idea 100's tree and idea 79's triangle counts).
- Timing: `steady_clock` around each (round, path, arm) block: all 32 frames of one path for one arm, from the frame-0 reset (untimed). Each round visits every held-out path; within a path the arms run in an order drawn from `mt19937` seeded with the order seed, the round and the path, redrawn until no two arms of one family are adjacent and the first is not the family of the previous block (carried across paths and rounds; `baseline_b` shares the family of `baseline`). Warm-up rounds are not recorded. A replay after the timed rounds, untimed, runs each arm over each path once more and records every frame's outcome.
- Exit codes: 0 PASS (files written), 1 error, 2 bad input or usage, 3 on battery without `--allow-battery`.
- Output `PREFIX_timing.csv`: `#` header lines (tool, order_seed, warmup, repeats, max_root_depth, interval, path_ids, frames, groups, nodes, arms, rounds, sah_factor, ac_power, allow_battery, timer), then `path,arm,update_ns_median,update_ns_min` (one row per path and arm).
- Output `PREFIX_update.csv`: the same header, then `path,frame,arm,rebuilt_roots,rebuilt_nodes,sah_sum,refit_min,refit_max` (one row per path, frame and arm; the SAH sum is after the update; refit_min and refit_max are the candidates' refit-ok probability range for learned arms, -1 otherwise).

### 3.7 Flow (`scripts/run_flow.py`)

- Stages: `source` (pins and idea 96's and idea 95's recorded outputs, read), `tool` (pin, `--self-check`), `tree` (per mesh: boxes, idea 100's build_tree, tree files), `motion` (3.2), `train` (3.5, per mesh: labels and features of the 16 fit paths, a network and tau per seed, the held-out fresh-rebuild SAH sums), `timing` (3.6, per mesh: every arm; the GPU name is checked by nvidia-smi first; the header and both files' row counts are checked), `score` (3.8 guards, then per tier: the pooled A/A control, the pooled worst-seed time ratio with its joint CI, the worst-seed SAH-sum ratio, the ablations), `summary` (GateSpec with three criteria, one row per tier, `gate_summary.md`).
- Configuration `configs/refit_or_rebuild.json`: the sizes, seeds, recipe (warm-up 5, repeats 20, quick 3, order seed 20261318), the A/A limits (0.5 %, 0.25 %), the renderer name, the candidate depth cap (4), the interval (8), the motion amplitudes, and empty pins and `tool_sha256` (an empty pin ends the run INCOMPLETE).
- Quick mode: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.

### 3.8 Guards and ablations (new, redesign)

- Network-must-decide guard, per mesh and seed, read from the update rows of the learned arm against the baseline's, on the 8 held-out paths: INCOMPLETE "BLOCKED: degenerate" when the learned arm (a) never rebuilds (rebuilt roots sum to 0), (b) rebuilds the whole tree on every frame (drops everything), (c) gives every candidate the same refit-ok probability on every frame (refit_min equals refit_max throughout), or (d) matches the baseline's rebuilt nodes and SAH sum on every frame (changes nothing beyond the baseline).
- Baseline-must-act guard, per mesh: INCOMPLETE "BLOCKED: degenerate baseline" when the baseline never rebuilds on the held-out frames.
- Ablations: `always_refit` (never rebuild), `always_rebuild` (whole tree every frame), `interval_8` (whole tree after every 8th frame). Reported per tier, never gated: they say how much the learned rule adds over constant rules.
- PASS unearned reading [ambigious] [need revision]: when a tier's gate passes and a constant ablation is at least as fast as the learned arm (its time ratio to the baseline at most the learned arm's) with an SAH-sum ratio at most the learned arm's, the gate summary and the gate note carry the mark "PASS unearned" with that ablation's name. The verdict is not changed by the mark; the owner reads it.

## 4. Limits

- The denominator is the usual engine rule, not the best possible one. A gain over it says nothing about a tuned engine.
- Group boxes are cubes of side sqrt(area) around idea 79's centroid, not triangle boxes. The tree shape and the moving-box behaviour are therefore approximate.
- Motion is synthetic (rigid slabs turning and sliding), not a game's animation. The amplitude (turn 0.6, shift 0.1) is a guess that the baseline acts; the baseline guard and the quick run test it.
- Labels come from tree0's topology and frame-0 assignment. The live tree's features after rebuilds (triangles under a node, the centre's move) differ from the labelled ones. TODO(main session): consider relabelling from the learned arm's own states after a first run; the redesign keeps the frame-0 labels so that the rule is fixed before any run.
- The time is `steady_clock` around one thread's block of frames on an otherwise idle process; it is not per-thread CPU time. The gate says "time".
- Rebuild roots are the root and the inner nodes at depth 4 or less. Choosing the root rebuilds the whole tree in one step, as the baseline does; deeper nodes cannot be chosen.
- The quality criterion (the SAH-sum ratio) is a point ratio per mesh with no CI; it is read on the same 8 paths the time CI resamples.
- Eight timed paths give a bootstrap over eight units; the CI will be wide. The A/A limit of 0.25 % on a block of 32 frames may not be reached; if it is not, the verdict is BLOCKED, not a verdict.
- The network is fitted offline in numpy; its weights are fixed before any timing. The features it reads are computed inside the timed update.
- The label build is slow (see the cost note in section 5). It is correct; a vectorised build would be a side benefit.
- CPU only. The RTX 3080 clause is a hardware record (the GPU name of the laptop), not a GPU measurement.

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

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Idea 118 audit (read-only)**
> 
> **S0 — verdict would be unearned**
> 1. `refit_or_rebuild_core.py:48-60` / `run_flow.py:444`: the gate is CPU time only; tree quality is "reported only". A learned arm that never rebuilds (tau → 0, or a flat classifier) is a pure refit, strictly cheaper than the baseline's refit + `SahSum` + occasional full rebuild, so it PASSes while doing nothing (idea 101's failure). No guard exists. Fix: add an INCOMPLETE guard in `score_stage` when any learned arm's `rebuilt_roots` is 0 on every held-out frame, and make quality part of the gate (e.g. learned `sah_sum/fresh` ≤ baseline's per tier, or compare at matched quality).
> 2. `run_flow.py:368,402-471`: no check that the baseline ever acts. With a 25 % slab turning 0.3 rad, the whole-tree SAH sum may never exceed 1.2× (idea 102's fitted baseline). Then baseline = refit + SahSum, learned = ChooseRoots + refit + rebuilds, and the ratio is a race between two O(N) passes unrelated to the idea. Fix: INCOMPLETE when the baseline's held-out `rebuilt_roots` sum is 0; report both arms' rebuild counts per tier.
> 3. `nosp_x118_refit_or_rebuild.cpp:398` + `run_flow.py:321-338`: probabilities come from tree0's never-rebuilt trajectory, but the learned arm's tree changes after its first rebuild. A rebuilt (tight) subtree keeps its "bad" probability (growth-since-frame-0 feature) and is rebuilt every later frame; the arm measured is not the rule described. Fix: pass the 6 weights + tau to the tool and compute the 5 features and logistic from the arm's own live tree (also puts inference cost into the timed update, as a shipped rule would).
> 
> **S1 — must fix before any run**
> 4. `refit_or_rebuild_core.py:188-193`: label `good[k] = sa_refit[k] <= 1.2*sa_fresh[k]` compares tree0's node k with node k of a fresh build — a different region that merely shares subtree size. The label does not measure what `RebuildSubtree(k)` changes. Fix: label by re-splitting node k's own groups and comparing that subtree's SAH.
> 5. `run_flow.py:335-338`: `fit_logistic` is deterministic from zero weights, so seeds 1337/2024/7 give identical weights, tau and probs. "Worst of 3 seeds" is vacuous and three identical learned arms triple the timed cells. Fix: seed the fit (random init / shuffled minibatches) or declare one seed.
> 6. `tests/test_refit_or_rebuild.py:181-186,60-61`: assert `tool_sha256 == ""`, every pin `== ""`, and `DECLARED.startswith("PROPOSED")`. Both fail the moment the main session pins the files / the owner confirms. Fix: assert pins are 64-hex or empty; drop the PROPOSED assertion.
> 
> **S2**
> 7. `run_flow.py:460`: "RTX 3080" hard-coded; `CFG["renderer_required"]` unused. Use the config value.
> 8. `nosp_x118_refit_or_rebuild.cpp:388`: `previous = -1` at each path start, so an arm family can repeat across path/round boundaries (idea 80's rule). Carry `previous` across paths.
> 9. Timed unit is one update (~50-100 µs on refit-only frames for N ≤ 13.8k nodes). Acceptable for `steady_clock`, but the 0.25 % A/A ratio limit may not be reachable; expect BLOCKED rather than a verdict. Consider timing K consecutive frames per query or relaxing to idea 97's observed A/A.
> 10. `CMakeLists.txt:37-38`: TODO(main session) remains; `PowerStatusWin.cpp` only needs kernel32 (GetSystemPowerStatus) — safe, remove the TODO.
> 
> **S3**
> 11. `README.md:26` card note ("coded by haiku workers") contradicts the plan log ("one worker").
> 12. `x118_tree.hpp:24` comment says "3 floats per node" where it means 3 per min and 3 per max.
> 
> **Checked, no fault found:** CLI/binary layouts (tree, motion, probs, CSV header keys order_seed/warmup/repeats/ac_power, exit 3) match the flow; idea 100 `Tree`/`build_tree`/`save_tree`/`load_tree`, idea 93 `pooled_median_ci` (worst seed), idea 95 `group_names`/`QUICK_TIER`/`tier_shortfalls`, `F95.guarded`, `PowerStatus.hpp` `nosp::tools::AcLineStatus` all exist as called; gate text verbatim; GateSpec phrase consistent; stage list complete; no Windows macro clashes; no leakage (paths 16-23 only timed); cost: train ≈ 0.5 s/frame × 768 frames × 9 meshes ≈ 1 h, timing < 2 min/mesh, RAM < 1 GB, no GPU use.
> 
> **NEEDS REDESIGN** — the gate (time only, quality reported) rewards never rebuilding, and the learned arm consumes probabilities computed for a tree state it no longer has; both are design, not wiring.

2026-11-13: fixes after the pre-run audit (worker, REDESIGNED; not built, not run, nothing trained):
- Gate rewritten (section 2, REDESIGNED heading, tagged [ambigious] [need revision]): time gate kept with its CI and A/A control; a new quality criterion (learned SAH sum / baseline SAH sum, worst seed, tier median, <= 1); the network-must-decide and baseline guards block the verdict as BLOCKED degenerate; constant ablations reported.
- S0-1 (never-rebuild passes): quality criterion added; network guard (never rebuilds, drops everything, constant output, changes nothing beyond the baseline).
- S0-2 (baseline never acts): baseline guard; motion amplitude doubled (turn 0.6, shift 0.1) so the baseline has a chance to rebuild; not verified.
- S0-3 (probabilities from the wrong tree): the tool computes the five features and the logistic from its own live tree after each refit; the flow writes no probability file; weights and tau are in the arm spec.
- S1-4 (label compares unrelated regions): the label now re-splits each candidate's own groups (`resplit_sah`) and compares that subtree's SAH with its refit SAH.
- S1-5 (three identical networks): the fit is a seeded bootstrap of the training rows; seeds 1337, 2024, 7 give three networks.
- S1-6 (tests pin stale state): tests assert pins are empty or 64-hex, drop the PROPOSED assertion, and cover the new behaviour (guards, resplit, candidate depth, seeded fit).
- S2-7: the GPU name check reads the config (renderer_required), not a literal.
- S2-8: the order rule's previous family carries across paths and rounds.
- S2-9: each (round, path, arm) is one timed block of 32 frames, not one frame, so the timed sample is larger; the A/A limit may still be unreachable (section 4).
- S2-10: the CMakeLists TODO is removed (PowerStatusWin needs kernel32 only).
- S3-11: the README card is generated from the catalog; its text still says PROPOSED until the main session regenerates it.
- S3-12: the x118_tree.hpp comment fixed (3 floats of min and 3 of max per node).
- Cost estimate (not measured): the labels on 16 paths x 32 frames x 9 meshes, each frame a numpy re-split of the 31 candidate subtrees, about 0.5 to 1.5 s per frame: roughly 1 to 2 h for the full run; held-out fresh builds about 20 min; motion and tree stages minutes; timing blocks minutes per mesh (eight arms, 25 rounds, 8 paths). Full run about 2 to 3 h, under the 6 h limit. GPU memory none; resident RAM under 1 GB.
- Open for the main session: the TODO in run_flow.py on the frame-0 labels (section 4); pins and tool_sha256 empty; the owner confirms the gate (tagged).

2026-11-13: fixes after the re-audit (worker; coordinator's list; not built, not run, nothing trained):
- S1-1 (learned arm paid three full-tree passes and a copy per frame for 31 candidates): the learned update now computes the SAH, centre and move of the candidates only, from the box arrays; the triangle sums are kept current and recomputed only under rebuilt roots (`RefreshTriangles`); the second refit runs only when a root was chosen; the root choice walks the 31 candidates (parent index per candidate), not all N nodes. The one full pass that remains is the refit every arm pays. Cost of a perfect oracle now bounded by the refit, not by the 3N work; not measured.
- S2-2 (PASS unearned): mark added in the gate summary and the gate note when a tier's gate passes and a constant ablation is at least as fast with an SAH ratio at most the learned arm's (`unearned_pass`); tagged [ambigious] [need revision] (section 3.8).
- S2-3 (stale prev centres): after the final refit, every candidate's centre is stored, so nodes under rebuilt roots carry their new centre into the next frame.
- S2-4 (A/A reach): timed rounds 50 (was 20) in the configuration and the plan; the A/A limit may still be missed, which is a BLOCKED, not a verdict.
- S3-5 (the root): the root is a candidate; the plan's limit and the summary's note now say so (depth 4 or less, the root included).
- S3-6 (README run paths): the README run commands were mangled by an escape; rewritten.

2026-11-15 (main session): growth-threshold ablation arm added (worker); built, pinned; fix inside the idea: the arm count call missed growth_tau. Full run 1 INCOMPLETE on the A/A control (T100k 1.0051, 0.651 %; T250k 1.0053, 0.427 %); reported learned / baseline 1.85-2.25. Re-run with 150 timed rounds from the timing stage.

2026-11-15 (main session): re-run. BLOCKED 2026-11-15 (re-run with 150 timed rounds, the one re-run of its INCOMPLETE; hardware record VALID): the pooled A/A control still fails at T100k (median 1.0041, half-width 0.537 %; limits 0.25 % from 1 and 0.5 %); T250k (1.0024, 0.360 %) and T500k (0.9995, 0.163 %) pass. Reported, not a verdict: learned / baseline 2.25 (CI upper 2.88) at T100k, 2.08 (2.58) at T250k, 1.84 (2.37) at T500k, i.e. 84-125 % slower; quality (SAH) vs baseline 0.98-1.03.
