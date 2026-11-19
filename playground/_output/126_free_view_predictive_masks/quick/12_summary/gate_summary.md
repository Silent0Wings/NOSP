# 126_free_view_predictive_masks - gate summary (quick run)

gate: for every size tier of idea 95, on idea 96's 9 merged meshes, on 8 free-view camera paths per mesh (position and rotation, a fixed speed of 0.03 rad of orbit and 0.02 rad of rotation per frame, seeds drawn by `split_*`), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled per-frame cost of the predictive arm, max(render-thread CPU time of the frame: pose read, mask choice, range hand-over, submission; GPU draw time), over that of back-face culling at the camera with its own per-frame cull and index upload timed the same way, < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two identical back-face arms) must have a CI half-width of at most 1 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the renderer is not the RTX 3080, or the network decides nothing (on any mesh and seed, on the calibration poses before any timing: the same mask everywhere, every removable cell kept, or every one dropped). A PASS where the bucket-only arm or the constant mask is at least as fast as the predictive arm (worst seed) is recorded unearned with the verdict kept. Holes (visible cells missing from the drawn mask, including from a stale prediction) are reported only.

declared 2026-11-15, owner_decisions item 40.

Decision: PASS, 1/1 tiers pass (every tier must satisfy median_ratio_vs_backface < 1 and ci_upper_vs_backface < 1: 1/1 pass).

UNEARNED (verdict kept): quick: the bucket-only arm (0.1718 of the back-face arm) or the constant mask (0.0024) is at least as fast as the predictive arm (0.2068).

## Gate: pooled per-frame cost, worst seed, per tier

| tier | meshes | predictive / back-face | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| quick | 1 | 0.2068 | 0.1735 | 0.2390 | 1.0000 | 0.157 % | pass (unearned) |

## Reported, never gated

| tier | bucket-only / back-face | constant / back-face | oracle / back-face |
|---|---:|---:|---:|
| quick | 0.1718 | 0.0024 | 0.0459 |

## Per mesh (reported)

| mesh | tier | triangles | back-face ns per frame | predictive (mean, worst seed) | holes per frame | hit rate | bucket share |
|---|---|---:|---:|---:|---:|---:|---:|
| quick_pair | quick | 1160 | 8473.3 | 1752.5 (predictive_seed1337) | 3.83 | 0.000 | 1.000 |

## Failure breakdown (plan_failure_breakdown_standard section 2.3)

Phase split of each predictive arm from the profile pass (phases.csv, event all): ns per frame = value / n_events [ambigious: the phase columns are read as totals over n_events]; the share is of that arm's cpu_total_ns. The phase check is the sum of the seven CPU phases against the gated CPU total (5 %).

| mesh | arm | CPU ns per frame | lookup % | traverse % | features % | infer % | decide % | upload % | sync % | GPU draw ns per frame | dominant phase | phase check |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| quick_pair | predictive_seed1337 | 15.6 | 51.5 | 17.4 | 3.2 | 0.0 | 2.0 | 6.4 | 0.0 | 1.6 | lookup | INVALID |

Oracle headroom (the exact mask at the true pose, untimed decision): a tier where the oracle's pooled ratio is below 1 with its CI upper end below 1 shows that a perfect decision would pass; the table in the gate section gives the figures.

Break-even: the predictive frame passes when its max(CPU, GPU) per frame stays below the back-face arm's (per mesh means in the table below); the decision overhead must fit in that difference.

| mesh | tier | back-face ns per frame | predictive (worst seed by mean) ns per frame | difference ns | holes per frame (predictive) | hit rate (predictive) | bucket share |
|---|---|---:|---:|---:|---:|---:|---:|
| quick_pair | quick | 8473.3 | 1752.5 (predictive_seed1337) | 6720.8 | 3.83 | 0.000 | 1.000 |

Class (for the owner): the timed decision and the back-face baseline are both measured in the frame; a loss is read first from this table (decision overhead or the mask's draw), then from the oracle line.

CI: 95 % percentile bootstrap, the 2 path ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Paths: seed 20261128, 60 frames each, orbit 0.03 rad and rotation 0.02 rad per frame; buckets K = 64; tau budget 0.001, floor 0.0001.

## What this does not say

- The gate is declared 2026-11-15 (owner_decisions item 40); the A/A half-width limit is 1 %.
- One mesh resident, hot caches, timer queries of 512 draws: a floor on a real frame's cost.
- The paths are synthetic; sudden turns by a real user would raise the bucket share.
- Holes are reported, never gated; a stale prediction within tolerance can still miss cells.
- The GPU-MLP arm (predictive_gpu) is not part of this version.
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
