# Idea 200 summary (full run): many copies, one shared onion cache (step 1, the count)

MEASUREMENT ONLY. PASS means the count is valid, never a win.

**Validity (gate, deciding): PASS.** every run must satisfy pins_match == 1 and finished == 1 and lookups_equal_kept == 1 and hit_rate_in_unit == 1 and answered_within_budget == 1 and split_identity == 1: 9576/9576 pass

**Scope.** Copies moved, rotated and uniformly scaled in principle; no stretch, no deformation, and idea 166's scene has no scaling at all. Camera paths from idea 166 (S640: built by 166's build_paths on the S640 layout). Frustum 45 degrees, near 0.1, far 4000, square. The count stops at the cache: a copy hidden behind another object is the scene's own depth test and is not counted here. No frame time is claimed. Per-object is one cache per scene object: the same key, ball, capacity and eviction rule as the shared cache, so the only difference is who shares it. Ideas 167 and 171 use other slot rules (64 direct-mapped slots; 4 ring anchors).

## Headline: hit rate of the shared cache against the number of copies (frozen setting: zone 2, shells 2.0, leave 1.0, capacity none)

Single-mesh scenes (every copy T100k_1). Hit rate and network calls per frame are totals over the 9 paths. Copy counts differ in their paths, so the rise with copies alone can be geometry; the gap below is the like-for-like comparison.

| copies | shared hit rate | per-object hit rate | gap (shared minus per-object) | shared calls per frame | per-object calls per frame | gap in calls per frame | shared cache (MB) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 0.921 | 0.920 | 0.002 | 0.34 | 0.34 | -0.01 | 0.03 |
| 40 | 0.960 | 0.958 | 0.002 | 0.64 | 0.67 | -0.03 | 0.05 |
| 160 | 0.971 | 0.967 | 0.005 | 1.29 | 1.52 | -0.23 | 0.10 |
| 640 | 0.981 | 0.972 | 0.008 | 3.17 | 4.79 | -1.61 | 0.18 |

## Gap per scene and setting (shared minus per-object)

Mean over all settings of each scene, with the range. Every setting is in `reports/gaps.csv` and `reports/summary.json`.

| scene | settings | mean gap in hit rate | min gap | max gap | mean gap in calls per frame | min | max |
|---|---:|---:|---:|---:|---:|---:|---:|
| S10 | 48 | 0.000 | -0.000 | 0.001 | -0.00 | -0.00 | 0.00 |
| S10_T100k1 | 48 | 0.002 | -0.001 | 0.006 | -0.01 | -0.03 | 0.00 |
| S160 | 48 | 0.001 | -0.001 | 0.005 | -0.06 | -0.24 | 0.03 |
| S160_T100k1 | 48 | 0.003 | -0.001 | 0.010 | -0.21 | -0.51 | -0.01 |
| S40 | 48 | 0.000 | -0.001 | 0.001 | -0.00 | -0.02 | 0.02 |
| S40_T100k1 | 48 | 0.002 | -0.001 | 0.006 | -0.03 | -0.11 | 0.01 |
| S640_T100k1 | 48 | 0.004 | -0.001 | 0.011 | -1.28 | -2.27 | -0.31 |

## Holes: visible parts served hidden from a stored entry (sampled; reported, not gated)

The mask the cache would serve (the network at the stored eye, majority of 3 seeds, CUDA) against idea 149's tool at the actual eye. Shared cache, unbounded capacity, shells 2.0, leave scale 1.0. Share = wrongly hidden / visible parts. 'Outside' = the actual eye lies outside 149's trained distance range.

| scene | zone (deg) | group | pairs | wrong share of visible parts | wrong share of visible pixels |
|---|---:|---|---:|---:|---:|
| S10_T100k1 | 2 | all | 400 | 0.0221 | 0.0010 |
| S10_T100k1 | 2 | inside_trained_range | 354 | 0.0223 | 0.0010 |
| S10_T100k1 | 2 | outside_trained_range | 46 | 0.0198 | 0.0038 |
| S10_T100k1 | 4 | all | 400 | 0.0229 | 0.0010 |
| S10_T100k1 | 4 | inside_trained_range | 367 | 0.0229 | 0.0010 |
| S10_T100k1 | 4 | outside_trained_range | 33 | 0.0226 | 0.0046 |
| S10_T100k1 | 8 | all | 400 | 0.0237 | 0.0012 |
| S10_T100k1 | 8 | inside_trained_range | 365 | 0.0237 | 0.0012 |
| S10_T100k1 | 8 | outside_trained_range | 35 | 0.0240 | 0.0047 |
| S10_T100k1 | 16 | all | 400 | 0.0244 | 0.0011 |
| S10_T100k1 | 16 | inside_trained_range | 368 | 0.0246 | 0.0011 |
| S10_T100k1 | 16 | outside_trained_range | 32 | 0.0212 | 0.0034 |
| S160_T100k1 | 2 | all | 400 | 0.0251 | 0.0043 |
| S160_T100k1 | 2 | inside_trained_range | 54 | 0.0222 | 0.0014 |
| S160_T100k1 | 2 | outside_trained_range | 346 | 0.0260 | 0.0091 |
| S160_T100k1 | 4 | all | 400 | 0.0286 | 0.0047 |
| S160_T100k1 | 4 | inside_trained_range | 60 | 0.0241 | 0.0022 |
| S160_T100k1 | 4 | outside_trained_range | 340 | 0.0303 | 0.0111 |
| S160_T100k1 | 8 | all | 400 | 0.0290 | 0.0045 |
| S160_T100k1 | 8 | inside_trained_range | 74 | 0.0252 | 0.0021 |
| S160_T100k1 | 8 | outside_trained_range | 326 | 0.0307 | 0.0108 |
| S160_T100k1 | 16 | all | 400 | 0.0286 | 0.0047 |
| S160_T100k1 | 16 | inside_trained_range | 62 | 0.0246 | 0.0017 |
| S160_T100k1 | 16 | outside_trained_range | 338 | 0.0302 | 0.0110 |
| S40_T100k1 | 2 | all | 400 | 0.0251 | 0.0026 |
| S40_T100k1 | 2 | inside_trained_range | 150 | 0.0237 | 0.0014 |
| S40_T100k1 | 2 | outside_trained_range | 250 | 0.0264 | 0.0075 |
| S40_T100k1 | 4 | all | 400 | 0.0267 | 0.0026 |
| S40_T100k1 | 4 | inside_trained_range | 159 | 0.0250 | 0.0015 |
| S40_T100k1 | 4 | outside_trained_range | 241 | 0.0284 | 0.0079 |
| S40_T100k1 | 8 | all | 400 | 0.0264 | 0.0021 |
| S40_T100k1 | 8 | inside_trained_range | 180 | 0.0247 | 0.0013 |
| S40_T100k1 | 8 | outside_trained_range | 220 | 0.0287 | 0.0088 |
| S40_T100k1 | 16 | all | 400 | 0.0254 | 0.0026 |
| S40_T100k1 | 16 | inside_trained_range | 164 | 0.0243 | 0.0016 |
| S40_T100k1 | 16 | outside_trained_range | 236 | 0.0267 | 0.0077 |
| S640_T100k1 | 2 | all | 400 | 0.0331 | 0.0080 |
| S640_T100k1 | 2 | inside_trained_range | 18 | 0.0240 | 0.0013 |
| S640_T100k1 | 2 | outside_trained_range | 382 | 0.0344 | 0.0171 |
| S640_T100k1 | 4 | all | 400 | 0.0301 | 0.0065 |
| S640_T100k1 | 4 | inside_trained_range | 19 | 0.0237 | 0.0012 |
| S640_T100k1 | 4 | outside_trained_range | 381 | 0.0313 | 0.0152 |
| S640_T100k1 | 8 | all | 400 | 0.0338 | 0.0081 |
| S640_T100k1 | 8 | inside_trained_range | 9 | 0.0191 | 0.0007 |
| S640_T100k1 | 8 | outside_trained_range | 391 | 0.0352 | 0.0166 |
| S640_T100k1 | 16 | all | 400 | 0.0337 | 0.0087 |
| S640_T100k1 | 16 | inside_trained_range | 15 | 0.0249 | 0.0019 |
| S640_T100k1 | 16 | outside_trained_range | 385 | 0.0348 | 0.0158 |

Share of sampled pairs outside 149's trained distance range (frozen zone): S10_T100k1 11.5 %, S160_T100k1 86.5 %, S40_T100k1 62.5 %, S640_T100k1 95.5 %.
Tool's parts file against the pinned train_parts.bin: 1464 parts vs 1464 pinned; count equal True; bytes (count and order) equal True.

## GPU batch timing (torch on CUDA; transfers and read-back included; reported only)

| batch | per call (us, median) | per item (us) |
|---:|---:|---:|
| 1 | 391.1 | 391.05 |
| 4 | 450.7 | 112.68 |
| 16 | 733.8 | 45.86 |
| 64 | 1959.0 | 30.61 |

## Read-out (go / stop)

**GO**: go if, in the single-mesh scenes at the frozen setting, the shared cache's hit rate rises with the copy count and its network calls per frame are below the per-object arm's at every copy count.
- hit rate rises with the copy count: yes.
- shared calls per frame below per-object at every copy count: yes.
- single-mesh settings (of 48) where the same pattern holds: 26. Reported for information; the read-out uses the frozen setting only.

## What the count does not cover

- A copy hidden behind a different object: the scene's own depth test, not counted here.
- Frame time: no time is claimed. The GPU rows are per call and per item only.
- Copies moved and rotated (uniform scale in principle only); no stretch, no deformation.
- Holes: a sample of hits (400 per single-mesh scene and zone); the truth is the mesh alone (idea 149's tool), not the scene with other objects; the sample is at unbounded capacity only.

A passing validity gate means the count is valid. It never means that a method wins.

Choice: 12 of the 12 settings at leave scale 1.0 keep the zone at the nearest occupied shell at z0 (the rule); the nearest occupied shell at S640 is 0 (lower edge 1.00 units). The choice uses leave scale 1.0 only, like the fixed zones.

## Distance-aware zone

Shared model, shells 2.0, unbounded capacity, every path pooled per scene. Fixed zones 2 and 16 degrees are read from the first count (not recomputed). Best = lod d0=2 p=1 zmax=32 L=1 (fewest shared calls per frame at S640 with the zone at the nearest occupied shell still 2 degrees; ties to the smaller zmax).

| scene | arm | hit rate | network calls per frame | share of frames with no call | entries (mean per path) | cache MB (mean per path) |
|---|---|---:|---:|---:|---:|---:|
| S10 | fixed zone 2 degrees L=1 | 92.0 % | 0.38 | 75.5 % | 164 | 0.08 |
| S10 | fixed zone 16 degrees L=1 | 97.1 % | 0.14 | 94.3 % | 71 | 0.03 |
| S10 | best distance-aware (lod d0=2 p=1 zmax=32 L=1) | 92.9 % | 0.33 | 78.5 % | 148 | 0.07 |
| S10_T100k1 | fixed zone 2 degrees L=1 | 92.1 % | 0.34 | 77.6 % | 145 | 0.03 |
| S10_T100k1 | fixed zone 16 degrees L=1 | 97.4 % | 0.11 | 94.6 % | 49 | 0.01 |
| S10_T100k1 | best distance-aware (lod d0=2 p=1 zmax=32 L=1) | 94.0 % | 0.26 | 82.9 % | 112 | 0.02 |
| S160 | fixed zone 2 degrees L=1 | 96.7 % | 1.55 | 63.4 % | 798 | 0.38 |
| S160 | fixed zone 16 degrees L=1 | 98.0 % | 0.93 | 88.1 % | 433 | 0.20 |
| S160 | best distance-aware (lod d0=2 p=1 zmax=32 L=1) | 97.5 % | 1.18 | 73.3 % | 569 | 0.28 |
| S160_T100k1 | fixed zone 2 degrees L=1 | 97.1 % | 1.29 | 64.7 % | 567 | 0.10 |
| S160_T100k1 | fixed zone 16 degrees L=1 | 98.5 % | 0.61 | 88.7 % | 134 | 0.02 |
| S160_T100k1 | best distance-aware (lod d0=2 p=1 zmax=32 L=1) | 98.2 % | 0.74 | 79.3 % | 204 | 0.04 |
| S40 | fixed zone 2 degrees L=1 | 95.8 % | 0.70 | 68.5 % | 327 | 0.15 |
| S40 | fixed zone 16 degrees L=1 | 98.0 % | 0.34 | 91.8 % | 175 | 0.08 |
| S40 | best distance-aware (lod d0=2 p=1 zmax=32 L=1) | 96.7 % | 0.55 | 76.7 % | 264 | 0.13 |
| S40_T100k1 | fixed zone 2 degrees L=1 | 96.0 % | 0.64 | 70.1 % | 287 | 0.05 |
| S40_T100k1 | fixed zone 16 degrees L=1 | 98.4 % | 0.26 | 92.0 % | 87 | 0.02 |
| S40_T100k1 | best distance-aware (lod d0=2 p=1 zmax=32 L=1) | 97.5 % | 0.40 | 82.2 % | 161 | 0.03 |
| S640_T100k1 | fixed zone 2 degrees L=1 | 98.1 % | 3.17 | 54.1 % | 976 | 0.18 |
| S640_T100k1 | fixed zone 16 degrees L=1 | 98.7 % | 1.62 | 86.9 % | 171 | 0.03 |
| S640_T100k1 | best distance-aware (lod d0=2 p=1 zmax=32 L=1) | 98.7 % | 1.62 | 78.4 % | 222 | 0.04 |

At S640 the best distance-aware setting needs 1.62 network calls per frame against 3.17 for the fixed 2 degree zone (48.8 % fewer), with a hit rate of 98.7 % against 98.1 %.

Distribution of copies by distance shell and the zone each shell gets (S640, best setting and zone 2):

- shell 0 (lower edge 1.00 units): 0.0 % of kept copies, zone 2 degrees (fixed 2 degrees: 2).
- shell 1 (lower edge 1.41 units): 0.1 % of kept copies, zone 2 degrees (fixed 2 degrees: 2).
- shell 2 (lower edge 2.00 units): 0.3 % of kept copies, zone 2 degrees (fixed 2 degrees: 2).
- shell 3 (lower edge 2.83 units): 0.5 % of kept copies, zone 2.82843 degrees (fixed 2 degrees: 2).
- shell 4 (lower edge 4.00 units): 0.9 % of kept copies, zone 4 degrees (fixed 2 degrees: 2).
- shell 5 (lower edge 5.66 units): 1.7 % of kept copies, zone 5.65685 degrees (fixed 2 degrees: 2).
- shell 6 (lower edge 8.00 units): 3.3 % of kept copies, zone 8 degrees (fixed 2 degrees: 2).
- shell 7 (lower edge 11.31 units): 6.6 % of kept copies, zone 11.3137 degrees (fixed 2 degrees: 2).
- shell 8 (lower edge 16.00 units): 12.4 % of kept copies, zone 16 degrees (fixed 2 degrees: 2).
- shell 9 (lower edge 22.63 units): 21.9 % of kept copies, zone 22.6274 degrees (fixed 2 degrees: 2).
- shell 10 (lower edge 32.00 units): 22.3 % of kept copies, zone 32 degrees (fixed 2 degrees: 2).
- shell 11 (lower edge 45.25 units): 19.1 % of kept copies, zone 32 degrees (fixed 2 degrees: 2).
- shell 12 (lower edge 64.00 units): 11.1 % of kept copies, zone 32 degrees (fixed 2 degrees: 2).

What this does not say: no frame time; uniform scale only, no stretch, no deformation; the cache stops at the mask, and the network was trained for 1.6 to 9.5 units.

## Inference budget with priority by screen size

Shared model. Per frame at most B network answers; misses ranked by screen size (largest first). Unanswered misses are served stale (held entry) or unculled (no mask). Budget none = the unbudgeted run of the same setting. Stale frames count kept frames only (frames in which the copy is in view).

| scene | arm | budget | answered calls per frame (max) | fresh share | answered this frame share | stale share | unculled share | stale angle mean / p95 (deg) | stale frames mean / p95 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| S160_T100k1 | fixed zone 2 L=1 | 1 | 0.71 (1) | 57.2 % | 1.6 % | 26.0 % | 15.2 % | 94.25 / 168.13 | 34.17 / 110.00 |
| S160_T100k1 | fixed zone 2 L=1 | 16 | 1.28 (16) | 95.0 % | 2.8 % | 1.6 % | 0.5 % | 75.57 / 166.12 | 1.81 / 4.00 |
| S160_T100k1 | fixed zone 2 L=1 | 4 | 1.21 (4) | 85.9 % | 2.7 % | 8.6 % | 2.7 % | 80.42 / 166.61 | 6.65 / 19.00 |
| S160_T100k1 | fixed zone 2 L=1 | none | 1.29 (106) | 97.1 % | 2.9 % | 0.0 % | 0.0 % | 0.00 / 0.00 | 0.00 / 0.00 |
| S160_T100k1 | lod d0=2 p=1 zmax=32 L=1 | 1 | 0.53 (1) | 73.7 % | 1.2 % | 15.6 % | 9.4 % | 97.65 / 167.28 | 16.37 / 49.00 |
| S160_T100k1 | lod d0=2 p=1 zmax=32 L=1 | 16 | 0.73 (16) | 97.4 % | 1.8 % | 0.5 % | 0.3 % | 77.51 / 164.36 | 1.26 / 2.00 |
| S160_T100k1 | lod d0=2 p=1 zmax=32 L=1 | 4 | 0.73 (4) | 93.2 % | 1.7 % | 3.3 % | 1.7 % | 81.16 / 165.92 | 3.50 / 8.00 |
| S160_T100k1 | lod d0=2 p=1 zmax=32 L=1 | none | 0.74 (69) | 98.2 % | 1.8 % | 0.0 % | 0.0 % | 0.00 / 0.00 | 0.00 / 0.00 |
| S640_T100k1 | fixed zone 2 L=1 | 1 | 0.89 (1) | 27.3 % | 0.5 % | 15.7 % | 56.5 % | 100.49 / 172.18 | 50.32 / 149.00 |
| S640_T100k1 | fixed zone 2 L=1 | 16 | 3.09 (16) | 90.4 % | 1.9 % | 4.7 % | 3.0 % | 66.39 / 166.07 | 5.28 / 15.00 |
| S640_T100k1 | fixed zone 2 L=1 | 4 | 2.13 (4) | 69.1 % | 1.3 % | 16.6 % | 13.0 % | 87.70 / 169.89 | 19.64 / 54.00 |
| S640_T100k1 | fixed zone 2 L=1 | none | 3.17 (428) | 98.1 % | 1.9 % | 0.0 % | 0.0 % | 0.00 / 0.00 | 0.00 / 0.00 |
| S640_T100k1 | lod d0=2 p=1 zmax=32 L=1 | 1 | 0.66 (1) | 55.5 % | 0.5 % | 15.8 % | 28.2 % | 98.59 / 171.48 | 34.63 / 104.00 |
| S640_T100k1 | lod d0=2 p=1 zmax=32 L=1 | 16 | 1.51 (16) | 95.7 % | 1.3 % | 1.7 % | 1.3 % | 78.06 / 167.71 | 2.11 / 5.00 |
| S640_T100k1 | lod d0=2 p=1 zmax=32 L=1 | 4 | 1.33 (4) | 83.8 % | 1.1 % | 9.1 % | 6.0 % | 79.83 / 168.91 | 11.11 / 35.00 |
| S640_T100k1 | lod d0=2 p=1 zmax=32 L=1 | none | 1.62 (256) | 98.7 % | 1.3 % | 0.0 % | 0.0 % | 0.00 / 0.00 | 0.00 / 0.00 |

At S640 with 4 answers per frame, the best distance-aware setting serves 83.8 % of its lookups fresh (unbudgeted: 98.7 %; fixed zone 2 unbudgeted: 98.1 %), with 9.1 % stale and 6.0 % unculled.
Fresh 83.8 % + answered this frame 1.1 % + stale 9.1 % + unculled 6.0 % = 100.0 %; an answered miss gets a fresh mask in the same frame.

Priority by distance at S640 (best setting, budget 4): fresh share by distance shell, near first:

- shell 0 (lower edge 1.00 units): 134 lookups, fresh 79.9 %, stale 0.0 %, unculled 0.0 %
- shell 1 (lower edge 1.41 units): 517 lookups, fresh 84.9 %, stale 0.0 %, unculled 0.0 %
- shell 2 (lower edge 2.00 units): 2378 lookups, fresh 87.8 %, stale 0.0 %, unculled 0.0 %
- shell 3 (lower edge 2.83 units): 4204 lookups, fresh 94.1 %, stale 0.0 %, unculled 0.0 %
- shell 4 (lower edge 4.00 units): 8352 lookups, fresh 96.8 %, stale 0.0 %, unculled 0.0 %
- shell 5 (lower edge 5.66 units): 15939 lookups, fresh 96.7 %, stale 0.6 %, unculled 0.2 %
- shell 6 (lower edge 8.00 units): 30553 lookups, fresh 96.3 %, stale 1.2 %, unculled 0.7 %
- shell 7 (lower edge 11.31 units): 61144 lookups, fresh 95.8 %, stale 1.6 %, unculled 1.3 %
- shell 8 (lower edge 16.00 units): 115150 lookups, fresh 94.0 %, stale 2.9 %, unculled 2.0 %
- shell 9 (lower edge 22.63 units): 203224 lookups, fresh 90.7 %, stale 5.2 %, unculled 3.0 %
- shell 10 (lower edge 32.00 units): 207072 lookups, fresh 83.5 %, stale 9.8 %, unculled 5.5 %
- shell 11 (lower edge 45.25 units): 177003 lookups, fresh 76.1 %, stale 13.7 %, unculled 9.4 %
- shell 12 (lower edge 64.00 units): 103262 lookups, fresh 57.9 %, stale 23.7 %, unculled 18.0 %

Check: the unbudgeted fixed zone 2 run reproduces the first count's hits and calls: yes, in every scene.

What this does not say: no frame time; uniform scale only, no stretch, no deformation; the network was trained for 1.6 to 9.5 units; a stale mask is the mask of an earlier eye, and its error is not measured here.

## Holes weighted by screen pixels

Single-mesh scenes; served lookups only (fresh and stale; unculled copies carry no mask). Truth: idea 149's tool renders the mesh alone at the copy's actual eye (1024 by 1024 image, 45 degree field), so a pixel is a pixel of that image. Pooled = sum of wrongly hidden pixels over the sum of visible pixels.

| scene | arm | group | pairs | mean wrong share of visible parts | mean wrong share of visible pixels | pooled screen-weighted pixel share | served share of lookups | unculled share |
|---|---|---|---:|---:|---:|---:|---:|---:|
| S160_T100k1 | best_lod | all | 400 | 3.0 % | 1.5 % | 0.5 % | 100.0 % | 0.0 % |
| S160_T100k1 | best_lod | far (above 9.5 units) | 336 | 3.2 % | 1.7 % | 1.1 % | 100.0 % | 0.0 % |
| S160_T100k1 | best_lod | middle (4 to 9.5 units) | 58 | 2.0 % | 0.2 % | 0.2 % | 100.0 % | 0.0 % |
| S160_T100k1 | best_lod | near (under 4 units) | 6 | 3.3 % | 0.1 % | 0.0 % | 100.0 % | 0.0 % |
| S160_T100k1 | best_lod_budget_4 | all | 400 | 4.9 % | 3.3 % | 1.0 % | 98.3 % | 1.7 % |
| S160_T100k1 | best_lod_budget_4 | far (above 9.5 units) | 339 | 5.4 % | 3.8 % | 2.5 % | 98.3 % | 1.7 % |
| S160_T100k1 | best_lod_budget_4 | middle (4 to 9.5 units) | 53 | 2.3 % | 0.3 % | 0.2 % | 98.3 % | 1.7 % |
| S160_T100k1 | best_lod_budget_4 | near (under 4 units) | 8 | 2.8 % | 0.3 % | 0.3 % | 98.3 % | 1.7 % |
| S160_T100k1 | fixed_zone_16 | all | 400 | 3.0 % | 1.4 % | 0.5 % | 100.0 % | 0.0 % |
| S160_T100k1 | fixed_zone_16 | far (above 9.5 units) | 336 | 3.1 % | 1.6 % | 1.1 % | 100.0 % | 0.0 % |
| S160_T100k1 | fixed_zone_16 | middle (4 to 9.5 units) | 58 | 2.1 % | 0.2 % | 0.2 % | 100.0 % | 0.0 % |
| S160_T100k1 | fixed_zone_16 | near (under 4 units) | 6 | 1.9 % | 0.1 % | 0.0 % | 100.0 % | 0.0 % |
| S160_T100k1 | fixed_zone_2 | all | 400 | 2.9 % | 1.4 % | 0.5 % | 100.0 % | 0.0 % |
| S160_T100k1 | fixed_zone_2 | far (above 9.5 units) | 336 | 3.1 % | 1.6 % | 1.1 % | 100.0 % | 0.0 % |
| S160_T100k1 | fixed_zone_2 | middle (4 to 9.5 units) | 58 | 2.0 % | 0.2 % | 0.2 % | 100.0 % | 0.0 % |
| S160_T100k1 | fixed_zone_2 | near (under 4 units) | 6 | 3.4 % | 0.1 % | 0.0 % | 100.0 % | 0.0 % |
| S640_T100k1 | best_lod | all | 400 | 4.3 % | 3.3 % | 0.7 % | 100.0 % | 0.0 % |
| S640_T100k1 | best_lod | far (above 9.5 units) | 378 | 4.4 % | 3.5 % | 1.8 % | 100.0 % | 0.0 % |
| S640_T100k1 | best_lod | middle (4 to 9.5 units) | 15 | 2.7 % | 0.4 % | 0.3 % | 100.0 % | 0.0 % |
| S640_T100k1 | best_lod | near (under 4 units) | 7 | 2.8 % | 0.2 % | 0.1 % | 100.0 % | 0.0 % |
| S640_T100k1 | best_lod_budget_4 | all | 400 | 6.9 % | 5.7 % | 1.4 % | 94.0 % | 6.0 % |
| S640_T100k1 | best_lod_budget_4 | far (above 9.5 units) | 384 | 7.1 % | 5.9 % | 4.2 % | 94.0 % | 6.0 % |
| S640_T100k1 | best_lod_budget_4 | middle (4 to 9.5 units) | 11 | 2.6 % | 0.3 % | 0.2 % | 94.0 % | 6.0 % |
| S640_T100k1 | best_lod_budget_4 | near (under 4 units) | 5 | 2.9 % | 0.1 % | 0.1 % | 94.0 % | 6.0 % |
| S640_T100k1 | fixed_zone_16 | all | 400 | 4.2 % | 3.2 % | 0.7 % | 100.0 % | 0.0 % |
| S640_T100k1 | fixed_zone_16 | far (above 9.5 units) | 378 | 4.3 % | 3.4 % | 1.8 % | 100.0 % | 0.0 % |
| S640_T100k1 | fixed_zone_16 | middle (4 to 9.5 units) | 15 | 3.0 % | 0.4 % | 0.3 % | 100.0 % | 0.0 % |
| S640_T100k1 | fixed_zone_16 | near (under 4 units) | 7 | 3.0 % | 0.2 % | 0.1 % | 100.0 % | 0.0 % |
| S640_T100k1 | fixed_zone_2 | all | 400 | 4.1 % | 3.1 % | 0.6 % | 100.0 % | 0.0 % |
| S640_T100k1 | fixed_zone_2 | far (above 9.5 units) | 378 | 4.2 % | 3.3 % | 1.7 % | 100.0 % | 0.0 % |
| S640_T100k1 | fixed_zone_2 | middle (4 to 9.5 units) | 15 | 2.6 % | 0.4 % | 0.3 % | 100.0 % | 0.0 % |
| S640_T100k1 | fixed_zone_2 | near (under 4 units) | 7 | 2.9 % | 0.2 % | 0.1 % | 100.0 % | 0.0 % |

At S640, the pooled screen-weighted share of wrongly hidden pixels is 1.4 % with a budget of 4 answers per frame, against 0.6 % for the fixed 2 degree zone, against 0.7 % unbudgeted for the best setting.

What this does not say: no frame time; uniform scale only, no stretch, no deformation; the sample is 400 served lookups per arm and scene (unculled lookups are not in the pooled figure, their share is reported); the network was trained for 1.6 to 9.5 units, and the near band below 4 units and the far band above 9.5 units are reported as they are.
