# Idea 181, step 1: the counted ceiling of n orientation trees

Written 2026-11-25 07:47 UTC by `scripts/step1_ceiling.py`. CPU only, no GPU, nothing timed.

**This is a ceiling check, not a result.** It counts box tests and triangle tests per camera ray. Counted tests
are not time: the gate (option A, confirmed by the owner 2026-11-25) is GPU frame time, which is not measured here.
A gain is a drop in counted tests against the better of the two whole-mesh baselines, in % (+ is fewer tests).
Each cell is the median over the held-out views, with the worst and the best view in brackets.

## The answer

- bunny: counted ceiling at n = 26: **+3.7 %** (limit with one tree per view and no margin: +19.5 %).
- dragon_res4: counted ceiling at n = 26: **+2.4 %** (limit with one tree per view and no margin: +19.3 %).
- Early stop of the plan (ceiling under 5 % on every mesh of this run): **YES, STOP.** The owner decides: gate option D (measurement only) or resting the idea.

## bunny (4968 triangles, 256 held-out views)

### Baselines (one whole-mesh tree)

| tree | box tests per ray | triangle tests per ray | tests against the better baseline | nodes | id entries | build |
|---|---|---|---|---|---|---|
| B1 tinybvh BuildHQ, 8 bins (its default) | 9.85 (3.58 to 32.60) | 0.83 (0.24 to 3.27) | -3.4 % (-8.4 to +1.0) | 5739 | 5098 | 16 ms |
| B1 tinybvh BuildHQ, 32 bins | 9.64 (3.51 to 32.11) | 0.83 (0.24 to 3.30) | -1.6 % (-7.1 to +1.1) | 5625 | 5043 | 39 ms |
| B2 our builder, plain rule, cutting **(the baseline)** | 9.50 (3.48 to 31.11) | 0.81 (0.23 to 3.23) | +0.0 % (+0.0 to +0.0) | 5953 | 5321 | 290 ms |

### n = 6 (regions 6, spacing 90.0 degrees, build margin 25.5 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | -23.5 % (-82.9 to +1.2) | -22.4 % | -38.9 % | 12.06 | 1.15 |
| orientation trees, nearest-first order | +0.7 % (-4.9 to +3.5) | +0.8 % | -1.0 % | 9.54 | 0.82 |
| ablation (a): seen set only, plain rule | +0.0 % (-0.3 to +0.6) | +0.0 % | +0.1 % | 9.49 | 0.80 |
| ablation (b): whole mesh, direction-aware rule | +0.9 % (-6.5 to +5.7) | +0.9 % | -0.9 % | 9.56 | 0.82 |
| stored order alone (B2's own tree, reordered) | -8.9 % (-64.6 to -0.6) | -8.4 % | -14.2 % | 10.70 | 0.97 |
| seen set only, plain rule, stored order | -8.4 % (-64.3 to -0.4) | -8.0 % | -13.9 % | 10.66 | 0.96 |
| whole mesh, direction-aware rule, stored order | -23.8 % (-83.1 to +1.1) | -22.6 % | -40.0 % | 12.07 | 1.17 |

- Triangles kept per region tree: 99 % of the mesh (94 to 100 %); the safety ring adds 24 per region; seen from the nearest but not the farthest distance or the reverse: 3 % of the seen set.
- Memory: 5926 nodes per tree (5523 to 6213), 35554 nodes and 31972 id entries in all = 1.27 MB, 6.0 times one whole-mesh tree; the triangles (0.18 MB) are shared.
- Build: 2.0 s for the 6 trees (339 ms each, one thread each); seen sets 8 s on 6 threads (340 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 1405 of 9038768 mesh pixels = 0.0155 %, in 16 of 256 views; worst view 232: 0.645 %. Views within 3 degrees of a region border (29 views): 0.0000 %; the other views: 0.0178 %.
- Wrongly missing triangles on held-out views (reported only): 54 of 431626 shown triangles = 0.013 %, in 16 of 256 views; most in one view: 11 (view 232).

### n = 14 (regions 14, spacing 54.7 degrees, build margin 16.7 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | -2.1 % (-63.3 to +2.0) | -1.9 % | -4.0 % | 10.16 | 0.91 |
| orientation trees, nearest-first order | +0.9 % (-2.9 to +6.3) | +1.0 % | +0.0 % | 9.46 | 0.81 |
| ablation (a): seen set only, plain rule | +0.7 % (-1.2 to +3.9) | +0.7 % | +0.6 % | 9.46 | 0.80 |
| ablation (b): whole mesh, direction-aware rule | +0.4 % (-3.4 to +6.5) | +0.5 % | -0.0 % | 9.51 | 0.81 |
| stored order alone (B2's own tree, reordered) | -2.1 % (-32.6 to +1.1) | -1.9 % | -3.8 % | 9.79 | 0.85 |
| seen set only, plain rule, stored order | -1.2 % (-28.7 to +2.2) | -0.9 % | -2.3 % | 9.70 | 0.84 |
| whole mesh, direction-aware rule, stored order | -3.8 % (-63.9 to +1.7) | -3.5 % | -5.7 % | 10.31 | 0.94 |

- Triangles kept per region tree: 93 % of the mesh (86 to 98 %); the safety ring adds 83 per region; seen from the nearest but not the farthest distance or the reverse: 10 % of the seen set.
- Memory: 5602 nodes per tree (5031 to 6055), 78422 nodes and 70098 id entries in all = 2.79 MB, 13.2 times one whole-mesh tree; the triangles (0.18 MB) are shared.
- Build: 4.2 s for the 14 trees (299 ms each, one thread each); seen sets 19 s on 6 threads (793 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 2093 of 9038768 mesh pixels = 0.0232 %, in 23 of 256 views; worst view 232: 0.799 %. Views within 3 degrees of a region border (48 views): 0.0047 %; the other views: 0.0272 %.
- Wrongly missing triangles on held-out views (reported only): 92 of 431626 shown triangles = 0.021 %, in 23 of 256 views; most in one view: 15 (view 232).

### n = 26 (regions 26, spacing 35.3 degrees, build margin 11.8 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | -2.5 % (-62.8 to +6.6) | -2.0 % | -9.4 % | 10.17 | 0.91 |
| orientation trees, nearest-first order | +3.7 % (-0.6 to +9.8) | +3.9 % | +1.5 % | 9.08 | 0.79 |
| ablation (a): seen set only, plain rule | +1.3 % (-1.5 to +5.8) | +1.3 % | +0.8 % | 9.36 | 0.80 |
| ablation (b): whole mesh, direction-aware rule | +2.9 % (-4.0 to +7.9) | +3.0 % | +0.4 % | 9.23 | 0.80 |
| stored order alone (B2's own tree, reordered) | -2.1 % (-32.6 to +1.1) | -1.9 % | -3.2 % | 9.82 | 0.83 |
| seen set only, plain rule, stored order | -0.2 % (-18.7 to +3.1) | -0.1 % | -1.5 % | 9.54 | 0.82 |
| whole mesh, direction-aware rule, stored order | -6.7 % (-64.2 to +5.9) | -6.0 % | -14.8 % | 10.47 | 0.95 |

- Triangles kept per region tree: 82 % of the mesh (70 to 97 %); the safety ring adds 97 per region; seen from the nearest but not the farthest distance or the reverse: 11 % of the seen set.
- Memory: 5177 nodes per tree (4013 to 6277), 134612 nodes and 120344 id entries in all = 4.79 MB, 22.6 times one whole-mesh tree; the triangles (0.18 MB) are shared.
- Build: 7.7 s for the 26 trees (295 ms each, one thread each); seen sets 39 s on 6 threads (1472 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 205 of 9038768 mesh pixels = 0.0023 %, in 18 of 256 views; worst view 232: 0.141 %. Views within 3 degrees of a region border (76 views): 0.0011 %; the other views: 0.0027 %.
- Wrongly missing triangles on held-out views (reported only): 30 of 431626 shown triangles = 0.007 %, in 18 of 256 views; most in one view: 4 (view 111).

### n = 62 (regions 62, spacing 20.9 degrees, build margin 8.2 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | +0.9 % (-38.3 to +7.2) | +1.4 % | -2.8 % | 9.56 | 0.87 |
| orientation trees, nearest-first order | +5.6 % (-1.9 to +12.7) | +5.9 % | +2.4 % | 8.95 | 0.79 |
| ablation (a): seen set only, plain rule | +2.8 % (-1.1 to +6.6) | +3.0 % | +1.7 % | 9.16 | 0.80 |
| ablation (b): whole mesh, direction-aware rule | +2.5 % (-7.6 to +12.1) | +2.6 % | +0.7 % | 9.37 | 0.80 |
| stored order alone (B2's own tree, reordered) | -0.6 % (-20.2 to +1.1) | -0.5 % | -0.9 % | 9.67 | 0.82 |
| seen set only, plain rule, stored order | +1.8 % (-12.8 to +5.5) | +1.9 % | +0.3 % | 9.30 | 0.81 |
| whole mesh, direction-aware rule, stored order | -3.6 % (-43.0 to +6.6) | -3.5 % | -8.9 % | 10.11 | 0.92 |

- Triangles kept per region tree: 70 % of the mesh (60 to 94 %); the safety ring adds 116 per region; seen from the nearest but not the farthest distance or the reverse: 14 % of the seen set.
- Memory: 4548 nodes per tree (3581 to 6653), 281998 nodes and 251556 id entries in all = 10.03 MB, 47.4 times one whole-mesh tree; the triangles (0.18 MB) are shared.
- Build: 16.3 s for the 62 trees (263 ms each, one thread each); seen sets 89 s on 6 threads (3511 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 141 of 9038768 mesh pixels = 0.0016 %, in 10 of 256 views; worst view 115: 0.202 %. Views within 3 degrees of a region border (133 views): 0.0018 %; the other views: 0.0013 %.
- Wrongly missing triangles on held-out views (reported only): 18 of 431626 shown triangles = 0.004 %, in 10 of 256 views; most in one view: 8 (view 115).

### The limit (one tree per held-out view, built from that view's own rays; no stored set can drop more; 256 views)

| tree | all tests | box tests | triangle tests |
|---|---|---|---|
| limit: this view's own seen set, plain rule | +16.9 % (+10.8 to +25.9) | +17.2 % | +13.8 % |
| limit: whole mesh, this view's own weights | +2.8 % (-7.3 to +13.1) | +3.0 % | +0.9 % |
| limit: both, nearest-first order | +19.5 % (+12.4 to +26.6) | +19.8 % | +14.7 % |
| limit: both, stored order | +17.9 % (+11.6 to +26.0) | +18.3 % | +13.3 % |

## dragon_res4 (11102 triangles, 256 held-out views)

### Baselines (one whole-mesh tree)

| tree | box tests per ray | triangle tests per ray | tests against the better baseline | nodes | id entries | build |
|---|---|---|---|---|---|---|
| B1 tinybvh BuildHQ, 8 bins (its default) | 10.04 (2.87 to 31.24) | 0.76 (0.14 to 2.83) | -5.7 % (-11.5 to -1.4) | 11301 | 11102 | 30 ms |
| B1 tinybvh BuildHQ, 32 bins | 9.46 (2.72 to 29.69) | 0.76 (0.14 to 2.85) | -0.9 % (-2.0 to +0.3) | 11093 | 11102 | 78 ms |
| B2 our builder, plain rule, cutting **(the baseline)** | 9.42 (2.72 to 29.32) | 0.76 (0.14 to 2.85) | +0.0 % (+0.0 to +0.0) | 11267 | 11269 | 651 ms |

### n = 6 (regions 6, spacing 90.0 degrees, build margin 25.5 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | -23.4 % (-57.9 to -3.3) | -21.8 % | -44.7 % | 11.29 | 1.07 |
| orientation trees, nearest-first order | +0.9 % (-5.6 to +5.3) | +1.0 % | -0.6 % | 9.39 | 0.77 |
| ablation (a): seen set only, plain rule | +0.1 % (-0.2 to +0.8) | +0.1 % | +0.1 % | 9.41 | 0.76 |
| ablation (b): whole mesh, direction-aware rule | +0.6 % (-5.6 to +5.2) | +0.7 % | -0.7 % | 9.41 | 0.77 |
| stored order alone (B2's own tree, reordered) | -12.4 % (-39.4 to -0.9) | -11.6 % | -22.6 % | 10.34 | 0.91 |
| seen set only, plain rule, stored order | -12.0 % (-38.3 to -1.0) | -11.3 % | -21.8 % | 10.31 | 0.91 |
| whole mesh, direction-aware rule, stored order | -23.9 % (-58.5 to -4.0) | -22.2 % | -46.3 % | 11.39 | 1.08 |

- Triangles kept per region tree: 98 % of the mesh (96 to 99 %); the safety ring adds 558 per region; seen from the nearest but not the farthest distance or the reverse: 4 % of the seen set.
- Memory: 11010 nodes per tree (10791 to 11225), 66060 nodes and 66019 id entries in all = 2.38 MB, 5.9 times one whole-mesh tree; the triangles (0.40 MB) are shared.
- Build: 5.9 s for the 6 trees (986 ms each, one thread each); seen sets 10 s on 6 threads (340 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 1 of 8124781 mesh pixels = 0.0000 %, in 1 of 256 views; worst view 237: 0.001 %. Views within 3 degrees of a region border (29 views): 0.0000 %; the other views: 0.0000 %.
- Wrongly missing triangles on held-out views (reported only): 1 of 784457 shown triangles = 0.000 %, in 1 of 256 views; most in one view: 1 (view 237).

### n = 14 (regions 14, spacing 54.7 degrees, build margin 16.7 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | -1.0 % (-53.4 to +2.1) | -1.0 % | -2.5 % | 9.69 | 0.80 |
| orientation trees, nearest-first order | +1.0 % (-6.1 to +6.2) | +1.1 % | +0.2 % | 9.31 | 0.76 |
| ablation (a): seen set only, plain rule | +0.5 % (-1.1 to +2.4) | +0.5 % | +0.7 % | 9.34 | 0.76 |
| ablation (b): whole mesh, direction-aware rule | +0.1 % (-5.9 to +5.6) | +0.1 % | -0.3 % | 9.39 | 0.76 |
| stored order alone (B2's own tree, reordered) | -1.2 % (-25.0 to +0.4) | -1.1 % | -2.7 % | 9.49 | 0.77 |
| seen set only, plain rule, stored order | -0.8 % (-21.7 to +2.2) | -0.7 % | -1.9 % | 9.38 | 0.76 |
| whole mesh, direction-aware rule, stored order | -1.5 % (-52.1 to +0.5) | -1.4 % | -3.1 % | 9.72 | 0.82 |

- Triangles kept per region tree: 87 % of the mesh (83 to 91 %); the safety ring adds 764 per region; seen from the nearest but not the farthest distance or the reverse: 7 % of the seen set.
- Memory: 10025 nodes per tree (9449 to 10633), 140344 nodes and 138405 id entries in all = 5.04 MB, 12.4 times one whole-mesh tree; the triangles (0.40 MB) are shared.
- Build: 10.1 s for the 14 trees (718 ms each, one thread each); seen sets 18 s on 6 threads (793 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 5 of 8124781 mesh pixels = 0.0001 %, in 5 of 256 views; worst view 146: 0.012 %. Views within 3 degrees of a region border (48 views): 0.0000 %; the other views: 0.0001 %.
- Wrongly missing triangles on held-out views (reported only): 6 of 784457 shown triangles = 0.001 %, in 6 of 256 views; most in one view: 1 (view 0).

### n = 26 (regions 26, spacing 35.3 degrees, build margin 11.8 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | -7.1 % (-58.0 to +3.3) | -6.2 % | -12.9 % | 9.82 | 0.85 |
| orientation trees, nearest-first order | +2.4 % (-5.1 to +6.5) | +2.6 % | +0.6 % | 9.05 | 0.75 |
| ablation (a): seen set only, plain rule | +1.7 % (-0.6 to +4.2) | +1.7 % | +1.4 % | 9.24 | 0.75 |
| ablation (b): whole mesh, direction-aware rule | +0.1 % (-7.3 to +5.7) | +0.2 % | -1.4 % | 9.40 | 0.77 |
| stored order alone (B2's own tree, reordered) | -3.0 % (-25.0 to +0.4) | -2.8 % | -5.1 % | 9.50 | 0.77 |
| seen set only, plain rule, stored order | -0.4 % (-19.4 to +2.9) | -0.3 % | -2.1 % | 9.31 | 0.76 |
| whole mesh, direction-aware rule, stored order | -12.3 % (-59.9 to +0.7) | -11.2 % | -23.5 % | 10.03 | 0.87 |

- Triangles kept per region tree: 76 % of the mesh (72 to 83 %); the safety ring adds 801 per region; seen from the nearest but not the farthest distance or the reverse: 9 % of the seen set.
- Memory: 8863 nodes per tree (8309 to 9689), 230426 nodes and 225822 id entries in all = 8.28 MB, 20.4 times one whole-mesh tree; the triangles (0.40 MB) are shared.
- Build: 15.2 s for the 26 trees (585 ms each, one thread each); seen sets 39 s on 6 threads (1472 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 8 of 8124781 mesh pixels = 0.0001 %, in 8 of 256 views; worst view 146: 0.012 %. Views within 3 degrees of a region border (76 views): 0.0000 %; the other views: 0.0001 %.
- Wrongly missing triangles on held-out views (reported only): 12 of 784457 shown triangles = 0.002 %, in 12 of 256 views; most in one view: 1 (view 0).

### n = 62 (regions 62, spacing 20.9 degrees, build margin 8.2 degrees)

| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |
|---|---|---|---|---|---|
| orientation trees, stored order (the design) | -0.2 % (-36.5 to +5.1) | +0.0 % | -4.6 % | 9.31 | 0.78 |
| orientation trees, nearest-first order | +4.1 % (-1.6 to +8.4) | +4.3 % | +1.8 % | 8.97 | 0.75 |
| ablation (a): seen set only, plain rule | +3.0 % (+0.1 to +5.2) | +3.0 % | +2.7 % | 9.12 | 0.74 |
| ablation (b): whole mesh, direction-aware rule | +0.3 % (-6.1 to +4.7) | +0.4 % | -1.2 % | 9.32 | 0.77 |
| stored order alone (B2's own tree, reordered) | -0.9 % (-15.8 to +0.3) | -0.8 % | -1.8 % | 9.49 | 0.77 |
| seen set only, plain rule, stored order | +2.0 % (-8.5 to +5.2) | +2.0 % | +1.1 % | 9.19 | 0.75 |
| whole mesh, direction-aware rule, stored order | -5.8 % (-51.8 to +1.8) | -5.4 % | -13.4 % | 9.75 | 0.84 |

- Triangles kept per region tree: 66 % of the mesh (61 to 74 %); the safety ring adds 778 per region; seen from the nearest but not the farthest distance or the reverse: 11 % of the seen set.
- Memory: 7740 nodes per tree (7153 to 8671), 479856 nodes and 467701 id entries in all = 17.23 MB, 42.5 times one whole-mesh tree; the triangles (0.40 MB) are shared.
- Build: 30.2 s for the 62 trees (488 ms each, one thread each); seen sets 84 s on 6 threads (3511 million rays, CPU).
- Wrongly missing pixels on held-out views (reported only): 12 of 8124781 mesh pixels = 0.0001 %, in 12 of 256 views; worst view 146: 0.012 %. Views within 3 degrees of a region border (133 views): 0.0001 %; the other views: 0.0002 %.
- Wrongly missing triangles on held-out views (reported only): 16 of 784457 shown triangles = 0.002 %, in 16 of 256 views; most in one view: 1 (view 0).

### The limit (one tree per held-out view, built from that view's own rays; no stored set can drop more; 256 views)

| tree | all tests | box tests | triangle tests |
|---|---|---|---|
| limit: this view's own seen set, plain rule | +17.8 % (+12.1 to +25.3) | +17.5 % | +20.2 % |
| limit: whole mesh, this view's own weights | +0.4 % (-5.9 to +5.1) | +0.5 % | -1.5 % |
| limit: both, nearest-first order | +19.3 % (+15.2 to +29.4) | +19.1 % | +19.9 % |
| limit: both, stored order | +17.8 % (+13.0 to +27.7) | +17.7 % | +18.4 % |

## How it was counted

- Regions: n directions on the sphere (6, 14, 26, 62); a view belongs to the nearest one.
- Seen set of a region: 32 build directions inside the region widened by the margin, each at 3 distances (1.5, 2.5, 4.0 radii), 768 x 768 rays framed on the mesh, traced on the CPU through the whole-mesh tree; a triangle hit by any ray is kept, plus its front-facing neighbours.
- Builder: one code path for every tree (B2, region trees, ablations): binned object splits and spatial splits with true triangle cutting, the cheaper kept. Plain rule: box surface area. Direction-aware rule: box area as seen along the region's rays.
- Walk: closest hit; 1 box test for the root, 2 per interior node entered, 1 triangle test per leaf entry. Nearest-first order enters the nearer child box first; stored order always enters child 0 (stored nearer to the region's camera).
- Held-out views: random directions (seed 9181), the distances cycled, 384 x 384 rays, field of view 50 degrees; every ray of the frame is counted, also those that miss the mesh.
- The ceiling is the better of the two child orders of the full method at the stated n.
