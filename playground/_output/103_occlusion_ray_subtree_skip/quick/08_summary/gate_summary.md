# 103_occlusion_ray_subtree_skip - gate summary (quick run)

gate: for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled single-thread time of tracing idea 79's 64 x 64 primary rays of the view through the full mesh's BVH8_CPU (tinybvh, as idea 86) with the network's disabled nodes skipped / the same walk with no node skipped < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two copies of the tree) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes. Rays whose closest hit changes are reported only (holes).

Gate declared 2026-11-13 by the owner in the goal (round 50), before any run (plan_occlusion_ray_subtree_skip.md section 2).

Decision: FAIL, 0/1 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 0/1 pass).

| tier | meshes | skip / full (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| quick | 1 | 1.0007 | 0.9994 | 1.0020 | 0.9991 | 0.077 % | fail |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Rays per view 4096, order seed 20261303.

## Per tier, reported with the gate

| tier | nodes visited, skip / full (pooled, worst seed) |
|---|---:|
| quick | 0.9999 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | skip / full (worst seed) | full ns per view (mean) | hole share, full | hole share, worst skip seed |
|---|---|---:|---:|---:|---:|---:|
| quick_pair | quick | 1160 | 1.0007 | 182190.7 | 0.00000 | 0.00000 |

## What this does not say

- The walk is one thread on the CPU, the rays are one 64 x 64 grid per view; a real frame traces more rays, and its other work is not timed.
- The network sees only the camera position; a moving object or a changed mesh needs new labels and training.
- The skip is taken per BVH8 node from the groups' keep probabilities; the tree of idea 100 is not the BVH.
- One machine (the RTX 3080 laptop's CPU, single thread), hot caches.
- Holes are reported as raw data, not a caveat (owner round 45).
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
