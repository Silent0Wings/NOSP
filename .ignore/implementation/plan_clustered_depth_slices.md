# Plan: learned depth slicing of the camera-aligned light clusters (idea 107)

**Plan Status:** DONE 2026-11-13: BLOCKED before any run (three audits; the timed quantity cannot show the network's effect). Was REDESIGNED 2026-11-13 (owner round 51, item 5: a baseline that does real work, the network-must-decide guard, a constant ablation, a way for the learned arm to win). Gate in section 2 tagged [ambigious] [need revision]; not declared by the owner. Nothing is built or run. Backlog: `clustered-depth-slices` (to be added as a speculative entry). Folder: `playground/107_clustered_depth_slices/`.

**Source:** the main session's pick list of 2026-11-13 (`.ignore/ideas_spatial_x_picks_2026-11-13.md`, pick 2: "learned depth slicing for clustered shading", optimised for empty or overfull light clusters). Owner line: "a tree built once over the mesh plus data from many views trains a small model that cuts X".

## 1. Why

Clustered shading cuts the view frustum into tiles on screen and slices in depth, and lists the lights that touch each cluster. The depth slices are normally fixed by a formula: the usual technique is exponential (logarithmic) slicing, with z_k = near * (far / near)^(k / K). Where the scene's lights sit at depths the formula does not match, many clusters are empty (wasted list builds) and some are overfull (every light in them is tested in the shading pass). A small model that reads the camera position picks the slicing per view, so the slices follow where the lights are. The cost measured is the CPU time of the per-view binning, plus the light tests it implies; both are reported.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

Declared by the owner? No. The owner reads this sentence before any run; a fable re-audit must find no S0 or S1 first.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distances 2, 4 and 8 times each mesh's unit radius, which is half its nearest far shell), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the clustered binning with the learned depth slices / the same pooled sum with the best constant gamma (the grid gamma with the least summed cost over the training views, the cost stated in plan section 3.4) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. The verdict is INCOMPLETE, recorded BLOCKED, when on any mesh and seed the learned gamma is the same on every gate view (standard deviation of log gamma below 0.1) or sits at a grid end (0.25 or 4) on every gate view, when its light tests, empty clusters and overfull clusters equal the constant's on every gate view, or when the logarithmic slices leave fewer than 16 lights in view on any gate view. Per tier, a pooled A/A control (the constant binning timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The logarithmic slices (gamma 1), the overfull and occupied clusters, the light tests, the lights per occupied cluster and idea 89's hole shares are reported only, never gated.

Terms used by the sentence: the **unit radius** of a mesh is half the smallest of idea 96's far-shell distances (`distances[0] / 2`); a light is **in view** when its projected box overlaps the screen in front of the camera; the **gate views** are idea 96's `cap_far_rows` (108 per mesh, the far shells at 2, 4 and 8 unit radii).

Why the redesign: the first gate used a unit radius of 1.0 in absolute units while the gate views were 7 to 27 units away, so the lights sat in a 1-unit ball, every gate view had a near-identical depth range, and the learned model was trained on a regime no gate view came from (pre-run audit, S0). The gate now refuses a learned arm that made no choice (degenerate network), and refuses a baseline that leaves too few lights in view (no real work). The constant arm is reported beside the learned arm, so a win over the baseline can be read against a fixed gamma.

Why the second redesign (re-audit of the same day): the lights were an isotropic ball around the rig and every view looked at the rig, so the best gamma did not depend on the view; the ridge weights on direction and distance were noise, the best constant (2.0) gave 0.919 against an oracle 0.901, and the learned arm could only tie the constant. The fixes: anisotropic light clusters (section 3.2), a gamma grid of 0.25 to 4 so that no learned value is censored at the grid end, a degenerate threshold of 0.1 on the spread of log gamma, a PASS marked unearned when the learned arm does not beat the constant (CI upper end 1 or more), a timed unit that binary-searches each light's slices and skips lights off the screen (section 3.5), and the empty, overfull and occupied counts read after the timer.

Why the third redesign (third re-audit, same day): the label minimised light memberships alone, which rewards collapsing the slices. Gamma 4 (the grid end) pushed the edges to the near plane, so 940 of 974 lights fell in one slice; the oracle was 4.0 on 65 to 100 of 108 gate views on all nine meshes, the constant was 4.0 everywhere, and the learned arm lost to it (CI above 1 on every mesh). The fixes: the label and the constant use a cost that penalises coarse clusters (light tests plus a shading proxy, section 3.4); the gate compares the learned arm with the best constant, not with gamma 1, which is reported only; overfull and occupied counts are reported beside the tests.

Check of the cost (pure core, CPU, this redesign; idea 96's quick pair and full meshes T100k_1, T250k_2, T500k_3, one model seed, the cost as in section 3.4): the oracle gamma (the cheapest grid gamma per gate view) is interior (strictly between 0.25 and 4) on 101 of 108 views of the quick pair and on 108 of 108 views of each full mesh; it takes 12, 11, 7 and 10 distinct values on the four meshes (so it varies by view); its median runs from 0.56 to 0.71; the best constant is 0.63 on all four meshes. The cost of the constant is 1.054, 1.023, 1.008 and 1.021 times the summed oracle cost, so the room for a learned arm is at most about 5 % of the cost proxy on these meshes, and a PASS will need the learned arm to recover most of it.

## 3. Design (frozen interfaces for the workers)

### 3.1 Shared basis (frozen)

- Idea 96's 9 merged meshes (T100k, T250k, T500k), their poses (`poses.csv` of idea 95, columns `index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,...`), and the held-out views of idea 96 (`cap_far_rows`, `direction_id`, `rig_centre`, `distances`), loaded through idea 96's flow by path as idea 97 does. Nothing of idea 96 is re-run.
- The renderer check and the timing recipe of idea 92 (warm-up, repeats, the header with renderer, AC power check through `src/tools/PowerStatusWin.cpp`), reused by path.
- Idea 93's `pooled_core` (per-tier pooled median and joint CI, pooled A/A control) and idea 56's bootstrap draws, reused by path.

### 3.2 Synthetic scene content (rule 9: seeded, in functions named `split_*`)

The meshes carry no lights, so each mesh gets a deterministic light set. Scale is per mesh:

- unit radius U = half of the mesh's nearest far-shell distance (`min(distances) / 2`, config `unit_radius_of_nearest_far_shell` 0.5). The gate views sit at 2U, 4U and 8U from the rig.
- `split_lights(seed, rig_centre, count, U, clusters=6) -> (count, 4)`: anisotropic. A seeded main direction; `clusters` clumps on that side of the rig, 0.3 to 1.0 U away; each light belongs to one clump and is spread along the clump's own seeded axis (standard deviation 0.35 U) and thin across it (0.08 U). Radii uniform in [0.02, 0.08] * U. Count 1024 per mesh. `numpy.random.default_rng(seed)` inside this function only.
- `split_train_views(seed, rig_centre, count, U, shell_range=(1.5, 9.0)) -> (count, 3)`: synthetic training cameras in uniform directions at log-uniform distances in [1.5, 9] * U, looking at the rig centre. These train the model and cover the gate distances with margin, so the model does not extrapolate. They are never gate views.

Seeds: 1337, 2024, 7 (the gate's seeds, as idea 95's networks). Light count 1024 per mesh (config), scene seed 20261106 offset per mesh. Gate views are idea 89's held-out cap views only.

### 3.3 Slicing family and the baseline

- Slice edges for a view with depth range [near, far] and K slices (config 16): `z_k = near * (far / near) ** ((k / K) ** gamma)`, k = 0..K. gamma = 1 is the usual logarithmic slicing (the baseline, a standard engine technique; `gamma` is the only free parameter).
- near, far per view: near = max(0.05 * U, min over lights of (depth - radius)), far = max over lights of (depth + radius), depth along the view direction (target minus camera). Both come from the view and the light set only, so every arm sees the same range.
- Baseline real work: every gate view must have at least 16 lights in view under the logarithmic slices (config `min_lights_in_view`), checked in the plan stage before any timing.

### 3.4 Labels, the constant and the model (pure, `scripts/clustered_depth_slices_core.py`)

- Cluster grid: K slices x T tiles (config 16 x 9 x 16 = 16 x 144 clusters); a light occupies the slices its depth interval [depth - r, depth + r] overlaps and the tiles its projected box overlaps. A light behind the camera or off the screen is skipped (it costs and counts nothing); a partly visible light is clipped to the screen. `light_tests(edges, lights_view, ...) -> {tests, empty, overfull, occupied}`: tests = sum over lights of (slices overlapped) x (tiles overlapped), which equals the cluster memberships; empty = clusters with no light; overfull = clusters with more than `cluster_capacity` lights (config 8, so that the clumps can overfill); occupied = clusters with at least one light. Lights per occupied cluster = tests / occupied, reported.
- Slice range per light by binary search: slice k overlaps when edges[k] <= z + r and edges[k + 1] >= z - r; the first slice is lower_bound(z - r) - 1 and the last is upper_bound(z + r) - 1, both clipped to [0, K - 1] (`slice_range`).
- The cost of one slicing of one view (`light_cost`): cost = tests + kappa * S, where tests = the light tests (cluster memberships, weight 1 each), and S = sum over slices k of share_k * M_k, M_k = the memberships of slice k, share_k = the slice's share of the surface band [d0 - U, d0 + U] (d0 = depth of the rig centre along the view; the mesh is assumed to lie within one unit radius of the rig). Each tile holds the same pixels, so a cluster's shading work is its lights times the pixels of its slice; a coarse slice holding many lights over the surface costs more. kappa = pixels per tile / binning_to_shading_ratio = (1024/16) x (1024/9) / 64 = 113.8 (config `binning_to_shading_ratio` 64: one binning test weighs as much as 64 pixel-light shading tests). These weights are assumptions, stated here; the check in section 2 used them.
- Grid costs per training view: the cost on each of the 25 grid gammas (0.25 to 4, log-spaced, 1 included).
- Label per training view: the grid gamma with the least cost (ties to the lower gamma).
- Constant arm (the gate's comparison): per mesh, the grid gamma with the least cost summed over every training view of every seed. It uses training data only. Gamma 1 is reported only.
- Features per camera (5 floats): unit(camera - rig) (3), log(|camera - rig| / U), 1.0 bias.
- Model: ridge regression of log(gamma) on the features, closed form, lambda 1.0 (config). This is the "small model"; no deep net, no torch.
- Prediction: gamma = clip(exp(w . x), 0.25, 4), per gate view.
- Degenerate-network guard (`degenerate_gammas`): the learned gammas on the gate views end the run BLOCKED when every value sits at a grid end, or when the standard deviation of log gamma is below 0.1. The guard runs in the plan stage, per mesh and seed, before any timing.
- Changed-nothing guard: after timing, a learned arm whose light tests, empty and overfull counts equal the baseline's on every gate view ends the run BLOCKED. Checked per mesh and seed in the score stage.

### 3.5 The tool (`nosp_x107_clustered_depth_slices`, C++, a standalone project)

- Two parts so that only what differs between the arms is timed. `PrepareView` (per view, outside the timer): drops the lights behind the camera or off the screen, and keeps for each other light its depth interval and its tile range. `Binner::Run` (timed, per arm): the slice edges for (near, far, gamma), then per light a binary search of its slice range and the counter increments; it returns the test count. `Binner::Summarise` (after the timer of each pair, untimed): empty, overfull, occupied and tests from the counters. Zero allocation in the timed loop.
- No `<GL/gl.h>` and no `windows.h`: `glGetString` is declared by hand, as idea 97 does. Plan fields are `zNear` and `zFar` (the macros of `windows.h` would clash with `near` and `far`).
- CLI:
  ```
  nosp_x107_clustered_depth_slices --self-check
  nosp_x107_clustered_depth_slices --poses CSV --lights CSV --plan CSV --view-rows FILE --out PREFIX
      --slices 16 --tiles-x 16 --tiles-y 9 --capacity 8 --width 1024 --height 1024
      --warmup W --repeats R --picks N --order-seed S [--no-discrete] [--allow-battery]
  ```
- Inputs: `--poses` as idea 95's poses.csv; `--lights` CSV columns `x,y,z,r`; `--plan` CSV columns `view,arm,gamma,near,far`. Arms: `base` (gamma 1, reported only), `const` (the best constant gamma, the gate's comparison), `const_b` (the constant again, the A/A control), `learned_seedS`. `--view-rows` one pose index per line.
- Rounds (idea 80's rule): each round is one shuffled order of the (view, arm) pairs from one `std::mt19937` seeded by `--order-seed`, drawn one pair at a time from the pairs whose arm differs from the arm before it, across round boundaries and through the warm-up. A dead end redraws the round. The order is drawn before each round's timer starts. Warm-up rounds are discarded. Each sample is N = `--picks` consecutive binnings divided by N (steady_clock).
- Renderer: a hidden raylib window, `GL_RENDERER` in the header. Power: `nosp::tools::AcLineStatus()`; exit 3 on battery without `--allow-battery`. Exit codes 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power.
- Output `PREFIX_pick.csv`: `#` header lines (renderer, vendor, warmup, repeats, picks, order_seed, order = `idea80_no_adjacent_same_arm`, slices, tiles_x, tiles_y, capacity, lights, power, no_discrete, discrete_exports_compiled, adjacent_same_arm), then columns `view,arm,light_tests,empty_clusters,overfull_clusters,occupied_clusters,active_lights,median_ns,min_ns` (active_lights = lights on the screen in front of the camera). `median_ns` and `min_ns` are per binning. The flow requires `adjacent_same_arm` = 0.

### 3.6 The flow (`scripts/run_flow.py`)

Stages: `source` (pins of idea 96's run, read), `tool` (pin, `--self-check`), `data` (per mesh and seed: `split_lights`, `split_train_views`, the 25 grid costs and the cheapest-gamma label per training view; CSV header `cost_<gamma to 4 decimals>`), `train` (ridge fit per mesh and seed into `models.json`; the constant's gamma per mesh from the summed costs), `plan` (per gate view and arm: near, far, gamma; the lights-in-view and degenerate-network guards), `time` (the tool per mesh; header, order rule and rows checked), `score` (the changed-nothing guard against the constant; per tier: the A/A control of the constant, the learned pooled worst-seed median against the constant with its joint CI; gamma 1, the overfull and occupied counts reported), `summary` (the gate by `GateSpec` with the metric names `median_ratio_vs_const` and `ci_upper_vs_const`, one row per tier, and `gate_summary.md`).

Config `configs/clustered_depth_slices.json`: the settings of 3.2 to 3.5, the seeds, `tool` path, `tool_sha256` empty, pins empty.

Pure tests (`tests/test_clustered_depth_slices.py`): the gate text in this plan, the GateSpec consistency, `slice_edges` on hand values, `light_tests` on a hand case, `lights_in_view`, `label_gamma` and `grid_tests` shapes, `constant_gamma`, the degenerate rules, the ridge fit recovering a known line, the training shells, and the stage list. No binary is run.

### 3.7 Cost estimate (full run)

- Labels: 9 meshes x 3 seeds x 512 training views x 25 grid costs, each on 1024 lights, about 10 minutes on the CPU (the oracle check in section 2 ran 4 meshes, one seed, in 77 seconds).
- Timing: 9 meshes x 108 gate views x 6 arms x 25 rounds x 512 binnings, about 75 million binnings; with about 1024 lights (about 600 on the screen) and a binary search per light, about 20 to 40 microseconds each, so about 30 to 60 minutes; under the 6-hour limit even at three times that.
- GPU memory: none (the timed unit is CPU; the hidden window is the only GPU use). Resident memory is well under 6 GB.

## 4. Work split

Redesign by one worker in `playground/107_clustered_depth_slices/` and this plan (no build, no run, no training, no git state change):

| Worker | Files (only these) |
|---|---|
| A: C++ tool | `cpp/src/nosp_x107_clustered_depth_slices.cpp`, `cpp/src/x107_binning.hpp`, `cpp/src/x107_binning.cpp`, `cpp/CMakeLists.txt` (unchanged) |
| B: Python | `scripts/clustered_depth_slices_core.py`, `scripts/run_flow.py`, `configs/clustered_depth_slices.json`, `tests/test_clustered_depth_slices.py`, `README.md` |

## 5. Limits

- The timed cost is the CPU binning only (the edges, the counter fill, and per light the binary search and the counter writes). The view transform, the off-screen test and the empty, overfull and occupied counts are outside the timer, and the shading pass that reads the clusters is not timed, so the gate cannot show a frame-time gain; it shows a list-build gain.
- Lights are synthetic (seeded). The meshes carry none, so the result says nothing about a real scene's light layout until real lights are used.
- Moving lights or moving objects are not modelled. A moved light needs a new plan and a new model.
- The model reads the camera only and is trained on synthetic views around the rig; the held-out views are idea 89's, so the training and gate views do not overlap. The training views look up the rig with the up vector (0, 1, 0), the gate views with their own up; a roll about the view axis changes tile counts slightly and is reported as part of the light tests.
- Light tests use a screen-tile grid with a bounding-box overlap; the tool and the Python count agree in definition, not necessarily to the last boundary light (reported).
- The gamma family can only move the slices along one curve; a learned arm may match the baseline on some tiers and lose on others. The verdict is whatever the run says.

## 6. Execution log

2026-11-13: planned by the main session (pick 2 of the pick list). Implementation only; gate proposed, not confirmed by the owner. Nothing built, run or trained.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 107 is written as files only. Nothing was built, run, trained or tested.
> 
> Files:
> - `C:\Users\Gica\Github_Clones\NOSP-\.ignore\implementation\plan_clustered_depth_slices.md`
> - `C:\Users\Gica\Github_Clones\NOSP-\playground\107_clustered_depth_slices\` (scripts, configs, tests, cpp/src, cpp/CMakeLists.txt, cpp/build_tool.bat, run_all.bat, README.md)
> 
> Gate (PROPOSED, owner must confirm): per size tier, worst of 3 seeds, pooled median of learned-slice binning time over the gamma-1 logarithmic baseline < 1 with joint CI upper < 1, plus a pooled A/A control (half-width ≤ 0.5 %, ratio within 0.25 % of 1).
> 
> TODOs (marked in the README):
> - Pins are empty: `tool_sha256`, idea 96's `state_sha256`, and the flow's pins.
> - Poses and view-row formats are assumed from idea 95 and idea 92; confirm on a real run.
> - The tool's round order is a shuffle with a no-repeat check, not idea 80's exact rule.
> - Light tests at exact boundaries may differ by float precision (reported only).

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Idea 107 audit (read-only)**
> 
> **S0 — scale mismatch makes labels and the gate meaningless.** `configs/clustered_depth_slices.json:15` sets `unit_radius: 1.0` in absolute units, but idea 96's meshes put the far shells at ~6.8/13.6/27.2 units from the rig (`_output/96_.../quick/state.json:137-141`). So the 128 lights sit in a 1-unit ball, gate cameras are 7-27 units away (depth range far/near ≈ 1.08-1.4, every gamma gives near-identical slices), while `split_train_views` (`core.py:85`) puts training cameras at 1-3 units, inside or beside the ball — a different regime from every gate view, and `log(dist)` is extrapolated far outside the training range. Fix: `unit_radius` per mesh = `info["distances"][0] / 2` (or the merged mesh's bounding radius), train on shells covering 2-8 × that radius, lights in the ball of that radius.
> 
> **S0 — no degenerate-arm guard, no constant-gamma control.** `plan_stage` (`run_flow.py:259-263`) writes whatever the ridge predicts; with a near-constant fit the "learned" arm is a fixed gamma ≠ 1 and a PASS says nothing about reading the camera. Add: (a) INCOMPLETE when a mesh/seed's predicted gammas have std < 0.01 across gate views or all sit at a clip bound; (b) a reported `const` arm = argmin over the grid of summed training-view tests (training data only), and the summary must state learned vs const.
> 
> **S1 — tool cannot compile.** `nosp_x107_clustered_depth_slices.cpp:29` includes `<GL/gl.h>` without `<windows.h>`; on MSVC `WINGDIAPI`/`APIENTRY` are undefined. Idea 97 avoids this by declaring `glGetString` itself (`97/cpp/src/x97_gl_timer.cpp:12-15`). If instead `windows.h` is added, its `near`/`far` macros break `PlanRow::near/far` (`:72-73`), `Binner::Run` params (`x107_binning.hpp:55`, `.cpp:52`). Fix: copy idea 97's extern declaration, and rename to `zNear`/`zFar` anyway.
> 
> **S2 — weak sensitivity of the timed unit.** Per binning, the gamma-independent work (17 `pow`, 128 transforms, fill + scan of 2304 counters, `x107_binning.cpp:55-74,106`) is several times the gamma-dependent increments, so a 10 % drop in tests yields ~2-3 % time. Not infeasible (A/A tolerance 0.25 %), but report `tests` ratio next to the gate row (done) and consider timing only the per-light loop.
> 
> **S2 — order rule.** `RoundOrder` (`:268`) only forbids the first pair repeating the previous last; not idea 80's rule. README admits it. Document or implement the rule.
> 
> **S2 — metric names.** Rows use `median_ratio_vs_full`/`ci_upper_vs_full` (`core.py:51`, `run_flow.py:421`) but there is no "full" arm; `ctx.metrics` use `_vs_base` (`:389`). Rename to `_vs_base` in both.
> 
> **S3** — `test_stage_list_in_order` only checks text positions, not `STAGES`. `train_stage` records an absolute path in `models` (`:234`); use `relative_to(ctx.root)` like the others. The gate says "shells 2, 4 and 8" while idea 95's `far_shell_indices` are `[3,4,5]` (inherited wording). `tool_sha256`, `state_sha256`, and pins are empty (expected before build).
> 
> Confirmed OK: pooled_core signatures, `K.split_bootstrap_draws`, `BAR.CI_*`, `write_rows`, `fc.run(ok_codes=)`, idea 96 state keys (`merged`, `meshes`, `order`, `direction_ids`, `hole_shares`), poses.csv format, header keys `renderer`/`picks`/`order_seed`, plan row count check, Python/C++ formulas, zero allocation in the timed loop, no held-out leakage, cost (labels ~1 min, timing ~20 min, GPU memory negligible), gate text verbatim and GateSpec consistent, quick mode uses its own seed.
> 
> **NEEDS REDESIGN** — the unit_radius/shell geometry makes the labels noise and the training regime disjoint from the gate views; the fix is a parameter change plus a constant-gamma control, not a new idea.

2026-11-13: fixes after the pre-run audit (worker), round 51 redesign:
- Scale: unit radius per mesh = half the nearest far shell; lights in that ball; training shells 1.5 to 9 unit radii (S0 scale).
- Guards: degenerate-network guard in the plan stage (same value across views, or grid end) and changed-nothing guard in the score stage; lights-in-view guard for the baseline (S0 guard, owner item 3).
- Constant arm `const` (argmin of summed training tests per mesh), reported beside the learned arm (S0 control).
- Tool: `PrepareView` outside the timer, `Run` timed; `<GL/gl.h>` replaced by a hand declaration; `zNear`/`zFar` (S1); idea 80's order rule with `adjacent_same_arm` counted and required 0 (S2 order rule).
- Metric names `_vs_base` in the flow, core and gate (S2 names); `train` records a relative path (S3); gate wording of the shells replaced by unit-radius multiples (S3).
- Gate REDESIGNED (section 2), tagged [ambigious] [need revision]; the owner reads it before any run.
- Cost estimate: labels a few minutes, timing about 15 minutes, no GPU memory (section 3.7).

2026-11-13: second re-audit (coordinator, NEEDS REDESIGN), fixes by worker (code only, nothing built or run):
- S0 learned arm could only tie the constant: lights are now anisotropic clusters on one side of the rig (`split_lights`, 6 seeded clumps, 1024 lights per mesh); the best gamma depends on view direction.
- S0 grid censored at 0.5 / 2.0: the grid is 0.25 to 4 (25 log-spaced values); the degenerate spread threshold is 0.1; the gate text and the plan say so.
- S0 PASS must be earned: the summary and the gate note mark a PASS "unearned" when any tier's learned-vs-constant CI upper end is 1 or more (gate REDESIGNED again, tagged [ambigious] [need revision]).
- S1 timed unit hid the effect: each light's slice range is found by binary search, the fixed counter scan moved out of the timer (`Summarise`, untimed), 1024 lights, capacity 8 so overfull can happen.
- S2 off-screen lights no longer clamp into the border tile: skipped in `PrepareView` (tool) and `_screen` (core); lights behind the camera are skipped too (the old test counted them as whole-screen).
- S2 lights per occupied cluster reported beside the tests (tool columns `occupied_clusters`, `active_lights`; flow table).
- Tests updated: grid 25 values, threshold 0.1, off-screen and behind-camera skipping, binary search equal to the overlap definition, anisotropic lights. Pure tests: 36 pass (run after the code changes, before this entry).
- Cost estimate revised: labels about 10 minutes, timing 30 to 60 minutes, no GPU memory.

2026-11-13: third re-audit (coordinator, NEEDS REDESIGN), fixes by worker (code only, nothing built or run):
- S0 slices collapsed (label = fewest memberships rewarded gamma 4): the label and the constant minimise a cost = light tests + kappa x shading proxy (section 3.4; kappa = 113.8, binning_to_shading_ratio 64). Check in the pure core on the quick pair and T100k_1, T250k_2, T500k_3 (one model seed): the oracle gamma is interior on 101 of 108 quick views and 108 of 108 on each full mesh, takes 7 to 12 distinct values per mesh, and the constant is 0.63 everywhere; the constant's cost is 1.008 to 1.054 times the summed oracle cost (section 2).
- The gate is now learned against the best constant (`median_ratio_vs_const`, `ci_upper_vs_const`); the A/A control is the constant timed twice; gamma 1 is reported only. The earlier "unearned" note is removed: the gate now is that comparison.
- S2 `cost_<gamma:.4f>` header (no ambiguous one-decimal names); S3 stale texts (16 test counts, 128 lights, 0.5 to 2.0 grid, capacity 32) replaced in the plan, config, flow and README.
- Tests updated (coarse slices cost more, with a hand case of 16 vs 12; slice shares; surface band; grid costs; gate text). 39 pure tests pass.
- Cost estimate unchanged in order of magnitude: labels about 10 minutes, timing 30 to 60 minutes, no GPU memory.

2026-11-13: **BLOCKED** (owner round 51). BLOCKED 2026-11-13 before any run (owner, multiple choice, after three read-only audits: stop redesigning). First audit: isotropic lights made the best slicing view-independent, so the network could only tie a constant. Second: the light-tests label rewarded collapsing every light into one slice (gamma 4 at the grid end on all 9 meshes). Third: the label cost is 89 % an untimed shading proxy, while the tool times only the light tests, so the learned arm pays timed tests for untimed savings (timed headroom about 0 %) and the fastest fixed gamma in time is the degenerate collapse. The light-binning timer cannot show what the network is good at.
