# 163_gpu_visibility_jumpy_camera - measurement summary (quick run)

gate: for every size tier (T100k, T250k, T500k): the pooled A/A control (the live baseline timed twice, in shuffled rounds) is within 0.25 % of 1 with a 95 % half-width of at most 0.5 %, and every view of every setting and seed has a row for every arm

MEASUREMENT ONLY, no pass or fail (owner, multiple choice, 2026-11-18, owner_decisions items 138 and 139). The decision below is the usability of the timing (A/A control, every row present), never a verdict on a cache.

Gains are % of the whole-mesh frame time (positive = faster than the whole mesh). Each cell: the gain with its 95 % bootstrap range over the held-out views, then the pre-check's predicted gain in brackets. Network runs and hit rates are per frame (cold and warm passes averaged). Synthetic camera paths: a constant turn about the rig at the stated speed, with random jumps every N frames (seeded). Measurement only.

## Gain against the whole mesh (base seed)

| setting | tier | V2 gain [95 % range] (pre-check) | V3 gain [95 % range] (pre-check) | V2 runs/frame (pre-check) | V3 runs/frame (pre-check) | V2 hit rate | V3 hit rate | A/A ratio (half-width) | A/A |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| s0.125_nNone | T100k | +11.7 % [+5.3 %, +18.0 %] (+30.8 %) | +33.9 % [+23.9 %, +42.5 %] (+41.6 %) | 0.125 (0.07) | 0.057 (0.03) | 87.5 % | 94.3 % | 1.00072 (0.317 %) | ok |
| s0.5_n16 | T100k | -60.8 % [-67.8 %, -54.1 %] (-32.7 %) | -21.7 % [-43.5 %, -3.9 %] (+2.5 %) | 0.365 (0.31) | 0.224 (0.18) | 63.5 % | 77.6 % | 1.00576 (0.760 %) | NOT TRUSTWORTHY |

## Break-even: network runs per frame at which the variant costs as much as the whole mesh (fit over every setting and view of the mesh)

| mesh | whole us/frame | V2 break-even (pre-check) | V3 break-even (pre-check) | points |
|---|---:|---:|---:|---:|
| T100k_1 | 11.9 | 0.162 (0.162) | 0.159 (0.170) | 12 |

## Break-even speed with no jumps (deg per frame where the gain crosses 0; interpolated)

| tier | V2 | V3 | pre-check V2 | pre-check V3 |
|---|---:|---:|---|---|
| T100k | none (1 jump-free speed(s) in this run: a crossing needs two) | none (1 jump-free speed(s) in this run: a crossing needs two) | 0.36 | 0.99 |
| T250k | not in this run | not in this run | 0.71 | 1.75 |
| T500k | not in this run | not in this run | 1.44 | 3.38 |

## Per-frame host decision time and frame time (p50 / p95 / p99, ns, base seed, pooled over the tier's meshes)

| setting | tier | V2 decide | V2 frame | V3 decide | V3 frame |
|---|---|---|---|---|---|
| s0.125_nNone | T100k | 76 / 80 / 82 | 10562 / 12003 / 12083 | 116 / 135 / 145 | 7765 / 12762 / 14702 |
| s0.5_n16 | T100k | 143 / 248 / 541 | 19243 / 24184 / 35727 | 199 / 380 / 545 | 14185 / 24177 / 33538 |

## Quick run: the full-run projection

measured 29.60 us per simulated frame on the quick mesh; the projection is in the full run's estimate.json (scaled from this quick run; a lower bound).

## Notes

- Measurement only. A cache's gain is reported, never passed or failed. The decision is the timing's usability.
- Holes (visible parts a variant did not draw) are reported only (`hole_share` in scores.json), never a criterion.
- Network: every network runs in the compute shader on the RTX 3080; no CPU network work (cpu_network_work is empty).
- Quick runs time one mesh with few rounds: wiring and the estimate only, never a result.
