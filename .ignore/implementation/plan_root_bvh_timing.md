# Plan: time idea 75's root split over bvh-index (idea 77)

**Plan Status:** BLOCKED 2026-11-09: the machine was not quiet; no run was made.

**Source:** the owner's goal of 2026-11-09, owner rounds 16 and 17, audit [F-15]. Backlog: `time-root-bvh-idea`, `run-proxy-vs-time`, `run-per-frame-budget`. Folder: `playground/77_root_bvh_timing/`.

## 1. Why

Idea 75 passed 9/9 on counted cost. A counted gain is a proxy: idea 58 found the classifier's counted gain vanished in time. This idea times real traversal of the same trees.

## 2. Gate (declared before any code or run)

for every mesh (bunny, dragon_res4, dragon_res3, crytek_sponza), on the held-out unseen directions (cap_holdout): pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the same two conditions against plain bvh-index. An A/A control of the same tree against itself must have a CI half-width of at most 0.5 %; if it does not, the machine was too noisy and the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: every `mesh`, 4 units, `model_scored=False`. Row criteria: `ratio_vs_sah < 1`, `ci_upper_vs_sah < 1`, `ratio_vs_plain < 1`, `ci_upper_vs_plain < 1`. The A/A check runs before the gate and raises `Incomplete`.

## 3. Recipe (fixed before any run)

| Item | Value |
|---|---|
| Views | the 216 cap views per mesh, from `bar_core.load_mesh(mesh).cap_rows`, 64 x 64 rays, jitter 0 |
| Picks | recomputed from `playground/_output/75_root_split_bvh_index/full/02_measure/<mesh>/joined.npz`: `priced = np.where(isfinite(joined), joined, plain[:, None])`, then `knn_core.tune` and `fit_predict`, as idea 75's `gated_picks`. The recomputed gated ratio must equal `03_score/scores.json` within 1e-9, else `StepFailed`. A rejected pick is timed as plain bvh-index |
| Arms per view | `sah` (default SAH, `BuildCountedSahTree` with bucket 4, depth 48, bins 16, Ct 1.0, Ci 1.2), `sah_b` (the same tree object traced again, the A/A control), `plain` (`BuildCountedBvhIndex`, bucket 4), `pick` (idea 75's joined tree for that view's plane) |
| Kernel | one uncounted kernel for every arm: `TraverseCountedTree<false>` over the view's whole ray grid, one thread |
| Schedule | per view: 20 warm-up rounds over all arms, then 50 timed rounds of one pass per arm, the arm order rotating each round. The statistic per view and arm is the median of the 50 passes in nanoseconds |
| Parity | a counted pass of each arm on each view must equal the recorded cost: `sah` the dataset's `sahCost`, `plain` idea 72's bvh-index column, `pick` the entry of idea 75's `joined` matrix. A mismatch beyond float32 rounding is `StepFailed` |
| CI | idea 56's `split_bootstrap_draws` and `ratio_ci`, whole directions, 10000 resamples, seed 20261109, level 0.95 |
| Power and load | the tool exits 3 off AC power. The main session checks load before the run |

## 4. Reported, not gated

Per mesh: paired per-view delta of counted cost against delta of time (`pick` minus `sah`), with Pearson correlation and slope (audit [F-15]); `knn_core.fit_predict` time per view, in Python; bytes of all usable trees and of the distinct picked trees; median build time of a joined tree over five planes; break-even rays, `build time / (sah ns per ray - pick ns per ray)`; ratio of `pick` to `plain`; the A/A ratio and half-width.

## 5. Tool

`cpp/`, standalone CMake, into `build-variants/x77`, linking `build/nosp_core.lib` as `playground/72_baseline_panel/cpp/` does. It carries its own copy of the join from `playground/75_root_split_bvh_index/cpp/src/nosp_x75_root_bvh.cpp` (C++ cannot be called) and the local near-first hint copy. Args: `--poses CSV --arms CSV --out CSV [--mesh OBJ] --rays M --bucket N --bins N --ct X --ci X --warmup W --repeats R [--allow-battery]`. Never added to the root `CMakeLists.txt`; never writes to `build/bin`. Exit codes 0 ok, 1 write failure, 2 usage or input, 3 not on AC power.

Quick mode: bunny only, repeats 5, never a verdict.

## 6. Limits

Traversal only: no shading or GPU. A per-view pick assumes the trees are prebuilt. Timing is single-threaded on this laptop. Editor processes may be running. [ambigious] [need revision]

## 7. Execution log

BLOCKED 2026-11-09: the machine was not quiet. First check (10:26 local): InkKitab `test_versioning_bench.exe`, ShapeSense `pytest` and `importlinter`, and MSBuild processes were running. Second check (14:31 local, after idea 78's run): two Python jobs at about 1 core each, six MSBuild processes and OneDrive sync, 3.38 of 16 logical cores busy. The goal says to record BLOCKED rather than time on a busy machine. The idea is built, audited (PASS), compiles with no warnings, and passes its 47 tests. Neither a quick nor a full run was made, and there is no verdict. To finish: close other heavy programs and run `playground/77_root_bvh_timing/run_all.bat`.
