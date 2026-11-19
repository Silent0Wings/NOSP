# 120_frustum_early_stop - gate summary (quick run)

gate: for every size tier of idea 95 (T100k, T250k, T500k) where meshes apply, on idea 96's 9 merged meshes, on 48 of idea 95's measured camera poses per mesh (each kept where the exact early-stop walk tests between 5 % and 80 % of the tree's nodes, drawn with seed 20261121), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the frustum walk with the learned early stop (a node whose keep_prob is at least tau_hi is accepted with no box test, and a node whose box is fully inside accepts its subtree) / the same pooled sum for the exact early stop alone (a node whose box is fully inside accepts its subtree) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1; and the same two numbers for the standard hierarchical frustum walk (every reached node's box tested against the six planes) in place of the exact early stop, both < 1. Per tier, a pooled A/A control (the hierarchical walk timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the learned output is degenerate on any mesh and seed (the same on every view, keeps or drops every node, or changes no decision beyond the exact early stop), the verdict is INCOMPLETE, recorded BLOCKED. The distance-rule ablation, the extra kept groups and the missed kept groups are reported only; the learned walk plus its inference per view against the exact early stop is reported beside the gate, and a PASS whose learned walk plus inference is not faster, or whose distance rule is at least as fast as the learned walk, is marked unearned in the summary.

REDESIGNED 2026-11-13, owner round 51 item 5 [ambigious] [need revision]; not run, fable re-audit pending (plan_frustum_early_stop.md section 2).

Decision: PASS, 1/1 tiers pass (every tier must satisfy median_ratio_vs_exact < 1 and ci_upper_vs_exact < 1 and median_ratio_vs_hier < 1 and ci_upper_vs_hier < 1: 1/1 pass; PASS UNEARNED (quick: saving)).

| tier | meshes | learned / exact (pooled, worst seed) | CI upper | learned / hierarchical | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| quick | 1 | 0.9756 | 0.9898 | 0.7002 | 0.7528 | 1.0001 | 0.076 % | pass |

CI: 95 % percentile bootstrap, the shared direction indices resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Order seed 20261120, 64 walks per sample, 5 warm-up and 3 timed rounds.

## Per tier, reported with the gate (never gated)

| tier | exact early stop / hierarchical | learned + inference / exact | distance rule / exact | marks |
|---|---:|---:|---:|---|
| quick | 0.7177 | 54.7626 | 0.9840 | saving |

Marks: 'saving' = the learned walk plus its inference is not faster than the exact early stop; 'ablation' = the distance rule is at least as fast as the learned walk. A PASS with a mark is unearned.

## Per mesh (reported, never gated)

| mesh | tier | triangles | exact walk tests (share of nodes) | box tests exact | box tests learned (mean) | extra kept groups learned (mean) | extra kept groups learned (per-view max) | extra kept groups distance rule (mean) | distance rule prob accepts (mean) | inside share train / calibration / evaluated | ONNX ms per view (mean) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| quick_pair | quick | 1160 | 60.0 % | 22.2 | 21.4 | 0.00 | 0 | 0.00 | 0.0 | 0.257 / 0.231 / 0.310 | 0.0211 |

## What this does not say

- The walk is timed hot: one view's walks repeated back to back, the tree in cache, no other work between.
- The walk is CPU only; no draw is timed here, so the gain is the test cost, not the frame time.
- Extra kept groups are overdraw on the learned early stop; they are reported, never gated.
- The tree is built once per mesh; a moving object needs a new tree or a refit (not measured here).
- Inference is timed one view per call on the CPU (ONNX, one thread); the reported line adds it to the walk.
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
