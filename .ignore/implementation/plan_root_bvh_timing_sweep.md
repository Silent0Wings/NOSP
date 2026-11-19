# Plan: time idea 75 on more meshes and settings (ideas 81 and 82)

**Plan Status:** DONE 2026-11-09: idea 81 PASS 26/26, idea 82 FAIL 17/20.

**Source:** the owner's message of 2026-11-09 asking to use a rare quiet machine for more timed tests and variations. Backlog: `root-bvh-practical`. Folders: `playground/81_root_bvh_time_wider/`, `playground/82_root_bvh_time_robust/`.

## 1. Why

Idea 80 timed idea 75 on four meshes and passed with a clean control. Two questions are open. Does the counted gain carry into time on the other meshes, including the architecture, interior and clutter scenes and the mesh reading 0.119? And does idea 80's result depend on one arm-order seed or on the ray density?

Each idea has its own gate, and neither changes a verdict of another idea.

## 2. Gates (declared before any code or run)

### Idea 81

for every mesh in the pre-listed set of 26 meshes (the meshes of ideas 75 and 78, other than idea 80's four, whose recorded counted pick / default SAH is below 0.98), on the held-out unseen directions (cap_holdout): pooled median traversal time of the per-view pick / pooled median traversal time of the default SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: every `mesh`, 26 units, `model_scored=False`. Row criteria: `ratio_vs_sah < 1`, `ci_upper_vs_sah < 1`. Against plain bvh-index is reported, not gated, because idea 78 already found some meshes tie it on counted cost.

The set is fixed by a recorded counted cost, before any timing, and is listed in `configs/sweep.json`. The meshes at or above 0.98 are left out because they predict no gain to carry over: elongated_diagonal, ellipsoid_cluster, one low-poly mesh and one organic mesh.

### Idea 82

for every configuration in the 20 configurations (bunny, dragon_res4, dragon_res3, crytek_sponza, each under three other arm-order seeds at 64 rays per side and under one seed at 32 and at 128 rays per side), on the held-out unseen directions (cap_holdout): pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the same two conditions against plain bvh-index. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 in every configuration; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: every `configuration`, 20 units, `model_scored=False`. Row criteria as idea 80's four.

## 3. Recipe (fixed before any run)

Idea 80's tool and method: `build-variants/x80/bin/nosp_x80_timer.exe`, called and pinned by sha256; every arm on its own fresh tree copy; two arms of one tree never adjacent; 216 cap views per mesh; 20 warm-up and 50 timed rounds; idea 56's bootstrap (10000 resamples, seed 20261109, level 0.95). Picks are recomputed from the recorded matrices with the kNN lookup, each mesh's recomputed gated ratio must equal the recorded one within 1e-9, else `StepFailed`.

| | Idea 81 | Idea 82 |
|---|---|---|
| Meshes | the 26 listed | idea 80's four |
| Rays per side | 64 | 64, 32, 128 |
| Order seeds | 20261110 | 20261111, 20261112, 20261113 at 64 rays; 20261110 at 32 and 128 |
| Counted parity | yes | yes at 64 rays. At 32 and 128 rays no cost is recorded, so none |

Quick mode: one unit, repeats 5, never a verdict. Picks come from 64-ray data at every ray density in idea 82, because that is what idea 75 would have.

## 4. Reported, not gated

Per unit: pick / plain bvh-index with its CI (idea 81), counted against time, build time, memory, break-even rays, A/A ratio and half-width, and the mesh category (idea 81).

## 5. Code

No new C++. `playground/81_root_bvh_time_wider/scripts/sweep_core.py` holds the stages; idea 82's flow imports it by pinned path. Idea 80's flow and idea 78's flow are imported by path and never edited. Runs are one at a time, on a quiet machine, cheapest mesh first.

## 6. Limits

As idea 80. Traversal only, single thread, one laptop, prebuilt trees. Twenty-six meshes is a small sample of scene types.

## 7. Execution log

Audit 2026-11-09: an independent read-only audit found no blockers and 9 minor issues, all fixed before the full runs. The unit named `run` in idea 82's first gate draft was renamed `configuration` before any run, because the repository's spec check reserves `run` for a single-row gate.

Idea 81: PASS 26/26 (full run 2026-11-09, local time 22:59-23:21, 0.35 of 16 cores busy before the queue). Time of the pick / default SAH is 0.133-0.986, and every CI upper is below 1. The A/A control is clean on every mesh: ratio 0.999-1.002, half-width at most 0.32 %. Median time / default SAH by scene type: architecture 0.840, clutter 0.858, interior 0.932, organic 0.952, thin 0.971, low-poly 0.979. Against plain bvh-index (reported, not gated) the pick is 0.885-1.0015, below 1 on 25 of 26 meshes, and the CI upper is below 1 on 24. Median by scene type: interior 0.945, architecture 0.978, clutter 0.978, organic 0.984, low-poly 0.986, thin 0.989. The mesh that read 0.119 counted reads 0.133 in time, but plain bvh-index is almost as fast there (pick / plain 0.960), so the default SAH tree is what is poor on that mesh. Each scene type has only 3 or 4 meshes.

Idea 82: FAIL 17/20 (full run 2026-11-09, local time 23:21-23:45). The A/A control is clean in all 20 configurations: ratio 0.999-1.001, half-width at most 0.44 %. All 12 order-seed configurations pass, and the results barely move between seeds: pick / SAH bunny 0.981-0.983, dragon_res4 0.977-0.978, dragon_res3 0.983-0.985, crytek_sponza 0.811-0.812. All 4 at 128 rays per side pass. At 32 rays per side only crytek_sponza passes; the three failures are CI uppers at or above 1 against the SAH: bunny 0.9989 (upper 1.0022), dragon_res4 0.9968 (upper 1.0005), dragon_res3 1.0000 (upper 1.0035), and dragon_res3 also against plain bvh-index (upper 1.0015). So the gain does not depend on the order seed, but on the three single-object meshes it is gone against the SAH at 32 rays. Why is not established. The picks come from 64-ray costs at every density.
