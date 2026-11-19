# 116_broadphase_pair_pruning - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on held-out body motion (the confirm scenes: 16 fresh scenes of 100 frames, 512 bodies each, split seed 20261119 of the confirm split, at the one hole-budget step chosen on the test scenes, split seed 20261118), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled CPU time per frame of the learned broad phase (per body the region of its centre in the mesh's tree cut, the keep table of the region network at its threshold, then sort-and-sweep over the bodies in kept regions) / the pooled CPU time per frame of sort-and-sweep over all bodies, the same boxes < 1, and the upper end of its 95 % bootstrap CI over whole test scenes (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (sort-and-sweep over all bodies timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the timing host's CPU is not the one named in configs/broadphase_pair_pruning.json, the verdict is INCOMPLETE, recorded BLOCKED. Missed overlapping pairs (correctness) are reported only.

DECLARED 2026-11-13 by the owner (round 51, item 1); gate REDESIGNED 2026-11-13 (round 51, item 5) [ambigious] [need revision] (plan_broadphase_pair_pruning.md section 2).

Decision (confirm split, fresh scenes, step 2, hole budget 0.01): FAIL, 0/3 tiers pass (every tier must satisfy median_ratio_vs_sap < 1 and ci_upper_vs_sap < 1: 0/3 pass).

## Hole-budget ladder (test scenes; each step logged; owner round 51 item 9)

| step | hole budget | verdict on test | tiers passing | degenerate networks | chosen |
|---|---:|---|---:|---:|---|
| 0 | 0.001 | FAIL | 0/3 | 0 |  |
| 1 | 0.003 | FAIL | 0/3 | 0 |  |
| 2 | 0.01 | FAIL | 0/3 | 0 | yes |

The chosen step is confirmed once on fresh scenes (split `confirm`, seed 20261119) that were not used to choose it.

| tier | meshes | learned / sort-and-sweep CPU (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | sort-only / sweep | gate | unearned |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| T100k | 3 | 1.5702 | 1.5595 | 1.5815 | 0.9990 | 0.147 % | 0.6860 | fail | - |
| T250k | 3 | 1.6444 | 1.6314 | 1.6573 | 0.9999 | 0.143 % | 0.6987 | fail | - |
| T500k | 3 | 1.7212 | 1.7119 | 1.7320 | 1.0001 | 0.174 % | 0.6934 | fail | - |

CI: 95 % percentile bootstrap, the scenes resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Order seed 20261316, 512 bodies per scene.

## Ablations, pooled per tier (reported, never gated)

| tier | constant network, learned / sweep | distance rule, learned / sweep | lagged-contact rule, learned / sweep |
|---|---:|---:|---:|
| T100k | 1.7506 | 1.4248 | 1.7499 |
| T250k | 1.7655 | 1.4485 | 1.7642 |
| T500k | 1.7835 | 1.6059 | 1.7831 |

## Per mesh (reported, never gated)

| mesh | tier | regions | worst-seed ratio | candidate pairs ratio | missed overlapping share | kept bodies share | const ratio | dist ratio | sort-only share | network inference us per frame |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k_3 | T100k | 64 | 1.5702 | 0.4598 | 0.0090 | 0.6209 | 1.7506 | 1.4248 | 0.6712 | 2.8154 |
| T100k_1 | T100k | 64 | 1.6435 | 0.5426 | 0.0106 | 0.6308 | 1.7900 | 1.4848 | 0.7198 | 2.6374 |
| T100k_2 | T100k | 64 | 1.5250 | 0.4463 | 0.0102 | 0.5838 | 1.7401 | 1.4114 | 0.6860 | 2.8129 |
| T250k_3 | T250k | 64 | 1.7363 | 0.6224 | 0.0082 | 0.7217 | 1.7778 | 1.5439 | 0.7053 | 2.4809 |
| T250k_2 | T250k | 64 | 1.6444 | 0.5513 | 0.0086 | 0.6634 | 1.7589 | 1.4485 | 0.6966 | 2.5791 |
| T250k_1 | T250k | 64 | 1.6205 | 0.5122 | 0.0090 | 0.6339 | 1.7655 | 1.4447 | 0.6987 | 2.7831 |
| T500k_3 | T500k | 64 | 1.7699 | 0.6028 | 0.0088 | 0.7046 | 1.8521 | 1.6316 | 0.6934 | 2.5051 |
| T500k_1 | T500k | 64 | 1.7167 | 0.5976 | 0.0089 | 0.7028 | 1.7812 | 1.5441 | 0.7089 | 2.5734 |
| T500k_2 | T500k | 64 | 1.7212 | 0.6102 | 0.0082 | 0.7121 | 1.7835 | 1.6059 | 0.6887 | 2.9015 |

## What this does not say

- The network runs offline; its inference is not in the timed loop (plan 116 section 5).
- The lagged labels (the network's features and the lagged-contact rule) come from the full overlap set of every body, which the pruned sweep does not see: in an engine a dropped region's contact stays unseen, so the missed pairs there could be higher than reported here (audit 4 S1-4).
- The baseline is one-axis sort-and-sweep, cold each pass; a uniform grid, a dynamic BVH or a kept sort order is not in this gate.
- The motion is synthetic (three attractors on springs); a real scene needs its own data.
- The regions are a k-d partition of the motion space fitted on the training scenes; the mesh enters only through its bounds.
- The tiers differ only in their meshes' bounds; every tier times 512 bodies.
- Frames inside a scene are correlated; the bootstrap resamples 16 scenes per tier, so the CI is optimistic.
- Missed overlapping pairs are reported as raw data; the hole budget is set on the calib scenes.
