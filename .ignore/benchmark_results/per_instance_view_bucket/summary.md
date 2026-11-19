# Idea 37 summary (full run): per-instance view bucket

**Verdict (declared gate): FAIL.** every held-out scene must satisfy pooled_ray_reduction >= 0.05 and pooled_ray_reduction_vs_c1 >= 0.01 and ray_worse_frac <= 0.01 and cull_worse_frac <= 0.01: 0/6 pass

Provisional: the owner has not confirmed this gate.

FAIL: see the failing criteria above; the controls and the view table below say what caused it.

Gate: PASS when, on the held-out scenes H01 to H06, per-instance camera-selected variants with hysteresis (E1) reduce the mean composite ray cost versus one static SAH tree shared by all instances (E0) by at least 5 % pooled over the six scenes and versus the best single variant shared by all instances (C1) by at least 1 % pooled over the six scenes, and on every held-out scene E1's mean composite ray cost and mean culling cost are each no more than 1 % worse than E0.

A flip performs no box or triangle test and adds nothing to the count; every frame served by a non-ideal variant pays its measured extra tests. Draw time and early-Z are neither measured nor claimed.

## Gated scenes (mean over path frames)

| scene | E1 C_ray | E0 C_ray | C1 C_ray | E1 vs E0 ray | E1 vs E0 cull | row meets every criterion |
|---|---:|---:|---:|---:|---:|---|
| H01 | 74753.7 | 70442.0 | 77043.6 | +6.12 % | -17.69 % | no |
| H02 | 59066.9 | 55658.5 | 61207.7 | +6.12 % | -17.56 % | no |
| H03 | 51977.7 | 52793.4 | 52301.9 | -1.55 % | +3.79 % | no |
| H04 | 38179.2 | 38802.2 | 38475.3 | -1.61 % | +3.70 % | no |
| H05 | 66667.1 | 65286.0 | 67620.0 | +2.12 % | +6.00 % | no |
| H06 | 44445.6 | 43618.7 | 45109.0 | +1.90 % | +6.28 % | no |

Pooled ray reduction (ratio of sums): E1 vs E0 -2.60 % (gate needs >= 5 %); E1 vs C1 1.95 % (gate needs >= 1 %); E1 vs C2 -4.30 %.

## All entrants (mean over path frames)

| scene | entrant | role | C_ray | top level | local level | C_cull | top level | local level | flips per instance frame | groups per frame |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H01 | E0 | gate baseline: one static SAH tree | 70442.0 | 38615.8 | 31826.2 | 665760.8 | 257.7 | 665503.1 | n/a | n/a |
| H01 | E1 | gated entrant: camera direction + hysteresis | 74753.7 | 38615.8 | 36137.9 | 547987.4 | 257.7 | 547729.7 | 0.06685 | 12.00 |
| H01 | E2 | reported: camera direction + keep cone | 74738.5 | 38615.8 | 36122.7 | 548281.6 | 257.7 | 548023.9 | 0.06510 | 12.00 |
| H01 | E3 | reported: camera direction, nearest | 74755.3 | 38615.8 | 36139.5 | 547934.1 | 257.7 | 547676.4 | 0.06912 | 12.00 |
| H01 | E4 | reported: per-ray nearest (ray only) | 74829.0 | 38615.8 | 36213.2 | n/a | n/a | n/a | n/a | n/a |
| H01 | C1 | gated control: best single variant | 77043.6 | 38615.8 | 38427.8 | 556486.1 | 257.7 | 556228.4 | 0.00000 | 1.00 |
| H01 | C2 | reported control: random fixed variant | 78359.7 | 38615.8 | 39743.9 | 548268.7 | 257.7 | 548011.0 | 0.00000 | 12.00 |
| H02 | E0 | gate baseline: one static SAH tree | 55658.5 | 29921.2 | 25737.2 | 679925.2 | 268.3 | 679656.8 | n/a | n/a |
| H02 | E1 | gated entrant: camera direction + hysteresis | 59066.9 | 29921.2 | 29145.6 | 560539.2 | 268.3 | 560270.8 | 0.06753 | 12.00 |
| H02 | E2 | reported: camera direction + keep cone | 59053.7 | 29921.2 | 29132.4 | 560865.0 | 268.3 | 560596.6 | 0.06631 | 12.00 |
| H02 | E3 | reported: camera direction, nearest | 59062.1 | 29921.2 | 29140.9 | 560532.8 | 268.3 | 560264.4 | 0.06929 | 12.00 |
| H02 | E4 | reported: per-ray nearest (ray only) | 59113.0 | 29921.2 | 29191.8 | n/a | n/a | n/a | n/a | n/a |
| H02 | C1 | gated control: best single variant | 61207.7 | 29921.2 | 31286.4 | 568958.2 | 268.3 | 568689.8 | 0.00000 | 1.00 |
| H02 | C2 | reported control: random fixed variant | 61980.2 | 29921.2 | 32058.9 | 561106.0 | 268.3 | 560837.6 | 0.00000 | 12.00 |
| H03 | E0 | gate baseline: one static SAH tree | 52793.4 | 33737.1 | 19056.3 | 31674.8 | 257.5 | 31417.3 | n/a | n/a |
| H03 | E1 | gated entrant: camera direction + hysteresis | 51977.7 | 33737.1 | 18240.6 | 32875.4 | 257.5 | 32617.9 | 0.07026 | 12.00 |
| H03 | E2 | reported: camera direction + keep cone | 51972.6 | 33737.1 | 18235.4 | 32929.7 | 257.5 | 32672.2 | 0.07152 | 12.00 |
| H03 | E3 | reported: camera direction, nearest | 51976.6 | 33737.1 | 18239.5 | 32886.7 | 257.5 | 32629.2 | 0.07209 | 12.00 |
| H03 | E4 | reported: per-ray nearest (ray only) | 52019.2 | 33737.1 | 18282.1 | n/a | n/a | n/a | n/a | n/a |
| H03 | C1 | gated control: best single variant | 52301.9 | 33737.1 | 18564.8 | 34598.9 | 257.5 | 34341.4 | 0.00000 | 1.00 |
| H03 | C2 | reported control: random fixed variant | 53243.6 | 33737.1 | 19506.5 | 32746.8 | 257.5 | 32489.3 | 0.00000 | 12.00 |
| H04 | E0 | gate baseline: one static SAH tree | 38802.2 | 25826.5 | 12975.8 | 33362.3 | 258.7 | 33103.5 | n/a | n/a |
| H04 | E1 | gated entrant: camera direction + hysteresis | 38179.2 | 25826.5 | 12352.7 | 34595.7 | 258.7 | 34336.9 | 0.06759 | 12.00 |
| H04 | E2 | reported: camera direction + keep cone | 38177.0 | 25826.5 | 12350.5 | 34658.2 | 258.7 | 34399.4 | 0.06877 | 12.00 |
| H04 | E3 | reported: camera direction, nearest | 38175.6 | 25826.5 | 12349.1 | 34596.1 | 258.7 | 34337.4 | 0.06966 | 12.00 |
| H04 | E4 | reported: per-ray nearest (ray only) | 38195.9 | 25826.5 | 12369.5 | n/a | n/a | n/a | n/a | n/a |
| H04 | C1 | gated control: best single variant | 38475.3 | 25826.5 | 12648.9 | 36446.1 | 258.7 | 36187.3 | 0.00000 | 1.00 |
| H04 | C2 | reported control: random fixed variant | 39139.9 | 25826.5 | 13313.4 | 34389.9 | 258.7 | 34131.2 | 0.00000 | 12.00 |
| H05 | E0 | gate baseline: one static SAH tree | 65286.0 | 39357.5 | 25928.5 | 99757.1 | 256.4 | 99500.7 | n/a | n/a |
| H05 | E1 | gated entrant: camera direction + hysteresis | 66667.1 | 39357.5 | 27309.7 | 105741.6 | 256.4 | 105485.2 | 0.06914 | 12.00 |
| H05 | E2 | reported: camera direction + keep cone | 66435.6 | 39357.5 | 27078.1 | 106945.7 | 256.4 | 106689.3 | 0.06580 | 12.00 |
| H05 | E3 | reported: camera direction, nearest | 66675.8 | 39357.5 | 27318.4 | 105710.2 | 256.4 | 105453.8 | 0.07096 | 12.00 |
| H05 | E4 | reported: per-ray nearest (ray only) | 66730.9 | 39357.5 | 27373.4 | n/a | n/a | n/a | n/a | n/a |
| H05 | C1 | gated control: best single variant | 67620.0 | 39357.5 | 28262.5 | 119023.0 | 256.4 | 118766.6 | 0.00000 | 1.00 |
| H05 | C2 | reported control: random fixed variant | 70510.7 | 39357.5 | 31153.3 | 106708.4 | 256.4 | 106452.0 | 0.00000 | 12.00 |
| H06 | E0 | gate baseline: one static SAH tree | 43618.7 | 26862.1 | 16756.6 | 102671.8 | 264.0 | 102407.7 | n/a | n/a |
| H06 | E1 | gated entrant: camera direction + hysteresis | 44445.6 | 26862.1 | 17583.5 | 109114.9 | 264.0 | 108850.9 | 0.07051 | 12.00 |
| H06 | E2 | reported: camera direction + keep cone | 44293.4 | 26862.1 | 17431.3 | 110457.6 | 264.0 | 110193.5 | 0.06743 | 12.00 |
| H06 | E3 | reported: camera direction, nearest | 44452.6 | 26862.1 | 17590.4 | 109070.6 | 264.0 | 108806.6 | 0.07240 | 12.00 |
| H06 | E4 | reported: per-ray nearest (ray only) | 44482.0 | 26862.1 | 17619.9 | n/a | n/a | n/a | n/a | n/a |
| H06 | C1 | gated control: best single variant | 45109.0 | 26862.1 | 18246.9 | 122472.7 | 264.0 | 122208.6 | 0.00000 | 1.00 |
| H06 | C2 | reported control: random fixed variant | 46898.8 | 26862.1 | 20036.7 | 108955.7 | 264.0 | 108691.6 | 0.00000 | 12.00 |

## Selection time (ms per frame; wall clock, reported, never gated)

| scene | E1 | E2 | E3 | C1 | C2 |
|---|---:|---:|---:|---:|---:|
| H01 | 0.0163 | 0.0163 | 0.0157 | 0.0015 | 0.0016 |
| H02 | 0.0155 | 0.0157 | 0.0153 | 0.0011 | 0.0015 |
| H03 | 0.0153 | 0.0157 | 0.0150 | 0.0007 | 0.0008 |
| H04 | 0.0152 | 0.0156 | 0.0149 | 0.0006 | 0.0010 |
| H05 | 0.0158 | 0.0159 | 0.0157 | 0.0007 | 0.0011 |
| H06 | 0.0157 | 0.0157 | 0.0155 | 0.0007 | 0.0010 |

## Memory (bytes, from measured sizes)

| scene | instances | bucket (12 trees) | one tree | N x one tree | instances | top-level tree |
|---|---:|---:|---:|---:|---:|---:|
| H01 | 256 | 1090384 | 150472 | 38520832 | 55296 | 8024 |
| H02 | 256 | 1090384 | 150472 | 38520832 | 55296 | 7944 |
| H03 | 256 | 91616 | 7128 | 1824768 | 55296 | 7864 |
| H04 | 256 | 91616 | 7128 | 1824768 | 55296 | 7704 |
| H05 | 256 | 285024 | 20632 | 5281792 | 55296 | 7944 |
| H06 | 256 | 285024 | 20632 | 5281792 | 55296 | 7944 |

## Variant histogram of E1 (instance-frames per variant)

| scene | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H01 | 5001 | 6691 | 4471 | 4888 | 3659 | 4032 | 5360 | 5828 | 5789 | 6154 | 4854 | 4713 |
| H02 | 5296 | 7278 | 3640 | 4890 | 4259 | 5936 | 3654 | 4236 | 5392 | 7795 | 4729 | 4335 |
| H03 | 5286 | 7906 | 3928 | 3794 | 3869 | 5006 | 3708 | 5214 | 4836 | 8281 | 5232 | 4380 |
| H04 | 6913 | 7461 | 3451 | 3399 | 3813 | 5826 | 3720 | 4759 | 4960 | 7527 | 5075 | 4536 |
| H05 | 5467 | 7330 | 4066 | 5247 | 3946 | 5215 | 4310 | 4601 | 5413 | 6878 | 4960 | 4007 |
| H06 | 4970 | 7104 | 4064 | 4946 | 4259 | 6255 | 3774 | 4943 | 5308 | 7803 | 4422 | 3592 |

## View table per mesh (mesh-only directions, reported only)

| mesh | ceiling gain | nearest gain | best-single gain | nearest regret | gain at normal | gain at cell edge | antipodal diff | antipodal regret | best single |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | -9.01 % | -9.80 % | -17.83 % | +0.73 % | +13.67 % | -12.02 % | +8.26 % | +15.60 % | 6 |
| high_depth_complexity | +6.27 % | +5.20 % | +2.13 % | +1.12 % | +7.72 % | +3.84 % | +8.31 % | +13.36 % | 10 |
| curved_torus | +0.74 % | -2.37 % | -6.76 % | +3.10 % | +8.09 % | -6.94 % | +8.06 % | +16.26 % | 4 |

A near-zero ceiling means the mesh has no view dependence to exploit, whatever the selection rule. Antipodal numbers say whether 6 stored trees might serve 12 cells.

## Parity

- two-level oracle: ray 21504/21504, cull 126720/126720
- oracle ray hits per scene (the check is not vacuous): H01 54, H02 50, H03 98, H04 60, H05 66, H06 34

- bunny bucket: ray 9216/9216 (309 oracle hits), cull 72/72, 72 refused candidates
- high_depth_complexity bucket: ray 9216/9216 (572 oracle hits), cull 72/72, 36 refused candidates
- curved_torus bucket: ray 9216/9216 (292 oracle hits), cull 72/72, 36 refused candidates

## Review notes

- REVIEW: the view-table ceiling is below 1 % on ['bunny', 'curved_torus']: these meshes have no view dependence to exploit, whatever the selection rule.

