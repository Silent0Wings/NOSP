# Idea 34 summary (quick run): directional scene buckets

**Verdict (declared gate): PASS.** every held-out scene must satisfy pooled_ray_reduction >= 0.05 and ray_worse_frac <= 0.01 and cull_worse_frac <= 0.01: 1/1 pass

Gate: PASS when, on the held-out scenes S08, S09 and S10, model-built directional buckets (E2, the mean over the three training seeds) reduce the mean composite ray cost versus static SAH (E0) by at least 5 % pooled over the three scenes, and on every held-out scene E2's mean composite ray cost and mean culling cost are each no more than 1 % worse than E0. Pre-check (Gate 0): if the direct-optimized buckets (E1) do not improve the pooled mean ray composite on S01-S07 by at least 5 % over static SAH, the flow ends FAIL 'NOTHING TO LEARN' (exit 4) and no model is trained.

Gate 0 (S01-S07, direct-optimized vs static, pooled P_E ray composite): 7.52 % improvement (threshold 5 %).

## Held-out scenes (gated)

| scene | E0 C_ray | E2 C_ray (seed mean) | E2 vs E0 ray | E2 vs E0 cull | pass |
|---|---:|---:|---:|---:|---|
| S08 | 3006.9021 | 2680.5813 | -10.85 % | -26.06 % | yes |

Pooled over the held-out scenes (ratio of sums): E2 vs E0 ray -10.85 % (gate needs <= -5 %).

## Reported, not gated (held-out scenes, pooled)

- E1 vs E0 ray (headroom): -11.29 %
- E2 recovers 96.1 % of the E0-to-E1 headroom
- E2 vs E3 ray (fixed heuristic): +0.08 %
- cull vs E0: E1 -25.95 %, E2 -26.06 %, E3 -26.06 %
- E2 per seed vs E0 ray: -10.85 %
- train scenes S01-S07 (ray vs E0, pooled): E1 -7.47 %, E2 -6.65 %, E3 -6.60 %
- E4 (per-frame NOSP runtime): not run, never estimated
- oracle parity: ray 2304/2304, cull 576/576
- ONNX calls after scene start: 0 (checked by the stage)

- REVIEW: E2 is within 1 % of E3 (pooled held-out ray cost): the model adds nothing over the fixed heuristic

## Scene start (E2, ms; wall clock, not deterministic)

| scene | entrant | descriptor | inference | builds |
|---|---|---:|---:|---:|
| S01 | E2_s0 | 3.13 | 1.52 | 299.66 |
| S03 | E2_s0 | 47.03 | 0.19 | 1490.11 |
| S08 | E2_s0 | 55.87 | 0.19 | 1464.15 |

## Memory (bytes of resident trees; E0 = 1 tree, E1-E3 = 6 + static)

| scene | E0 | E1 | E2 (seed 0) | E3 |
|---|---:|---:|---:|---:|
| S08 | 5105408 | 18086336 | 18028992 | 18033536 |
| S01 | 124352 | 786560 | 784192 | 754176 |
| S03 | 4834656 | 17591200 | 17605664 | 17519392 |

Full tables: C:\Users\Gica\Github_Clones\NOSP-\playground\_output\34_directional_scene_buckets\quick\07_bench\bench\bench.md (per-face rows in bench.csv, paths in bench_paths.csv).
