# Idea 181, step 1: the counted ceiling of n orientation trees

Written 2026-11-25 08:23 UTC by `scripts/step1_ceiling.py`. CPU only, no GPU, nothing timed.

**This is a ceiling check, not a result.** It counts box tests and triangle tests per camera ray. Counted tests
are not time: the gate (option A, confirmed by the owner 2026-11-25) is GPU frame time, which is not measured here.
A gain is a drop in counted tests against the better of the two whole-mesh baselines, in % (+ is fewer tests).
Each cell is the median over the held-out views, with the worst and the best view in brackets.

## The answer

- dragon_res1: counted ceiling at n = 26: **+4.2 %** (limit with one tree per view and no margin: +33.5 %).
- Early stop of the plan (ceiling under 5 % on every mesh of this run): **YES, STOP.** The owner decides: gate option D (measurement only) or resting the idea.

## dragon_res1 (871414 triangles, 256 held-out views)

### Baselines (one whole-mesh tree)

| tree | box tests per ray | triangle tests per ray | tests against the better baseline | nodes | id entries | build |
|---|---|---|---|---|---|---|
| B1 tinybvh BuildHQ, 8 bins (its default) | 13.37 (3.48 to 43.79) | 0.69 (0.13 to 2.72) | -5.6 % (-10.6 to -2.1) | 971757 | 876260 | 1387 ms |
| B1 tinybvh BuildHQ, 32 bins | 12.95 (3.36 to 42.95) | 0.70 (0.13 to 2.73) | -3.2 % (-5.1 to -1.8) | 960443 | 873723 | 3516 ms |
| B2 our builder, plain rule, cutting **(the baseline)** | 12.49 (3.30 to 41.50) | 0.68 (0.13 to 2.67) | +0.0 % (+0.0 to +0.0) | 1038297 | 945041 | 19773 ms |

### n = 6 (regions 6, spacing 90.0 degrees, build margin 25.5 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | -29.0 % (-67.2 to -4.1) | -27.8 % | -50.9 % | 15.80 | 1.01 |
| orientation trees, nearest-first order | +2.4 % (-1.8 to +7.6) | +2.6 % | -0.1 % | 12.28 | 0.68 |
| ablation (a): seen set only, plain rule | +0.1 % (-0.7 to +1.1) | +0.1 % | +0.1 % | 12.45 | 0.68 |
| ablation (b): whole mesh, direction-aware rule | +2.2 % (-5.3 to +7.3) | +2.3 % | -0.0 % | 12.32 | 0.68 |
| stored order alone (B2's own tree, reordered) | -16.7 % (-53.5 to -3.3) | -16.3 % | -26.2 % | 14.29 | 0.85 |
| seen set only, plain rule, stored order | -16.2 % (-47.8 to -2.0) | -15.7 % | -23.6 % | 14.23 | 0.84 |
| whole mesh, direction-aware rule, stored order | -30.9 % (-70.8 to -4.2) | -29.8 % | -55.0 % | 16.01 | 1.04 |

- Triangles kept per region tree: 94 % of the mesh (91 to 97 %); the safety ring adds 96916 per region; seen from the nearest but not the farthest distance or the reverse: 13 % of the seen set.
- Memory: 981199 nodes per tree (951037 to 1014271), 5887196 nodes and 5383456 id entries in all = 209.92 MB, 5.7 times one whole-mesh tree; the triangles (31.37 MB) are shared.
- Build: 122.1 s for the 6 trees (20351 ms each, one thread each); seen sets 44 s on 6 threads (1359 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 379 of 8193450 mesh pixels = 0.0046 %, in 54 of 256 views; worst view 237: 0.138 %. Views within 3 degrees of a region border (29 views): 0.0115 %; the other views: 0.0036 %.
- Wrongly missing triangles on held-out views (reported only): 378 of 7180903 shown triangles = 0.005 %, in 54 of 256 views; most in one view: 100 (view 237).

### n = 14 (regions 14, spacing 54.7 degrees, build margin 16.7 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | -1.6 % (-62.4 to +1.2) | -1.5 % | -3.8 % | 12.91 | 0.75 |
| orientation trees, nearest-first order | +1.1 % (-1.0 to +9.7) | +1.2 % | -0.0 % | 12.23 | 0.68 |
| ablation (a): seen set only, plain rule | +0.8 % (-0.2 to +1.7) | +0.8 % | +0.0 % | 12.38 | 0.68 |
| ablation (b): whole mesh, direction-aware rule | +0.4 % (-1.7 to +9.5) | +0.4 % | +0.0 % | 12.27 | 0.68 |
| stored order alone (B2's own tree, reordered) | -2.6 % (-33.5 to -0.2) | -2.5 % | -4.5 % | 12.72 | 0.71 |
| seen set only, plain rule, stored order | -1.5 % (-25.3 to +1.1) | -1.4 % | -3.5 % | 12.64 | 0.70 |
| whole mesh, direction-aware rule, stored order | -2.5 % (-75.0 to +0.6) | -2.3 % | -4.5 % | 13.02 | 0.77 |

- Triangles kept per region tree: 81 % of the mesh (74 to 85 %); the safety ring adds 103714 per region; seen from the nearest but not the farthest distance or the reverse: 17 % of the seen set.
- Memory: 833142 nodes per tree (776179 to 898455), 11663990 nodes and 10675024 id entries in all = 415.95 MB, 11.2 times one whole-mesh tree; the triangles (31.37 MB) are shared.
- Build: 247.6 s for the 14 trees (17683 ms each, one thread each); seen sets 102 s on 6 threads (3171 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 85 of 8193450 mesh pixels = 0.0010 %, in 60 of 256 views; worst view 253: 0.037 %. Views within 3 degrees of a region border (48 views): 0.0018 %; the other views: 0.0009 %.
- Wrongly missing triangles on held-out views (reported only): 85 of 7180903 shown triangles = 0.001 %, in 60 of 256 views; most in one view: 9 (view 253).

### n = 26 (regions 26, spacing 35.3 degrees, build margin 11.8 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | -8.4 % (-64.5 to +6.3) | -7.6 % | -12.9 % | 13.03 | 0.77 |
| orientation trees, nearest-first order | +4.2 % (+0.1 to +9.7) | +4.4 % | +0.5 % | 11.96 | 0.68 |
| ablation (a): seen set only, plain rule | +1.2 % (+0.1 to +2.4) | +1.3 % | +0.0 % | 12.30 | 0.68 |
| ablation (b): whole mesh, direction-aware rule | +3.1 % (-0.5 to +9.9) | +3.3 % | +0.5 % | 12.11 | 0.68 |
| stored order alone (B2's own tree, reordered) | -4.1 % (-33.5 to -0.2) | -3.9 % | -6.4 % | 12.77 | 0.71 |
| seen set only, plain rule, stored order | -2.0 % (-24.2 to +1.7) | -1.9 % | -3.6 % | 12.53 | 0.70 |
| whole mesh, direction-aware rule, stored order | -14.2 % (-74.9 to +5.0) | -13.3 % | -25.9 % | 13.40 | 0.82 |

- Triangles kept per region tree: 69 % of the mesh (64 to 75 %); the safety ring adds 92580 per region; seen from the nearest but not the farthest distance or the reverse: 17 % of the seen set.
- Memory: 724424 nodes per tree (662451 to 800457), 18835036 nodes and 17249551 id entries in all = 671.72 MB, 18.2 times one whole-mesh tree; the triangles (31.37 MB) are shared.
- Build: 393.4 s for the 26 trees (15132 ms each, one thread each); seen sets 187 s on 6 threads (5889 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 117 of 8193450 mesh pixels = 0.0014 %, in 92 of 256 views; worst view 170: 0.022 %. Views within 3 degrees of a region border (76 views): 0.0023 %; the other views: 0.0011 %.
- Wrongly missing triangles on held-out views (reported only): 116 of 7180903 shown triangles = 0.002 %, in 92 of 256 views; most in one view: 7 (view 195).

### n = 62 (regions 62, spacing 20.9 degrees, build margin 8.2 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | -0.9 % (-39.1 to +7.8) | -0.6 % | -6.3 % | 12.62 | 0.73 |
| orientation trees, nearest-first order | +5.0 % (+1.4 to +12.0) | +5.3 % | +0.4 % | 11.83 | 0.68 |
| ablation (a): seen set only, plain rule | +1.9 % (+0.7 to +3.0) | +2.0 % | +0.1 % | 12.23 | 0.68 |
| ablation (b): whole mesh, direction-aware rule | +3.1 % (-2.1 to +10.5) | +3.3 % | +0.4 % | 12.09 | 0.68 |
| stored order alone (B2's own tree, reordered) | -1.5 % (-19.8 to -0.2) | -1.5 % | -2.8 % | 12.73 | 0.71 |
| seen set only, plain rule, stored order | +0.7 % (-11.5 to +2.4) | +0.8 % | -1.7 % | 12.38 | 0.69 |
| whole mesh, direction-aware rule, stored order | -6.9 % (-61.7 to +5.2) | -6.6 % | -17.5 % | 13.07 | 0.78 |

- Triangles kept per region tree: 58 % of the mesh (52 to 68 %); the safety ring adds 77955 per region; seen from the nearest but not the farthest distance or the reverse: 19 % of the seen set.
- Memory: 608469 nodes per tree (530571 to 733803), 37725054 nodes and 34646017 id entries in all = 1345.79 MB, 36.4 times one whole-mesh tree; the triangles (31.37 MB) are shared.
- Build: 797.4 s for the 62 trees (12861 ms each, one thread each); seen sets 455 s on 6 threads (14043 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 152 of 8193450 mesh pixels = 0.0019 %, in 106 of 256 views; worst view 104: 0.027 %. Views within 3 degrees of a region border (133 views): 0.0019 %; the other views: 0.0018 %.
- Wrongly missing triangles on held-out views (reported only): 152 of 7180903 shown triangles = 0.002 %, in 106 of 256 views; most in one view: 13 (view 141).

### The limit (one tree per held-out view, built from that view's own rays; no stored set can drop more; 64 views)

| tree | all tests | box tests | triangle tests |
|---|---|---|---|
| limit: this view's own seen set, plain rule | +31.2 % (+18.5 to +38.5) | +29.3 % | +71.3 % |
| limit: whole mesh, this view's own weights | +3.7 % (+0.1 to +11.7) | +3.9 % | +0.6 % |
| limit: both, nearest-first order | +33.5 % (+24.6 to +39.0) | +31.5 % | +71.4 % |
| limit: both, stored order | +32.7 % (+21.9 to +38.4) | +30.5 % | +71.3 % |

## How it was counted

- Regions: n directions on the sphere (6, 14, 26, 62); a view belongs to the nearest one.
- Seen set of a region: 32 build directions inside the region widened by the margin, each at 3 distances (1.5, 2.5, 4.0 radii), 1536 x 1536 rays framed on the mesh, traced on the CPU through the whole-mesh tree; a triangle hit by any ray is kept, plus its front-facing neighbours.
- Builder: one code path for every tree (B2, region trees, ablations): binned object splits and spatial splits with true triangle cutting, the cheaper kept. Plain rule: box surface area. Direction-aware rule: box area as seen along the region's rays.
- Walk: closest hit; 1 box test for the root, 2 per interior node entered, 1 triangle test per leaf entry. Nearest-first order enters the nearer child box first; stored order always enters child 0 (stored nearer to the region's camera).
- Held-out views: random directions (seed 9181), the distances cycled, 384 x 384 rays, field of view 50 degrees; every ray of the frame is counted, also those that miss the mesh.
- The ceiling is the better of the two child orders of the full method at the stated n.
