# 159_part_lod_table - gate summary (quick run) - DECLARED

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out cap views at all of idea 95's distance shells, taking each mesh's worst of 3 seeds (the seed sets the phase of the label poses; there is no network): the median over the tier's meshes of the pooled sum over views of the frame time of the part-level table (per view the GPU time of the draw, or the CPU time of the draw without the lookup when that is longer, plus the CPU lookup of the camera's row; the row's levels drawn by one select pass and one indirect multi-draw) / that of the per-group distance rule drawn the same way on the GPU (level by the camera's distance to the group's centre, no lookup) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, and the 40 dB picture-quality floor holds: at most 10 % of the tier's table views fall under 40 dB PSNR against the full-detail render (such a view counts at the whole mesh's time in the frame time above); the plain whole mesh is reported only, never gated. DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): gate against the distance rule only, 40 dB floor, whole mesh reported only.

DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): gate against the distance rule only, 40 dB floor, whole mesh reported only.

Result against the gate: PASS, 1/1 tiers pass (every tier must satisfy median_ratio_vs_distance < 1 and ci_upper_vs_distance < 1 and floor_share <= 0.1: 1/1 pass).

| tier | meshes | table / distance (pooled, worst seed) | CI upper | views under 40 dB (worst seed) | lowest PSNR | gate | reported: table / full | A/A | A/A half-width |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|
| T100k | 1 | 0.8918 | 0.9048 | 8.33 % | 35.02 dB | pass | 1.1125 | 1.0022 | 0.276 % |

## The lookup and the parts of the frame (reported)

| tier | lookup p50 (ns) | p95 | p99 (per view median of the per-frame lookup) | table / best case |
|---|---:|---:|---:|---:|
| T100k | 43.9 | 46.6 | 48.7 | 1.2391 |

## Per tier, every arm against the whole mesh (reported)

| tier | distance / full | best_case / full | table_seed1337 / full |
|---|---:|---:|---:|
| T100k | 1.2474 | 0.8978 | 1.1125 |

## Best case, measured first (the margin labels drawn on the same views; reported)

| tier | best case / distance | best case / full | distance / full | best-case views under 40 dB |
|---|---:|---:|---:|---:|
| T100k | 0.7170 | 0.8958 | 1.2495 | 9.3 % |

## Per mesh (reported, never gated; holes are counted, never pass / fail)

| mesh | tier | cap views | PSNR mean, distance | PSNR mean, table | PSNR min, table | views floored, table | holes, table (pooled / worst view) | table coverage: filled rows, empty, top-cap rows (seed) | worst-seed ratio |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| T100k_1 | T100k | 216 | 46.43 | 48.40 | 35.02 | 8.3 % | 0.0000 / 0.0000 | seed 1337: 107, 1, 11 | 0.8918 |

## Headline (reported, never gated)

- T100k: table / distance rule 0.8918 (CI upper 0.9048); lookup p50 43.9 ns, p95 46.6 ns
- T100k: best-case views under the 40 dB floor 9.3 % (limit 10 %)


## What this does not say

- No network runs at run time. The labels and the table come from the tool's error tables and the CPU merge.
- One view is timed 512 frames back to back; one draw per frame per mesh; one laptop's GPU (RTX 3080 Laptop).
- The best-case arm and the levels arm upload their levels before the timing: they are not methods.
- The table's 'seed' is the phase of the label poses' sphere lattice (there is no network to seed).
- Estimated time before the run: 0.05 h of the stages with a reference (limit 3 h).
- Quick runs time one real tier mesh (T100k_1), one seed and 3 timed rounds, and are never a verdict.
