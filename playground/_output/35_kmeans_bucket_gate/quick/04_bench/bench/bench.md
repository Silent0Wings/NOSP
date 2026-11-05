# kbg_bench: k-means bucket gate on the P_E workloads

P_L: 64 directions x 3 radii, M = 16, seed 1001. P_E: 64 directions x 3 radii, M = 16, seed 2002. A pose is served by T_{F(p)}.

Entrants: E0 static SAH; E2_sK always runs Model D (RunSceneStart, model K); G_sK k-means gate (gate.nospkbg, model K); C1_sK single global decision (gate_k1.nospkbg, model K); C2_sK G_sK's tiers shuffled across faces.

## Mean composite ray cost (C_ray)

Cell = value (change vs E0; negative is better).

| scene | split | E0 | E2_s0 | G_s0 | C1_s0 | C2_s0 |
|---|---|---:|---:|---:|---:|---:|
| S01 | train | 2656.5125 (+0.00 %) | 2545.32291667 (-4.19 %) | 2545.32291667 (-4.19 %) | 2545.32291667 (-4.19 %) | 2545.32291667 (-4.19 %) |
| S03 | train | 4295.46666667 (+0.00 %) | 3944.18541667 (-8.18 %) | 3944.18541667 (-8.18 %) | 3944.18541667 (-8.18 %) | 3944.18541667 (-8.18 %) |
| S08 | held_out | 3006.90208333 (+0.00 %) | 2680.58125 (-10.85 %) | 2680.58125 (-10.85 %) | 2680.58125 (-10.85 %) | 2680.58125 (-10.85 %) |

## Mean culling cost (C_cull, nodeTests + objectTests)

Cell = value (change vs E0; negative is better).

| scene | split | E0 | E2_s0 | G_s0 | C1_s0 | C2_s0 |
|---|---|---:|---:|---:|---:|---:|
| S01 | train | 2636.97916667 (+0.00 %) | 2551.44270833 (-3.24 %) | 2551.44270833 (-3.24 %) | 2551.44270833 (-3.24 %) | 2551.44270833 (-3.24 %) |
| S03 | train | 99924.2552083 (+0.00 %) | 74779.7135417 (-25.16 %) | 74779.7135417 (-25.16 %) | 74779.7135417 (-25.16 %) | 74779.7135417 (-25.16 %) |
| S08 | held_out | 105769.421875 (+0.00 %) | 78208.765625 (-26.06 %) | 78208.765625 (-26.06 %) | 78208.765625 (-26.06 %) | 78208.765625 (-26.06 %) |

## Scene start: tiers, ONNX calls, trees built, memory

| scene | entrant | t0 | t1 | t2 | ONNX calls | ONNX calls after start | trees built | memory bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| S01 | E0 | 0 | 0 | 0 | 0 | 0 | 0 | 124352 |
| S01 | E2_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 784192 |
| S01 | G_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 784192 |
| S01 | C1_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 784192 |
| S01 | C2_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 784192 |
| S03 | E0 | 0 | 0 | 0 | 0 | 0 | 0 | 4834656 |
| S03 | E2_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 17605664 |
| S03 | G_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 17605664 |
| S03 | C1_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 17605664 |
| S03 | C2_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 17605664 |
| S08 | E0 | 0 | 0 | 0 | 0 | 0 | 0 | 5105408 |
| S08 | E2_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 18028992 |
| S08 | G_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 18028992 |
| S08 | C1_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 18028992 |
| S08 | C2_s0 | 0 | 0 | 6 | 1 | 0 | 6 | 18028992 |

## Criteria (plan section 5), pooled over the scenes listed

Skip rate = (t0 + t1) / (6 x scenes). Pooled ray = ratio of the per-scene sums of the all-face ray cost, against E2 of the same model. Worst scene = largest per-scene change against E0.

| entrant | skip rate | pooled ray vs E2 | worst scene ray vs E0 | worst scene cull vs E0 |
|---|---:|---:|---:|---:|
| G_s0 | 0.00 % | +0.00 % | -4.19 % | -3.24 % |
| C1_s0 | 0.00 % | +0.00 % | -4.19 % | -3.24 % |
| C2_s0 | 0.00 % | +0.00 % | -4.19 % | -3.24 % |

## Oracle parity (every tree of every entrant; closest hit vs brute force, culled set vs BruteForceIndex)

| scene | entrant | ray ok / n | cull ok / n |
|---|---|---:|---:|
| S01 | E0 | 192 / 192 | 48 / 48 |
| S01 | E2_s0 | 192 / 192 | 48 / 48 |
| S01 | G_s0 | 192 / 192 | 48 / 48 |
| S01 | C1_s0 | 192 / 192 | 48 / 48 |
| S01 | C2_s0 | 192 / 192 | 48 / 48 |
| S03 | E0 | 192 / 192 | 48 / 48 |
| S03 | E2_s0 | 192 / 192 | 48 / 48 |
| S03 | G_s0 | 192 / 192 | 48 / 48 |
| S03 | C1_s0 | 192 / 192 | 48 / 48 |
| S03 | C2_s0 | 192 / 192 | 48 / 48 |
| S08 | E0 | 192 / 192 | 48 / 48 |
| S08 | E2_s0 | 192 / 192 | 48 / 48 |
| S08 | G_s0 | 192 / 192 | 48 / 48 |
| S08 | C1_s0 | 192 / 192 | 48 / 48 |
| S08 | C2_s0 | 192 / 192 | 48 / 48 |

Total: ray 2880/2880, cull 720/720 (100 % parity).

Scene-start and Decide timings are in bench_timing.json (not deterministic).
