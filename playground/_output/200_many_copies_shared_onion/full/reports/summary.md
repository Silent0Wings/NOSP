# Idea 200 summary (full run): many copies, one shared onion cache (step 1, the count)

MEASUREMENT ONLY. PASS means the count is valid, never a win.

**Validity (gate, deciding): PASS.** every run must satisfy pins_match == 1 and finished == 1 and lookups_equal_kept == 1 and hit_rate_in_unit == 1: 6048/6048 pass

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
| 1 | 683.5 | 683.50 |
| 4 | 471.4 | 117.85 |
| 16 | 792.1 | 49.51 |
| 64 | 2120.8 | 33.14 |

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
