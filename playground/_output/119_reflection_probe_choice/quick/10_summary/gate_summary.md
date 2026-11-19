# 119_reflection_probe_choice - gate summary (quick run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views at distance shells 2, 4 and 8 (every one of them, one probe sample per fragment in both arms), taking each mesh's worst of 3 seeds: pooled median image error, against a ground-truth reflection rendered from each fragment's own position, of the reflection-probe-choice network's frame (one probe sample per fragment, the probe chosen per region from the camera position) / that of the best constant probe's frame (one probe sample per fragment, the one probe with the lowest total training-label error, chosen before the held-out views are read), the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the blend baseline's frame, rendered twice from the same choice file: a determinism check, not a noise control) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, if on any mesh the blend baseline blends two probes on fewer than 20 % of the held-out far cap views, if the network's choice is one probe on every view or equals the baseline's nearer probe on every view, or if the labels name one probe on every training pose of any mesh, the verdict is INCOMPLETE, recorded BLOCKED. The GPU time of the same frames is reported beside the gate, never gated; the nearest-to-camera probe rule and the blend baseline's error are reported, never gated; a PASS where a rule is at least as good as the network is recorded as unearned, the verdict kept.

REDESIGNED 2026-11-13 (owner round 51 item 5; re-audits: quality at equal cost, best constant probe) [ambigious] [need revision] (plan_reflection_probe_choice.md section 2).

Decision: PASS, 1/1 tiers pass (every tier must satisfy median_ratio_vs_nearest < 1 and ci_upper_vs_nearest < 1: 1/1 pass).
Unearned mark: none.

| tier | meshes | quality learned / best constant (pooled, worst seed) | CI lower | CI upper | A/A (determinism) | gate | unearned |
|---|---:|---:|---:|---:|---:|---|---|
| quick | 1 | 0.8220 | 0.7541 | 0.8867 | 1.0000 | pass | no |

## Reported beside the gate (never gated)

| tier | learned / nearest-to-camera (quality) | learned / blend baseline (quality) | learned / blend (GPU time) | nearest / blend (GPU time) |
|---|---:|---:|---:|---:|
| quick | 0.7341 | 0.6093 | 0.9800 | 1.0134 |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Quality: mean absolute byte difference against the ground-truth frame, every held-out far view. GPU time: 512 draws per timer query, order seed 20261319, on the views where the blend baseline blends.

## Per mesh (reported, never gated)

| mesh | tier | triangles | blend share | worst-seed quality ratio | time learned / blend | agreement per seed |
|---|---|---:|---:|---:|---:|---|
| quick_pair | quick | 1160 | 89.8 % | 0.8220 | 0.9800 | 1337: 0.102 |

## What this does not say

- The quality gate compares two one-sample frames of the same cost; the GPU time ratio on the blend views is the cost of the blend baseline, reported beside it.
- The probes are synthetic (split_*), placed on the held-out cap cone; the truth is a synthetic environment on a sphere; captured probes and a real environment would change the errors.
- The A/A control is a determinism check: the blend baseline is rendered twice from the same choice file.
- There is no render-noise control: the quality figures come from one deterministic render per view and arm, so the CI covers the spread over directions, not render-to-render noise.
- Probes the network uses per seed, held-out / training poses (reported only; the guard reads the held-out views): quick_pair seed 1337: 3 / 3.
- Quick runs use one seed and 3 timed rounds, and are never a verdict.
