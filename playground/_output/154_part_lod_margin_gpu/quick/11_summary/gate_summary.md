# 154_part_lod_margin_gpu - gate summary (quick run)

gate: for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out cap views at all of idea 95's distance shells, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU frame time (N = 512 frames per timer query; a frame is the level network evaluated on the GPU by compute passes, its level per idea 79 group (0 full, 1 about 50 %, 2 about 20 % of the group's triangles, 3 dropped) written to indirect draw commands on the GPU, and the indirect multi-draw) / that of the per-group distance rule evaluated and drawn the same way on the GPU (level by the camera's distance to the group's centre, thresholds fitted on the training views), < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, and the same median against the whole mesh in one draw call, < 1, where a view whose image is below 40 dB PSNR against the full-detail render counts at the whole mesh's time for that arm. Per tier, a pooled A/A control (two uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the renderer is not the RTX 3080, the network decides nothing (on any mesh and seed: one level for every group on more than 90 % of views, the same levels on every view, or levels equal to the distance rule's on more than 90 % of group-views), or the levels chosen on the GPU at run time differ from the build-time evaluation on more than 0.1 % of group-views. The best case (the margin labels themselves, drawn on the same views) is measured first: if on any tier it is not faster than the distance rule, or more than 10 % of its views are below 40 dB, the flow stops with FAIL. PSNR, holes and the time per decision (p50 / p95 / p99) are reported only.

Gate PROPOSED 2026-11-18, NOT declared (plan_part_lod_margin_gpu.md section 2); the owner confirms it before a full run.

Decision: FAIL, 0/1 tiers pass (every tier must satisfy median_ratio_vs_distance < 1 and ci_upper_vs_distance < 1 and median_ratio_vs_full < 1: 0/1 pass).

| tier | meshes | network / distance (pooled, worst seed) | CI lower | CI upper | network / full | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 1 | 7.0141 | 6.7941 | 7.1887 | 8.7835 | 1.0014 | 0.148 % | fail |

Every frame time holds the whole method: the network evaluated on the GPU (compute passes), the level select, the indirect draw commands and the multi-draw. Nothing is read back to the CPU in a timed frame.

## Time per decision (GPU compute passes alone, per frame; reported)

| tier | network p50 (us) | p95 | p99 | distance rule p50 (us) | p95 | p99 |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 170.15 | 171.80 | 174.62 | 3.55 | 6.28 | 6.92 |

## The best case, measured first (the margin labels drawn on the same views; reported)

| tier | best case / distance | best case / full | distance / full | best-case views under 40 dB |
|---|---:|---:|---:|---:|
| T100k | 0.7268 | 0.9089 | 1.2506 | 9.3 % |

## Per tier, every arm against the whole mesh (reported)

| tier | distance / full | learned_seed1337 / full | constant / full | network / constant |
|---|---:|---:|---:|---:|
| T100k | 1.2523 | 8.7835 | 0.9898 | 8.8741 |

## Per mesh (reported, never gated; holes are counted, never pass / fail)

| mesh | tier | cap views | PSNR mean, distance | PSNR mean, network | PSNR min, network | views floored, network | holes, network (pooled / worst view) | worst-seed ratio | tau / tau_drop per seed |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| T100k_1 | T100k | 216 | 46.43 | 49.94 | 36.77 | 3.2 % | 0.0017 / 0.0175 | 7.0141 | 0.9 / 0.995 |

## Headline (reported, never gated; the figures the owner asked for)

- T100k: decision p50 network 170.1 us, distance rule 3.55 us (p95 network 171.8 us)
- T100k: best-case views under the 40 dB floor 9.3 % (limit 10 %; above the limit the full run stops with FAIL at the best_case stage)


## What this does not say

- One view is timed 512 frames back to back; one draw per frame per mesh; one laptop's GPU (RTX 3080 Laptop).
- The best-case arm and the constant map upload their levels before the timing: they are not methods.
- Levels 1 and 2 are idea 124's vertex clustering; the distance rule's box is the group's centre.
- Estimated time before the run: 0.06 h of the stages with a reference (limit 6 h).
- Quick runs time one real tier mesh (T100k_1), one seed and 3 timed rounds, and are never a verdict.
