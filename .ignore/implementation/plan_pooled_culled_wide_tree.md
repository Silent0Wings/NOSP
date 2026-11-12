# Plan: idea 91's BVH8_CPU question, decided by one pooled statistic (idea 94)

**Plan Status:** DONE 2026-11-12: PASS (pooled median 0.9935, CI upper 0.9948).

**Source:** owner round 44 (the goal of 2026-11-12). Backlog: `pooled-culled-wide-tree`. Folder: `playground/94_pooled_culled_wide_tree/`.

## 1. Why

Idea 91 traced idea 89's network kept meshes with tinybvh's BVH8_CPU against one BVH8_CPU over the full mesh and ended BLOCKED three times: with 35 separate per-mesh A/A controls, two to four fail by chance in every run, on different meshes each time. This idea asks the same question once over all 35 meshes, with one pooled A/A control, as idea 93 does for the GPU.

## 2. Gate (declared before any code or run)

Declared by the owner on 2026-11-12 (round 44, in the goal), before any code or run of this idea.

for the median over idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median traversal time of a tinybvh BVH8_CPU over idea 89's network-arm kept triangles of each view's entry / that of a BVH8_CPU over the full mesh, the median over the meshes < 1, and the upper end of its 95 % whole-direction bootstrap CI (10000 resamples, seed 20261109), resampled jointly across the meshes, < 1, with every arm traced from its own tree object and two arms of one tree never timed back to back. A pooled A/A control (the median over the meshes of full8_b / full8, the same statistic) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, or if fewer than 35 meshes are timed, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: `every` `run` (one aggregate row), 1 unit expected, `model_scored=True`. Row criteria: `median_ratio_vs_full8 < 1`, `ci_upper_vs_full8 < 1`. Each mesh's own figures and idea 89's hole shares are reported, never gated.

[ambigious] [need revision] (round 44 item 5) The worst seed is taken per mesh before the median; the 36 shared cap direction ids are resampled jointly, as idea 93.

Caveat: idea 91's reported median (0.991-0.993) was seen before this gate. This is a confirmation on fresh timing, not a blind test.

## 3. Recipe (fixed before any run)

Idea 91's recipe, tool and inputs, unchanged except:
- **Order seed 20261124** (idea 91: 20261121).
- **No build:** idea 91's tool (`build-variants/x91/bin/nosp_x91_culled_wide_timer.exe`) is called by path at idea 91's recorded pin; this flow checks the pin and runs `--self-check` only.
- **Scoring:** idea 93's `pooled_core.py`, loaded by path and pinned: `direction_sums`, `pooled_median_ci`, `pooled_control`. Per mesh m and seed s, `r[m,s] = sum(net8_seed<s>) / sum(full8)` over the far cap views; `w[m] = max_s r[m,s]`; the statistic is `median_m w[m]`, its CI from idea 56's `split_bootstrap_draws(36, 10000, 20261109)` shared by every mesh. The A/A is `full8_b / full8` the same way.
- Rays 64 x 64, 20 warm-up and 50 timed rounds, 3 seeds, one thread, AC power, through `playground\run_measured.bat`; round 33's correctness check of full8 stays (idea 91's time stage).

Quick mode: idea 89's cheapest gated mesh, one seed, 5 timed rounds, never a verdict.

## 4. Reported, not gated

Per mesh: worst-seed net8 / full8 with its CI, the A/A ratio and half-width, back8 / full8, idea 89's worst-seed hole share. Pooled: back8 / full8 and net8 / back8 medians with CIs; the median without the meshes over idea 89's 10 % hole limit.

## 5. Interfaces (frozen)

- `scripts/wide_pooled_core.py`: `GATE`, `DECLARED`, `GATE_SPEC`, `UNITS_EXPECTED`, `POOLED_UNIT`; no other rule (the statistic is idea 93's).
- `scripts/run_flow.py`: loads idea 91's `run_flow.py` and idea 93's `pooled_core.py` by path (both pinned), points idea 91's `CFG` at `configs/pooled_wide.json`, reuses idea 91's `pins`, `inputs` and `time` stages, and adds `tool` (pin and self-check, no build), `check` (one shared direction set), `score` and `summary`.
- `configs/pooled_wide.json`: idea 91's `culled.json` with `order_seed` 20261124 and idea 91's flow, core and config plus idea 93's core pinned.

## 6. Limits

As idea 91: one laptop, one thread, AVX2; the kept meshes are built per ball offline. A pooled median says the typical mesh gains, not every mesh.

## 7. Execution log

2026-11-12, full run: **PASS**. The GPU-aware watcher reported QUIET after 181 s; `run_measured.bat`: VALID (AC, Performance plan, foreign load 2.6 %). All 35 meshes timed, about 6 minutes. Gated: the median over the meshes of each mesh's worst-seed net8 / full8 ratio 0.9935, CI 0.9922-0.9948. Pooled A/A 1.0000, half-width 0.033 %. Reported: back8 / full8 0.996; net8 / back8 0.997; without the 4 hole meshes 0.9935. Per mesh (never gated): below 1 on 29 of 35, from 0.970 to 1.008. Reading: over tinybvh's 8-wide tree, the network kept mesh traces about 0.65 % faster than the full mesh for the typical mesh, and about 0.3 % faster than the exact back-face kept mesh: real, but small. Nothing graduates without the owner.

2026-11-12, quick run: every stage ran on high_depth_complexity (one seed, 5 rounds), net8 / full8 0.974; never a verdict.

2026-11-12: written by the main session (under 300 lines; idea 91's flow and idea 93's pooled_core called by path). An independent read-only audit found no S0 and no S1; fixed two S2: the check stage now requires the plan's 36 shared cap directions, and the score stage re-checks 35 scored meshes in full mode. Tests are run only when no timed run is active.

2026-11-12: gate declared by the owner (round 44).
