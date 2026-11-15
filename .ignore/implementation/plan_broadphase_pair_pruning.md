# Plan: a collision broad phase with learned pair pruning per region (idea 116)

**Plan Status:** PLANNED 2026-11-13; fixed after the pre-run audit and three re-audits (section 6). The gate in section 2 is DECLARED by the owner (round 51, item 1) and REDESIGNED (round 51, item 5, [ambigious] [need revision]). Backlog: `broadphase-pair-pruning` (to be added by the main session). Folder: `playground/116_broadphase_pair_pruning/`.

**Source:** the owner's request of 2026-11-13: ideas that use a tree built once over the mesh plus data from many views (or object motion) to train a small model that cuts X. This idea cuts candidate collision pairs. It learns from object motion, not from camera views, so it is a separate line from the camera-view ideas.

## 1. Why

A collision broad phase finds the pairs of bodies whose boxes overlap before the narrow phase tests the shapes. The usual engine broad phase, sort-and-sweep on one axis, tests every body against its neighbours in sorted order each frame, so the candidate pairs and the sort grow with the body count. Most bodies in a frame are far from most others and never touch. A network that reads the recent motion of the bodies in each region of a tree built once over the mesh can say which regions hold no overlapping pair in the next frame; those bodies are left out of the sweep. The cost is missed overlaps, so the threshold is chosen on held-out motion to keep missed overlapping pairs at or below 0.1 % of all overlapping pairs.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

Declared by the owner in round 51, item 1 (2026-11-13). REDESIGNED 2026-11-13 by the owner's round 51 item 5 redesign: the gate now names the confirm scenes (split seed 20261119), where the hole-budget step chosen on the test scenes is confirmed once. Tagged [ambigious] [need revision] for the owner to read.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on held-out body motion (the confirm scenes: 16 fresh scenes of 100 frames, 512 bodies each, split seed 20261119 of the confirm split, at the one hole-budget step chosen on the test scenes, split seed 20261118), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled CPU time per frame of the learned broad phase (per body the region of its centre in the mesh's tree cut, the keep table of the region network at its threshold, then sort-and-sweep over the bodies in kept regions) / the pooled CPU time per frame of sort-and-sweep over all bodies, the same boxes < 1, and the upper end of its 95 % bootstrap CI over whole test scenes (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (sort-and-sweep over all bodies timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the timing host's CPU is not the one named in configs/broadphase_pair_pruning.json, the verdict is INCOMPLETE, recorded BLOCKED. Missed overlapping pairs (correctness) are reported only.

Reported, never gated: candidate pairs (learned / sort-and-sweep), missed overlapping pairs and their share, kept bodies per frame, the region count per mesh, and the network's inference time per frame (measured in Python, not in the timed loop, see section 5).

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their tier and triangle counts through idea 96's flow, loaded by path as idea 97 does. From idea 95's prepare stage (idea 79's groups.csv) each mesh contributes only its bounds (the box of its group centroids). The regions do not come from the mesh (section 3.2). Idea 93's `pooled_median_ci` and `pooled_control` (P), idea 56's `split_bootstrap_draws` (K), idea 73's CI constants (BAR), idea 92's timing recipe (warm-up rounds, timed repeats, a seeded arm order per round), idea 95's `gate_spec`. The renderer is not used: this is CPU work only.

### 3.1 Scenes and motion (pure, `split_motion`)

- Splits and seeds (frozen): `train` 20261116, `calib` 20261117, `test` 20261118, `confirm` 20261119 (fresh; used once, for the chosen hole-budget step, plan 3.7). Scene s of a split is drawn from `numpy.random.default_rng([split_seed, s])`.
- Full run: train 8 scenes of 150 frames, calib 4 scenes of 100 frames, test 16 scenes of 100 frames, confirm 16 scenes of 100 frames; 512 bodies per scene. Quick run: train 4 of 60, calib 2 of 40, test 4 of 40, confirm 4 of 40.
- Bodies are axis-aligned boxes of half size `half_frac` (0.002) times the diagonal of the mesh's bounds (the box of its group centroids). Each free body is a damped spring (`spring` 0.0005 per frame, `damping` 0.9) to one of 3 attractors (drawn per scene, drifting slowly), with noise of `speed_frac` (0.01) times the diagonal times 0.3 per frame, reflected at the bounds' walls. Positions at frame 0 are uniform in the bounds.
- Resting pairs (`rest_pairs` 32, `rest_speed` 0.02): pair k is bodies k and rest_pairs + k; both members sit half a size either side of a shared centre that drifts slowly (velocity std `speed` x `rest_speed` per frame, damped 0.99). The members overlap while they stay together, so the contacts persist for many frames. They are the only source of persistent contacts; the free bodies make few, short contacts.
- Why this design (third re-audit, S0-1): with free bodies alone, contacts last 2-3 frames and form anywhere (P(1|1) 0.41, P(1|0) 0.06), so no network could cut the sweep at 1 % holes. Faster free motion made contacts persist only by collapsing the crowd (oracle keeps 0.92). The resting pairs give persistent, predictable contacts (P(1|1) about 0.9 on the real meshes) while the free bodies stay spread,, so the transient share of pairs stays small.
- Why a spring, not a constant pull: the first version pulled every body at a constant speed to the attractors, so by frame 30 all bodies sat in 3-4 regions and a perfect region oracle kept every body. The spring's pull shrinks as a body nears its attractor, so the spread settles. The steady state is checked by the unit test `test_steady_motion_does_not_collapse` (the spread at the last frame, not a number recorded here).
- Sanity check (motion stage, pure `oracle_kept_share`): on the training scenes, a perfect region oracle (a body is kept when its region holds an overlapping pair at its frame) must keep below `oracle_share_max` (0.6) of the bodies on average. Otherwise the run ends INCOMPLETE before any test file is written. Measured by the unit test `TestRealMeshes` on T100k_1 and T250k_1 (the auditor's approach): 0.436 and 0.435.
- Contact check (unit test `TestRealMeshes`, the auditor's probes): on the same two meshes, the learned arm (seed 1337, lagged-label features, tau chosen on the calib scenes at budget 0.01) keeps the sweep's candidate pairs at 0.543 (T100k_1, cut 45.7 %) and 0.517 (T250k_1, cut 48.3 %) of the all-body count, on the test scenes. The count-only features reach 0.753 (T100k_1) and 0.785 (T250k_1) at budget 0.01 in the same probe runs, so the lagged labels carry most of the cut. The test asserts a ratio below 0.9 on both meshes.
- Resting pairs stay in contact (unit test `TestResting`): pair 0 overlaps on every frame of the checked scene.
- Output of `split_motion`: float32 (scenes, frames, bodies, 6), min corner then max corner.

### 3.2 The regions (pure, `kd_partition`, `region_ids`)

- The regions are a k-d partition of the MOTION space, not of the mesh. Per mesh: the bounds are the box of the group centroids (idea 79's groups.csv); the training scenes (3.1, split `train`) give the body centres; `kd_partition` splits the bounds `region_depth` (6) times, each cell at the median of the training centres inside it along its longest side (float32 split values, so neighbouring cells touch exactly). That gives 64 cells that tile the bounds, and each cell stores its split axis and split value.
- Why not the tree cut (the first version): the cut boxes covered 25 to 59 % of the root volume and 59 % of the bodies fell into four regions, so the oracle kept 0.83 to 0.87 on the real meshes. The mesh's tree describes where the mesh is, not where the bodies move.
- `region_ids(centres, left, right, region, axis, split)`: the region of each body centre by PLANE TESTS. From the root (node 0), at each node above the cut compare the centre's coordinate on the node's axis with the node's split (`<=` goes to the left child), until a leaf (its `region` is >= 0). That is depth compares per body (6 at most), no box arithmetic. The tool's `RegionOf` does the same walk; the `--dump-regions` check compares the two exactly.
- Why planes (third re-audit S0-2): the nearest-box walk computed 18 432 gap evaluations per pass, more than the whole 8 400-evaluation baseline. The plane test is the same partition with one compare per level.
- The cell boxes (float32 in the regions file, read back as float64) give the extent feature (`log_extent`) and the distance rule. Inside the bounds the cells tile the space, so every centre of a training scene reaches its own cell.
- The gate sentence (section 2) names the mesh's tree cut in its phrase "the region of its centre in the mesh's tree cut", which is kept verbatim as declared; the regions are the k-d cells of 3.2.

### 3.3 The network (pure numpy, `fit_logistic`, `predict`)

- Label, per frame t and region r: 1 when some overlapping pair at frame t has a body in region r (computed from the body positions at t).
- Features, per frame t and region r, from frames t-1 and t-2 only (the broad phase at frame t must not need frame t): `log1p(count_{t-1})`, `log1p(count_{t-2})`, their difference, the mean body speed in region r at t-1 (|centre_{t-1} - centre_{t-2}|), `log1p` of the region cell's diagonal, and the region's overlap LABEL at t-1 and t-2 (1 when some overlapping pair at that frame has a body in the region; computed from the positions at t-1 and t-2, so causal; third re-audit S0-1: the lagged labels carry the persistent contacts). A frame that does not exist (t-1 or t-2 below 0) contributes zeros: frame 0 never sees its own counts or label (re-audit S3-6). Standardised with the training mean and deviation.
- Model: logistic regression, full batch, `epochs` 300, learning rate 0.1, L2 1e-4, positive-class weight equal to negatives over positives. Initial weights from `split_init(seed)` (a seeded normal draw, scale 0.01). Seeds 1337, 2024, 7 (quick: 1337).
- Output: probabilities float32 (scenes, frames, regions) for calib and test scenes.
- Ablations (reported, never gated), run through the same threshold rule and the same tool arms: `const`, a constant keep score equal to the training positive rate (it keeps every region, so it measures the lookup and the sweep with no pruning); `dist`, the distance rule `1 / (1 + d)`, where d is the distance from the region's box to the midpoint of the NEAREST OVERLAPPING PAIR of the PREVIOUS frame (frame 0 uses itself; a frame with no overlapping pair scores 0; `distance_probs`). Causal, no network. (Re-audit S2-4: the first version measured from every body, which keeps every region with a body near it, so it kept everything.)
- Network guard (`network_reasons`, owner round 51 item 3), per mesh and seed, on the test scenes: the run ends BLOCKED, never PASS, when (a) every region's keep score is the same on every test view, (b) the kept share of bodies is at least 0.98 or at most 0.02, or (c) the learned candidate pairs are at least the baseline's (it changes nothing beyond the baseline). The two thresholds 0.98 and 0.02 are the pre-run audit's, written in the config (`degenerate_keep_share_max`, `degenerate_keep_share_min`).

### 3.4 The threshold (pure, `choose_tau`)

- A region is kept at frame t when its probability is at least tau (compared in float32).
- A pair is reported by the learned pass only when both bodies are in kept regions. Missed share = 1 - reported / all overlapping pairs, on the calib scenes.
- `choose_tau(probs, body_region, pair_frames, pair_i, pair_j, budget)` returns the largest candidate tau (the unique probabilities, sorted) whose missed share is at most the budget. The budget is a ladder (`hole_budget_ladder` [0.001, 0.003, 0.01], owner round 51 item 9): tau is computed per step; the first step is the strict one (0.001). Missed share is non-decreasing in tau, so the search is a bisection. With no overlapping pair on the calib scenes it raises ValueError (the flow ends INCOMPLETE).

### 3.5 Binary files (frozen layout, written by the flow, read by the tool)

- Regions `PREFIX_regions.bin`: int32 R (the region count), int32 N (the partition's nodes), then N int32 left children, N int32 right children (-1 for a leaf), N int32 region ids (the index of a leaf, -1 above the leaves), N int32 split axes (-1 for a leaf), N float32 split values (0 for a leaf), then N boxes (float32, 6 per box: the cells, read by the flow only). Node 0 is the root; children have larger ids. The reader checks that each region id 0..R-1 appears once and that every inner node has a split axis 0..2 and valid children.
- Bodies `bodies_<split>.bin`: int32 S, int32 T, int32 K, then S x T x K boxes (float32, 6 each), scene-major then frame-major.
- Probabilities `probs_<split>_seedS.bin`: int32 S, int32 T, int32 R, then S x T x R float32, scene-major then frame-major.

### 3.6 Tool `nosp_x116_broadphase_pair_pruning` (C++, CPU only)

CLI:

    nosp_x116_broadphase_pair_pruning --regions PATH --bodies PATH --probs NAME=PATH [--probs ...]
        --arm NAME=sap [--arm NAME=sap] [--arm NAME=learned:PROBSNAME:TAU ...]
        --warmup W --repeats R --order-seed S --out PREFIX [--dump-regions PATH] [--self-check]

- `sort`: the sort of the baseline alone (`sort_only` arm, reported, no sweep, no pairs counted): the flow reports its share of the baseline's time, so a PASS margin can be read against the sort's share.
- `sap`: sort-and-sweep over all bodies (the baseline). `learned:P:TAU`: region of each body (the plane walk of 3.2, six compares at most, inside the timed pass), keep the bodies whose region has probability at least TAU at this frame, sort-and-sweep over the kept bodies. Both arms sort from the identity order each pass (a cold sort; see section 5).
- Per (scene, frame): the overlapping pairs of all bodies are counted once outside the timed loop (`true_pairs`). Then `warmup + repeats` timed rounds; each round runs every arm once in a seeded order (splitmix64 seeded from the order seed, the scene, the frame and the round, Fisher-Yates). The order never starts a round with the arm that ended the previous round (across frames too): such a round rotates by one. Warm-up rounds are not recorded.
- Timing: one sample is a block of `kBlock` = 8 passes back to back, divided by 8 (a pass is 10 to 100 microseconds, too short for the clock). `cpu_ns_median` is the sorted sample at index repeats / 2; `cpu_ns_min` is the smallest. Values are printed with 3 decimals.
- Zero allocation in the timed passes: `Scratch::Size` sizes the buffers once; a pass writes into them and never calls push_back, resize or new.
- `--dump-regions PATH` writes int32 (scenes, frames, bodies) region ids for all bodies, untimed, for the flow's exact check against `region_ids`.
- `--self-check`: a fixed four-body scene over a hand tree of two regions (the root splits on x at 5.0); exit 0 when the sweep reports the two true pairs, the learned pass with region 0 kept and region 1 dropped reports A-B only, and the plane walk gives the hand answers (a body centred exactly on the split, x = 5.0, goes to the left child, region 0; x = 5.5 goes to region 1).
- Exit codes: 0 ok, 1 error (bad file, bad argument, a dimension mismatch), 2 self-check failed.
- Output `PREFIX_broadphase.csv`: `#` header lines `tool`, `host_cpu` (the CPU brand string), `order_seed`, `warmup`, `repeats`, `scenes`, `frames`, `bodies`, `regions`; then the columns

    scene,frame,arm,candidates,reported_pairs,true_pairs,kept_bodies,cpu_ns_median,cpu_ns_min

  one row per (scene, frame, arm).

### 3.7 Flow (`scripts/run_flow.py`)

Stages, in order: `source` (pins and idea 96's and idea 95's recorded outputs: state.json files and the groups.csv of idea 95's prepare stage for each mesh, the same hashes idea 100 pins; the code pins empty = INCOMPLETE), `tool` (pin, `--self-check`), `tree` (3.2: the bounds of each mesh's group centroids, the k-d partition of the motion space fitted on the train scenes, the regions file per mesh), `motion` (3.1: the sanity check on the train scenes, oracle_share_max, then the test and confirm bodies files), `train` (3.3, per seed: keep scores for calib, test and confirm, the labels of each scene feed its features, inference time measured on the test scenes; the constant regions counted per split; the two ablations written the same way), `tau` (3.4, per mesh, budget step and variant, into `taus.json`; the distance rule's threshold is fixed at step 0 for every step, [ambigious] [need revision]), `timing` (the tool per mesh and split (test, confirm): `sap`, `sap_b` (A/A), `sort_only` (reported), and one learned arm per budget step and variant (3 seeds and 2 ablations per step); the header, the rows, the sap parity and the region parity are checked), `score` (the ladder on the test split: for each budget step in order, the per-tier pooled statistic with sort-and-sweep as the denominator, the A/A controls of both splits, the network guard per seed and split (constant regions per split), the ablations and the sort share; the chosen step is the first that passes with no degenerate network, else the last; that one step is then evaluated once on the confirm split; a degenerate confirmed network ends the run `Incomplete("BLOCKED: degenerate network ...")`, a failed control or short tier `BLOCKED`), `summary` (the gate, one row per tier, on the confirm split, the ladder log, the PASS UNEARNED marks, and `gate_summary.md`).

Hole-budget ladder (owner round 51, item 9): steps 0.001, then 0.003, then 0.01 (`hole_budget_ladder`). Each step is logged in `gate_summary.md` and in the plan's log. The final step is confirmed once on fresh scenes (split `confirm`). The gate sentence, the pooled A/A control and the network guard are not loosened.

Config `configs/broadphase_pair_pruning.json`: the code pins, `tool_sha256` and `cpu_required` empty (filled by the main session after review; an empty pin ends the run INCOMPLETE); the source runs' state hashes and group hashes filled (they match idea 100's pins); `region_depth` 6, `bodies` 512, `half_frac` 0.002, `speed_frac` 0.01, `spring` 0.0005, `damping` 0.9, `rest_pairs` 32, `rest_speed` 0.02, `oracle_share_max` 0.6, `hole_budget_ladder` [0.001, 0.003, 0.01], the MLP settings above, `warmup` 5, `repeats` 20, `quick_repeats` 3, `order_seed` 20261316, the A/A limits 0.5 % and 0.25 %, `degenerate_keep_share_max` 0.98, `degenerate_keep_share_min` 0.02. No idea 100 code is loaded any more.

Pure tests in `tests/` (no binaries run): the gate text against this plan and that it names the confirm scenes, the GateSpec consistency, the plane walk on a hand tree (ties included), the k-d partition (it tiles the bounds; the centres fall in their own cells), the resting pairs (in contact on every frame of the checked scene), the regions file round trip, `overlap_pairs`, the distance rule on a hand case (pairs at t-1), the oracle on a hand case, the frame-0 feature leak, the lagged labels (causal), `choose_tau` on a hand case, the network guard's cases, `split_motion` shape, determinism and steady spread, the reader of the tool's CSV, the config's source runs, the stage list and wiring of `run_flow.py` read as text, and on the two real meshes T100k_1 and T250k_1 (skipped when idea 95's outputs are absent): the oracle share of the training scenes, which must be below `oracle_share_max`, and the learned arm's sweep ratio at budget 0.01 on the test scenes, which must be below 0.9.

Cost estimate (full run, this laptop, CPU only): timing about 9 meshes x 2 splits x 1600 scene-frames x 18 arms x 25 rounds x 8 passes at about 50 microseconds, about 1.5 hours; training, tree and motion under 10 minutes; the tool's inputs are about 40 MB. Total under about 2 hours, well under the 6-hour limit. GPU memory: none. Host RAM: under 0.5 GB. Quick run: minutes.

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
- Cold sort (pre-run audit item 6, NOT fixed in the 2026-11-13 fixes; the owner decides before the run): both arms sort from the identity order each pass. A real engine sort-and-sweep keeps last frame's order, so the baseline is slower than an engine's and the learned arm's gain partly means "sorting fewer bodies from scratch". The gate sentence is kept; this is stated here, not in the gate. A kept-order baseline is a separate design (a carried order per arm, an adaptive sort, and a restore step outside the timer).
- Tiers: every tier times 512 bodies (the gate sentence says so). The tiers differ only in their meshes, so the triangle count never enters the timing; the tier rows are three looks at the same kind of work on different trees (audit item 7, declared here).
- Ablations (constant, distance rule) are reported only. A tier that PASSES is marked "PASS UNEARNED" in the summary when an ablation's pooled median is at least as fast as the learned arm's (the learned arm then made no choice that paid).
- Network inference time (the `predict` call on the test scenes, timed in Python, outside the tool's timed loop) is reported per mesh as microseconds per frame; it is not charged to the gate (plan 3.7 and the gate sentence, which keep the gate on the CPU time of the learned pass).
- The `cpu_required` check is a substring test of the CPU brand string; the AC-power check is not wired.

- The motion is synthetic and built to have persistent contacts (resting pairs, 3.1). Real scenes have other contact statistics; the gate says only what happens on these scenes.
- The learned arm's cut depends on the persistent contacts: the transient contacts of the free bodies stay unpredictable, so the budget that keeps missed pairs low also keeps their regions open. The ladder (0.001, 0.003, 0.01) shows where the cut stops.
- The distance rule's threshold is taken at step 0 for every ladder step (re-audit S3-6, [ambigious] [need revision]); the distance ablation therefore does not change along the ladder.
- The gate's confirm split (seed 20261119) is used once, for the chosen step; the choice of step uses the test split (seed 20261118) only.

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

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Idea 116 audit (read-only)**
> 
> **S0**
> 1. `cpp/src/x116_broadphase.hpp:91-112, 128-141` — region lookup is a brute-force scan of all R (~64) boxes in float64 for every body, every timed pass: ~512×64×3 double ops ≈ 100k+ ops, more than the whole 512-body sweep (sort ~4.6k compares + a few k candidate tests). The learned arm pays this for all bodies before sweeping the kept ones, so it will lose on cost unrelated to the idea; a FAIL would be unearned. Fix: descend the tree (O(depth)) or a fixed grid of region ids, or precompute region ids outside the timed pass and state that in the gate.
> 2. `scripts/run_flow.py:333-395` — no degenerate-arm guard. `choose_tau` always succeeds at the lowest probability (keep everything), so a flat network yields a learned arm = sap + lookup overhead, and a prediction that keeps nothing cannot happen but keeping all can. Add: per mesh/seed, INCOMPLETE if `kept_share > 0.98` or `candidate_ratio >= 1`, and assert sap `reported_pairs == true_pairs` on every row.
> 
> **S1**
> 3. `scripts/run_flow.py:150-160` — `group_table` always raises Incomplete; `tree` cannot run. Wire idea 100's recipe (`run_flow.py:136-153, 195-226`: `idea95_root`, `idea95_state_sha256`, `group_pins`, `groups.csv` columns cx/cy/cz/triangles) and add those keys to the config.
> 4. `scripts/run_flow.py:103-108, 172-175` vs `x116_io.hpp:13` — the flow's `region_ids` uses float64 tree boxes while the tool reads the float32 file; the exact `--dump-regions` parity check (`run_flow.py:323`) can fail on near-ties. Store `region_min/max` as `astype(np.float32).astype(np.float64)` (same for the `extent` feature, for consistency).
> 5. `configs/*.json:6-7,32,36,40-43` — all pins, `tool_sha256`, `cpu_required`, `groups_file` empty (run ends ERROR via `StepFailed`, not INCOMPLETE as the config comment claims; `run_flow.py:122`).
> 
> **S2**
> 6. Baseline fairness, `x116_broadphase.hpp:115-124` — sap re-sorts from identity order every pass; a real engine SAP keeps the previous frame's order (near-free insertion sort). The learned arm's gain would partly be "sorting fewer bodies from scratch". Keep sorted order across frames per arm in `Scratch` (one `order_` per arm), or declare the cold sort in the gate.
> 7. Tiers are meaningless here: 512 bodies in every tier, triangle count never enters timing; "per tier" rows measure the same thing three times. Say so in the plan or vary body count per tier.
> 8. Timer granularity, `nosp_x116_*.cpp:366-368` — one ~10-30 µs pass per `steady_clock` sample. Time a block of B=8 back-to-back passes per sample and divide.
> 9. `tests/test_broadphase_pair_pruning.py:159-162` asserts empty pins/`tool_sha256`/`cpu_required`; it will fail the moment the run is prepared. Delete it.
> 
> **S3**
> 10. Order rule: Fisher-Yates per round only; no "no arm twice in a row across rounds" (`nosp_x116_*.cpp:354-363`).
> 11. `nosp_x116_*.cpp:96` — `0x80000002 + leaf` is unsigned→int under /W4 (warning C4245, not an error); cast explicitly.
> 12. CMake TODO: AC-power check not wired; `cpu_required` check is substring only.
> 13. Features `log_count_1`, `log_count_2`, `count_change` are collinear (harmless with L2).
> 
> Checked and fine: gate text matches plan section 2 word for word; GateSpec/phrase consistent; stage list complete; quick mode uses `quick_seeds`/`quick_repeats`/quick scenes; no held-out leakage (train→fit, calib→tau, test→timing only); CLI flags, `--out` prefix → `run_broadphase.csv`, header keys, CSV columns and binary layouts all match between flow and tool; tau round-trips via `repr`/`strtof`; self-check arithmetic is right; zero allocation in timed passes; reused APIs (`build_tree`/`Tree.left/right/box_min/box_max`, `pooled_median_ci`/`pooled_control` keys, `F96.F93/F92/Z`, `Z.TIERS/QUICK_TIER/group_names/tier_shortfalls`, `K.split_bootstrap_draws`, `BAR.CI_*`) exist with the signatures used; no GPU; every stage is seconds to minutes (far under 6 h); no Windows macro clashes, compiles on MSVC as written.
> 
> **READY AFTER FIXES** — but items 1 and 6 decide whether the gate measures the idea or the lookup/sort implementation; fix both before the owner confirms the gate.

Owner's answer (2026-11-13, round 51, multiple choice): READY AFTER FIXES; keep the declared gate; fix every S0 and S1; add the network-must-decide guard and the constant/distance ablation. Synthetic deterministic scenes, as the plan says.

2026-11-13: fixes after the pre-run audit (worker). The gate sentence in section 2 is unchanged.

- S0 1 (lookup cost): regions file is now the tree (left, right, region, boxes, section 3.5); `RegionOf` and `region_ids` descend the tree, O(depth) per body, the same rule in C++ and numpy (3.2).
- S0 2 (no degenerate guard): `network_reasons` (3.3) ends the run `BLOCKED: degenerate network` on a constant output, a kept share at least 0.98 or at most 0.02, or candidate pairs at least the baseline's; `timing` asserts sort-and-sweep reports the true overlapping pairs on every row.
- S1 3 (group table): `read_groups` reads idea 79's groups.csv of idea 95's prepare stage (cx, cy, cz, triangles), as idea 100 does; the config pins the same groups.csv hashes idea 100 pins; `groups_file` removed.
- S1 4 (float32 parity): the regions file stores float32 boxes; the flow reads them back (`read_regions`) and uses those values for the lookup and the extents.
- S1 5 (pins): an empty pin ends the run `INCOMPLETE` ("not pinned yet"), not ERROR. Code pins, `tool_sha256` and `cpu_required` stay empty for the main session.
- Owner round 51 item 3: the constant-rate and distance-rule ablations are written with the network's files and timed as arms `learned_const` and `learned_dist`; reported per tier and per mesh, never gated.
- S2 6 (cold sort): NOT fixed; declared in section 5. Open for the owner before the run.
- S2 7 (tiers): declared in section 5.
- S2 8 (timer granularity): a sample is a block of 8 passes, divided by 8.
- S2 9 (stale test): the test that pinned empty values is deleted; the tests now cover the descent, the file round trip, the guard and the ablation rule.
- S3 10 (arm order): no arm twice in a row, across rounds and frames (a rotation by one).
- S3 11 (cast): the CPUID leaf is cast explicitly.
- S3 12 (CMake TODO): not changed; the AC-power check and the substring check remain open (section 5).
- S3 13 (collinear features): not changed; harmless with L2.

Checks run: `python -m py_compile` on the three Python files, and the unit tests (30 pass). Nothing built or run.

Cost estimate: under one hour of CPU for the full run, no GPU memory (section 3.7).

2026-11-13: fixes after the re-audit (NEEDS REDESIGN, coordinator). The gate sentence is unchanged; it is DECLARED (round 51 item 1).

- S0 motion (constant-speed pull collapsed the bodies into 3-4 regions, the oracle kept all): damped springs with noise (3.1), half_frac 0.005; the motion stage stops INCOMPLETE unless a perfect region oracle keeps below 0.6 of the training bodies (`oracle_kept_share`, section 3.1). Constants set by a numpy probe on the training seed (oracle kept share 0.31 at spring 0.01, 0.60 at 0.02, 0.84 at 0.05; spread and speed steady after about 50 frames).
- S2-2 gate: DECLARED (headers, section 2, `DECLARED` in the core, tests, README, run_all.bat). Gate sentence unchanged, so no REDESIGNED heading.
- S2-3 `sort_only` arm: the sort alone, reported; the score reports its share of the baseline (`sort_share`, and pooled per tier).
- S2-4 distance ablation: measured from the nearest overlapping pair of the previous frame (not from every body), so a region far from every overlap is dropped.
- S3-6 features: frame 0 and any missing earlier frame contribute zeros (no own-frame leak).
- S3-7 inference: the network's `predict` time per frame on the test scenes is measured and reported per mesh (never gated).
- Summary: a tier that PASSES is marked "PASS UNEARNED" when an ablation's pooled median is at least as fast as the learned arm's.

Checks: py_compile on the three Python files, unit tests (pure Python, no binaries run). Nothing built or run.

2026-11-13: fixes after the second re-audit (NEEDS REDESIGN, coordinator). The gate sentence is unchanged (DECLARED, round 51 item 1).

- S0-1 regions: the tree cut was not a partition of the motion space (its boxes covered 25 to 59 % of the root volume; 59 % of the bodies fell into four regions; the oracle kept 0.83 to 0.87 on the real meshes). The regions are now a k-d partition of the motion space (3.2): `kd_partition` splits the mesh's bounds 6 times at the medians of the train scenes' centres, giving 64 cells that tile the bounds. The mesh enters only through its bounds; idea 100's node_core is no longer loaded. Measured by the unit test `TestRealMeshes` on T100k_1, T250k_1 and T500k_2 (the auditor's approach): oracle kept share on the train scenes 0.308, 0.308, 0.365 (limit 0.6); the cells tile the bounds (volume share 1.0) and every training centre lies in its own cell.
- S0-1 motion: half_frac 0.005 kept 0.66 to 0.73 on the real meshes (the earlier 0.31 measured a synthetic grid), so half_frac is 0.003 (3.1).
- S0-2 budget: `hole_budget_ladder` [0.001, 0.003, 0.01] (owner round 51 item 9). The steps run on the test scenes in order; the first step that passes with no degenerate network is chosen (else the last); that step is confirmed once on fresh scenes (split confirm, seed 20261119, 16 scenes). Each step is logged in gate_summary.md. The gate, the A/A control and the network guard are not loosened.
- S1-3 unverified claims: the "checked on the training seed" claims are removed from the plan and the code. The steady state is tested by `test_steady_motion_does_not_collapse`; the oracle by `TestRealMeshes`.
- Earlier numbers in this log (0.31 and 0.60 for spring 0.01 and 0.02, 0.84 for 0.05) came from the synthetic grid; they are not evidence for the real meshes.

Checks: py_compile on the three Python files; the unit tests (37 pass, 3 real meshes included, about 30 s). Nothing built or run.

2026-11-13: fixes after the third re-audit (NEEDS REDESIGN, owner chose one more redesign). The gate is REDESIGNED (section 2, [ambigious] [need revision]): it names the confirm scenes (split seed 20261119).

- S0-1 contacts: the free bodies alone gave contacts of 2-3 frames (P(1|1) 0.41, P(1|0) 0.06). Faster free motion made contacts persist only by collapsing the crowd (probe: oracle 0.92 at speed 0.001). The motion now has resting pairs (`rest_pairs` 32: persistent contacts, P(1|1) about 0.9) on free bodies that stay spread (half_frac 0.002, spring 0.0005). Features gain the overlap labels at t-1 and t-2 (causal). Measured by the unit test `TestRealMeshes` (the auditor's probes, copied): on T100k_1 the oracle keeps 0.436 and the learned arm's sweep ratio at budget 0.01 is 0.543 (cut 45.7 %); on T250k_1 the oracle keeps 0.435 and the ratio is 0.517 (cut 48.3 %). Count-only features reach 0.753 and 0.785 in the same probe runs. The unit test `TestResting` checks that pair 0 stays in contact.
- S0-2 lookup: the nearest-box walk is replaced by plane tests (axis and split per inner node, six compares per body, the same walk in C++ and numpy); the dump parity check is kept. The self-check tree now splits at x = 5.0.
- S1-3 gate: the gate sentence names the confirm scenes (seed 20261119), tagged [ambigious] [need revision].
- S2-4: constant_regions counted per split (calib, test, confirm); the guard reads the split it judges.
- S3-6: tree_cut is removed (dead); the distance rule's threshold is fixed at step 0 for every ladder step ([ambigious] [need revision]).

Checks: py_compile on the three Python files; the unit tests (includes the two real meshes, about one minute). Nothing built or run; the flow is not run.

2026-11-14: fourth audit (fable, read only): READY AFTER FIXES. Lookup parity and timing sound; cost about 2.3 h with the fixes. The win is largely by construction (resting pairs drift slowly: 'a region with a contact last frame' is most of the answer). To fix before the run: S1-1 add a timed `lag` ablation (label at t-1 plus 0.5 x label at t-2, tau per budget step) so the unearned check covers it; S1-2 the distance ablation's tau is fixed at step 0 (run_flow.py:398-402), choose it per step; S1-3 frames without history (t = 0) keep everything for every variant (run_flow.py:340, 359-361); S1-4 lagged labels come from the full overlap set, which the learned arm does not see: declare it in plan section 5 and gate_summary, and report a closed-loop missed share (reported only) [ambigious] [need revision]; S2 unearned logic into a tested pure function; S3 gate text 'whole test scenes' vs confirm scenes, 'MLP' wording, 21 arms after S1-1. Not applied yet.

2026-11-14: audit 4 fixes applied: S1-1 lag ablation (`lag_scores`, reported, in the unearned check; 21 timed arms); S1-2 the distance rule's tau is chosen at every step; S1-3 frames without history keep every region for every variant (`no_history_kept`); S1-4 declared in gate_summary 'What this does not say' (the closed-loop missed share is NOT reported yet) [ambigious] [need revision]; S2 unearned check moved to the pure `unearned_ablations`, tested. S3 text items not changed. 41 tests pass; not built or run.

2026-11-15 (main session): built, pinned, quick run (wiring only: A/A noisy at 3 rounds, learned / sweep 1.88). FAIL 2026-11-15 (full run; hardware record INVALID on one load sample of 9.3 % (git) while the A/A passed in every tier): learned / sort-and-sweep CPU (pooled, worst seed, confirm split, hole step 2 = 0.01) 1.5702 (CI upper 1.5815) at T100k, 1.6444 (1.6573) at T250k, 1.7212 (1.7320) at T500k, i.e. 57-72 % slower; all three hole-budget steps fail on the test split; no network degenerate; the network halves the candidate pairs (0.45-0.62 of sweep's) but its per-region bookkeeping costs more; ablations: constant 1.75-1.78, distance rule 1.42-1.61, lagged-contact 1.75-1.78; pooled A/A 0.9990-1.0001, half-width 0.14-0.17 %.
