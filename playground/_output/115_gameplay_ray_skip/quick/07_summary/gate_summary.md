# 115_gameplay_ray_skip - gate summary (quick run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled single-thread time of 512 gameplay line-of-sight queries per view (a segment from the view's camera to each of 512 seeded targets on the mesh, stopped at 99 % of its length, closest hit through idea 103's BVH8_CPU walk) with idea 103's network's disabled nodes skipped / the same walk with no node skipped (the usual closest-hit BVH walk over the full mesh) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two copies of the tree, each walked with no node skipped) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes. Line-of-sight answers that change (blocked becomes clear or the reverse) are reported only.

Gate declared 2026-11-13 by the owner (round 51, after the pre-run audit: READY AFTER FIXES, keep the declared gate; plan_gameplay_ray_skip.md section 2).

Decision: FAIL, 0/1 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 0/1 pass).

| tier | meshes | gameplay / full (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| quick | 1 | 0.9988 | 0.9970 | 1.0007 | 0.9987 | 0.146 % | fail |

## Ablations (reported, never gated)

The network replaced by a constant (its mean keep probability per group, the same on every view) or by a distance rule (the farthest removable groups removed, as many as the network removes on each view). Pooled per tier, the same statistic as the gate. constant_seedS averages the network's keep probabilities over the held-out cap views (reported only).

| tier | arm | pooled ratio vs full | CI lower | CI upper |
|---|---|---:|---:|---:|
| quick | distance_seed1337 | 0.9963 | 0.9937 | 0.9987 |
| quick | constant_seed1337 | 0.9984 | 0.9969 | 0.9999 |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). 16 queries per view, target seed 20261115, order seed 20261315; the trees and probabilities are idea 103's.

## Per mesh (reported, never gated)

| mesh | tier | triangles | nodes per pass, full | nodes per pass, gameplay (per seed) | line-of-sight holes (per arm) | removed triangles (share, per gameplay seed) | worst-seed ratio |
|---|---|---:|---:|---|---|---|---:|
| quick_pair | quick | 1160 | 25 | 25 | gameplay_seed1337 0.0000%, distance_seed1337 0.1157%, constant_seed1337 0.0000% | 8.4634% | 0.9988 |

Degenerate learned arms: none, or the score stage would have ended INCOMPLETE (the guard is checked per mesh and seed there).

## What this does not say

- The baseline is the closest-hit walk (owner, round 51: the declared gate is kept). An any-hit walk with early exit is the usual engine technique for a line-of-sight query and would be faster for both arms.
- The skip comes from idea 103's network, trained on the render's primary rays. A blocked segment behind a skipped subtree is a hole: the answer changes and is reported, not gated.
- The targets are seeded points on the mesh, not real gameplay positions; the timing is one CPU thread on the laptop, with no GPU involved.
- Quick runs use idea 103's quick pair, one seed and 3 timed rounds, and are never a verdict.
