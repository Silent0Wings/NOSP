# Plan: learned depth slicing of the camera-aligned light clusters (idea 107)

**Plan Status:** PLANNED 2026-11-13. Implementation only; the gate in section 2 is PROPOSED and must be confirmed by the owner before any run. Backlog: `clustered-depth-slices` (to be added as a speculative entry). Folder: `playground/107_clustered_depth_slices/`.

**Source:** the main session's pick list of 2026-11-13 (`.ignore/ideas_spatial_x_picks_2026-11-13.md`, pick 2: "learned depth slicing for clustered shading", optimised for empty or overfull light clusters). Owner line: "a tree built once over the mesh plus data from many views trains a small model that cuts X".

## 1. Why

Clustered shading cuts the view frustum into tiles on screen and slices in depth, and lists the lights that touch each cluster. The depth slices are normally fixed by a formula: the usual technique is exponential (logarithmic) slicing, with z_k = near * (far / near)^(k / K). Where the scene's lights sit at depths the formula does not match, many clusters are empty (wasted list builds) and some are overfull (every light in them is tested in the shading pass). A small model that reads the camera position picks the slicing per view, so the slices follow where the lights are. The cost measured is the CPU time of the per-view binning, plus the light tests it implies; both are reported.

## 2. Gate (PROPOSED; one sentence in the style of the reference gates; the owner must confirm it before any run)

Proposed by the main session on 2026-11-13, not yet declared by the owner. Until the owner confirms it, no run is made.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the clustered binning with the learned depth slices / the same pooled sum with the fixed logarithmic slices (gamma 1) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the logarithmic binning timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness are reported only, and so are the light tests, the empty clusters and the overfull clusters.

## 3. Design (frozen interfaces for the workers)

### 3.1 Shared basis (frozen)

- Idea 96's 9 merged meshes (T100k, T250k, T500k), their poses (`poses.csv` of idea 95, columns `index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,...`) and the held-out views of idea 96 (`cap_far_rows`, `direction_id`, `rig_centre`), loaded through idea 96's flow by path, as idea 97 does. Nothing of idea 96 is re-run.
- The renderer check and the timing recipe of idea 92 (warm-up, repeats, the order rule, the header with renderer, AC power check through `src/tools/PowerStatusWin.cpp`), reused by path.
- Idea 93's `pooled_core` (per-tier pooled median and joint CI, pooled A/A control) and idea 56's bootstrap draws, reused by path.

### 3.2 Synthetic scene content (rule 9: seeded, in functions named `split_*`)

The meshes carry no lights, so each mesh gets a deterministic light set:

- `split_lights(seed, rig_centre, count, unit_radius) -> (count, 4)`: positions uniform in the ball of radius `unit_radius` around the rig centre, radii uniform in [0.02, 0.08] * unit_radius. `numpy.random.default_rng(seed)` inside this function only.
- `split_train_views(seed, rig_centre, count, unit_radius) -> (count, 6)`: synthetic training cameras (position, target at the rig centre), positions uniform on shells of radius 1.0 to 3.0 * unit_radius. These train the model; they are never the gate views.

Seeds: 1337, 2024, 7 (the gate's seeds, as idea 95's networks). Light count 128 per mesh (config). Gate views are idea 89's held-out cap views only.

### 3.3 Slicing family and the baseline

- Slice edges for a view with depth range [near, far] and K slices (config 16): `z_k = near * (far / near) ** ((k / K) ** gamma)`, k = 0..K. gamma = 1 is the usual logarithmic slicing (the baseline, a standard engine technique; `gamma` is the only free parameter).
- near, far per view: near = max(0.05 * unit_radius, min over lights of (depth - radius)), far = max over lights of (depth + radius), where depth is along the view direction (target minus camera). Both are computed from the view and the light set only, so the baseline and the learned arm see the same range.

### 3.4 Labels and the model (pure, `scripts/clustered_depth_slices_core.py`)

- Cluster grid: K slices x T tiles (config 16 x 9 x 16 = 16 x 144 clusters); a light occupies the slices its depth interval [depth - r, depth + r] overlaps and the tiles its projected disc's bounding box overlaps. `light_tests(edges, lights_view, ...) -> (tests, empty, overfull)`: tests = sum over lights of (slices overlapped) x (tiles overlapped); empty = clusters with no light; overfull = clusters with more than `cluster_capacity` lights (config 32).
- Label per training view: `label_gamma` = the gamma of the grid (0.5 to 2.0 in steps of 0.1, 16 values) with the fewest light tests (ties to the lower gamma, `np.argmin`).
- Features per camera (5 floats): unit(camera - rig) (3), log(|camera - rig| / unit_radius), 1.0 bias.
- Model: ridge regression of log(gamma) on the features, closed form, lambda 1.0 (config). This is the "small model"; no deep net, no torch.
- Prediction: gamma = clip(exp(w . x), 0.5, 2.0), per gate view. Written to the plan CSV.

### 3.5 The tool (`nosp_x107_clustered_depth_slices`, C++, a standalone project)

- Timed unit: per view and arm, the binning on the CPU, single thread: transform the lights to view space (from the pose), compute each light's depth and tile range, count the slices and tiles per light into a pre-allocated cluster counter array, sum the tests and count empty and overfull clusters. Zero allocation in the timed loop (the counter array and the light buffers are reserved at start). A volatile sink keeps the work.
- CLI:
  ```
  nosp_x107_clustered_depth_slices --self-check
  nosp_x107_clustered_depth_slices --poses CSV --lights CSV --plan CSV --view-rows FILE --out PREFIX
      --slices 16 --tiles-x 16 --tiles-y 9 --capacity 32 --width 1024 --height 1024
      --warmup W --repeats R --picks N --order-seed S [--no-discrete] [--allow-battery]
  ```
- Inputs: `--poses` as idea 95's poses.csv; `--lights` CSV columns `x,y,z,r`; `--plan` CSV columns `view,arm,gamma,near,far` (the flow writes one row per gate view and arm: arms `base` (gamma 1), `base_b` (gamma 1, the A/A control), `learned_seedS`); `--view-rows` one pose index per line (idea 92's form).
- Rounds: each round times every (view, arm) pair once, in a shuffled order drawn from one `std::mt19937` seeded by `--order-seed`, redrawn until no pair is timed twice in a row across rounds. Warm-up rounds are discarded. Each sample is N = `--picks` consecutive binnings divided by N (steady_clock).
- Renderer: a hidden raylib window, `glGetString(GL_RENDERER)` in the header. Power: `nosp::tools::AcLineStatus()`; exit 3 on battery without `--allow-battery`. Exit codes 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power.
- Output `PREFIX_pick.csv`: `#` header lines (renderer, vendor, warmup, repeats, picks, order_seed, slices, tiles, capacity, power), then columns `view,arm,light_tests,empty_clusters,overfull_clusters,median_ns,min_ns`. `median_ns` and `min_ns` are per binning.

### 3.6 The flow (`scripts/run_flow.py`)

Stages: `source` (pins of idea 96's run, read), `tool` (pin, `--self-check`), `data` (per mesh and seed: `split_lights`, `split_train_views`, `label_gamma` on the training views), `train` (ridge fit per mesh and seed, written to `models.json`), `plan` (per gate view and arm: near, far, gamma; written as the tool's plan CSV), `time` (the tool per mesh, header and rows checked; the tool's `light_tests` compared with the Python count, reported, not gated), `score` (per tier: `pooled_core` on per-direction sums of the binning ns; A/A control; joint CI), `summary` (the gate by `GateSpec`, one row per tier, and `gate_summary.md`).

Config `configs/clustered_depth_slices.json`: the settings of 3.2 to 3.5, the seeds, `tool` path, `tool_sha256` empty, pins empty.

Pure tests (`tests/test_clustered_depth_slices.py`): the gate text in this plan, the GateSpec consistency, `slice_edges` on hand values (gamma 1 gives the logarithmic edges), `light_tests` on a hand case (one light, known slices and tiles), `label_gamma` on a constructed case, the ridge fit recovering a known line, and the stage list. No binary is run.

## 4. Work split

Pure implementation in `playground/107_clustered_depth_slices/` (no worker builds, runs, trains, tests or uses git):

| Worker | Files (only these) |
|---|---|
| A: C++ tool | `cpp/src/nosp_x107_clustered_depth_slices.cpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/clustered_depth_slices_core.py`, `scripts/run_flow.py`, `configs/clustered_depth_slices.json`, `tests/test_clustered_depth_slices.py`, `run_all.bat`, `README.md` |

## 5. Limits

- The timed cost is the CPU binning only. The shading pass that reads the clusters is not timed, so the gate cannot show a frame-time gain; it shows a list-build gain.
- Lights are synthetic (seeded). The meshes carry none, so the result says nothing about a real scene's light layout until real lights are used.
- Moving lights or moving objects are not modelled. A moved light needs a new plan and a new model.
- The model reads the camera only and is trained on synthetic views around the rig; the held-out views are idea 89's, so the training and gate views do not overlap.
- Light tests use a screen-tile grid with a bounding-box overlap; the tool and the Python count agree in definition, not necessarily to the last boundary light (reported).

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
