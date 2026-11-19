# 120_frustum_early_stop - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k) where meshes apply, on idea 96's 9 merged meshes, on 48 of idea 95's measured camera poses per mesh (each kept where the exact early-stop walk tests between 5 % and 80 % of the tree's nodes, drawn with seed 20261121), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the frustum walk with the learned early stop (a node whose keep_prob is at least tau_hi is accepted with no box test, and a node whose box is fully inside accepts its subtree) / the same pooled sum for the exact early stop alone (a node whose box is fully inside accepts its subtree) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1; and the same two numbers for the standard hierarchical frustum walk (every reached node's box tested against the six planes) in place of the exact early stop, both < 1. Per tier, a pooled A/A control (the hierarchical walk timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the learned output is degenerate on any mesh and seed (the same on every view, keeps or drops every node, or changes no decision beyond the exact early stop), the verdict is INCOMPLETE, recorded BLOCKED. The distance-rule ablation, the extra kept groups and the missed kept groups are reported only; the learned walk plus its inference per view against the exact early stop is reported beside the gate, and a PASS whose learned walk plus inference is not faster, or whose distance rule is at least as fast as the learned walk, is marked unearned in the summary.

REDESIGNED 2026-11-13, owner round 51 item 5 [ambigious] [need revision]; not run, fable re-audit pending (plan_frustum_early_stop.md section 2).

Decision: FAIL, 1/3 tiers pass (every tier must satisfy median_ratio_vs_exact < 1 and ci_upper_vs_exact < 1 and median_ratio_vs_hier < 1 and ci_upper_vs_hier < 1: 1/3 pass).

| tier | meshes | learned / exact (pooled, worst seed) | CI upper | learned / hierarchical | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.9221 | 0.9319 | 0.3199 | 0.3524 | 0.9998 | 0.054 % | pass |
| T250k | 3 | 1.0129 | 1.0332 | 0.2217 | 0.2387 | 1.0003 | 0.092 % | fail |
| T500k | 3 | 0.9848 | 1.0077 | 0.2132 | 0.2280 | 1.0003 | 0.090 % | fail |

CI: 95 % percentile bootstrap, the shared direction indices resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Order seed 20261120, 64 walks per sample, 5 warm-up and 20 timed rounds.

## Per tier, reported with the gate (never gated)

| tier | exact early stop / hierarchical | learned + inference / exact | distance rule / exact | marks |
|---|---:|---:|---:|---|
| T100k | 0.3219 | 5.2336 | 1.0126 | saving |
| T250k | 0.2189 | 4.8586 | 1.0102 | saving, ablation |
| T500k | 0.2165 | 5.6443 | 1.0135 | saving |

Marks: 'saving' = the learned walk plus its inference is not faster than the exact early stop; 'ablation' = the distance rule is at least as fast as the learned walk. A PASS with a mark is unearned.

## Per mesh (reported, never gated)

| mesh | tier | triangles | exact walk tests (share of nodes) | box tests exact | box tests learned (mean) | extra kept groups learned (mean) | extra kept groups learned (per-view max) | extra kept groups distance rule (mean) | distance rule prob accepts (mean) | inside share train / calibration / evaluated | ONNX ms per view (mean) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| T100k_3 | T100k | 86431 | 18.1 % | 488.2 | 426.1 | 0.04 | 5 | 0.00 | 0.1 | 0.809 / 0.816 / 0.805 | 0.0479 |
| T100k_1 | T100k | 92507 | 19.5 % | 562.6 | 537.0 | 0.00 | 0 | 0.00 | 0.0 | 0.574 / 0.601 / 0.571 | 0.0485 |
| T100k_2 | T100k | 120414 | 23.6 % | 889.0 | 804.6 | 0.09 | 5 | 0.00 | 0.1 | 0.763 / 0.759 / 0.670 | 0.0657 |
| T250k_3 | T250k | 202027 | 12.1 % | 766.9 | 669.0 | 0.11 | 4 | 0.00 | 0.0 | 0.829 / 0.829 / 0.786 | 0.0924 |
| T250k_2 | T250k | 208739 | 12.6 % | 823.8 | 738.9 | 0.45 | 14 | 0.00 | 0.0 | 0.761 / 0.761 / 0.737 | 0.0701 |
| T250k_1 | T250k | 210815 | 16.1 % | 1062.4 | 995.2 | 0.65 | 9 | 0.00 | 0.0 | 0.662 / 0.671 / 0.614 | 0.0805 |
| T500k_3 | T500k | 402375 | 8.1 % | 1021.7 | 920.0 | 0.51 | 6 | 0.00 | 0.0 | 0.838 / 0.844 / 0.798 | 0.1581 |
| T500k_1 | T500k | 403068 | 11.9 % | 1502.4 | 1361.7 | 4.70 | 176 | 0.00 | 0.0 | 0.765 / 0.774 / 0.708 | 0.1712 |
| T500k_2 | T500k | 439678 | 12.8 % | 1763.9 | 1627.2 | 3.97 | 70 | 0.00 | 0.0 | 0.683 / 0.694 / 0.632 | 0.1780 |

## What this does not say

- The walk is timed hot: one view's walks repeated back to back, the tree in cache, no other work between.
- The walk is CPU only; no draw is timed here, so the gain is the test cost, not the frame time.
- Extra kept groups are overdraw on the learned early stop; they are reported, never gated.
- The tree is built once per mesh; a moving object needs a new tree or a refit (not measured here).
- Inference is timed one view per call on the CPU (ONNX, one thread); the reported line adds it to the walk.
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
