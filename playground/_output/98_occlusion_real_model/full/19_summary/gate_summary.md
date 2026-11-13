# 98_occlusion_real_model - gate summary (full run)

gate: for the one real model (a single Objaverse 1.0 object, CC0 or CC-BY, 200k to 300k triangles, closed share at least 50 % by idea 79's topology, the first such in the order of seed 20261249, named with its sha256 in the plan), with idea 95's recipe (idea 85's datagen, idea 79's labels, training and masks, 3 seeds) and idea 96's draw, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking the worst of 3 seeds: GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of idea 89's network arm / that of its exact back-face arm, summed over the views, < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109) < 1, with two draws of one mesh never timed back to back. Its A/A control (two separate uploads of the full mesh, the same statistic) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED; if no model fits, BLOCKED. Holes are reported only, never a demotion.

Gate declared 2026-11-13 by the owner in the goal (round 49), before any code or run (plan_occlusion_real_model.md section 2).

Decision: PASS, 1/1 (every run must satisfy ratio_vs_backface < 1 and ci_upper_vs_backface < 1: 1/1 pass).

| model | triangles | closed share | net / back-face (worst seed) | CI lower | CI upper | A/A full_b / full | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| real_model | 290476 | 1.0000 | 0.9595 | 0.9569 | 0.9621 | 1.0002 | 0.068 % | pass |

CI: 95 % percentile bootstrap over whole cap directions (10000 resamples, seed 20261109). N = 512 draws per query, order seed 20261249.

## Reported, never gated

- Per seed: seed 1337 net / back-face 0.9527, net / full 0.9356; seed 2024 net / back-face 0.9595, net / full 0.9422; seed 7 net / back-face 0.9529, net / full 0.9358
- Back-face / full: 0.9820.
- Kept triangles (mean over views): full 290476, back-face 284157, net 269945.
- Idea 89's worst-view hole share: 0.0170; demoted by idea 89's rule: False (not applied here).
- Resident kept meshes: 2.24 GB.

## What this does not say

- One model, one laptop GPU (RTX 3080 Laptop, 8 GB), the default material, a fixed 1024 x 1024 target.
- GPU draw time only; idea 97 counts the per-view pick.
- Objaverse 1ff792eefa5a4658ade10af2a0ec07a5 (by, Dicci); credit in external/downloads/objaverse_98/ATTRIBUTION.md.
