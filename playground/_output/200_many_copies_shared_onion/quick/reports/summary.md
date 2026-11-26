# Idea 200 summary (quick run): many copies, one shared onion cache (step 1, the count)

MEASUREMENT ONLY. PASS means the count is valid, never a win.

**Validity (gate, deciding): PASS.** every run must satisfy pins_match == 1 and finished == 1 and lookups_equal_kept == 1 and hit_rate_in_unit == 1 and answered_within_budget == 1 and split_identity == 1: 608/608 pass

**Scope.** Copies moved, rotated and uniformly scaled in principle; no stretch, no deformation, and idea 166's scene has no scaling at all. Camera paths from idea 166 (S640: built by 166's build_paths on the S640 layout). Frustum 45 degrees, near 0.1, far 4000, square. The count stops at the cache: a copy hidden behind another object is the scene's own depth test and is not counted here. No frame time is claimed. Per-object is one cache per scene object: the same key, ball, capacity and eviction rule as the shared cache, so the only difference is who shares it. Ideas 167 and 171 use other slot rules (64 direct-mapped slots; 4 ring anchors).

## Headline: hit rate of the shared cache against the number of copies (frozen setting: zone 2, shells 2.0, leave 1.0, capacity none)

Single-mesh scenes (every copy T100k_1). Hit rate and network calls per frame are totals over the 9 paths. Copy counts differ in their paths, so the rise with copies alone can be geometry; the gap below is the like-for-like comparison.

| copies | shared hit rate | per-object hit rate | gap (shared minus per-object) | shared calls per frame | per-object calls per frame | gap in calls per frame | shared cache (MB) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 0.949 | 0.948 | 0.001 | 0.15 | 0.15 | -0.00 | 0.01 |

## Gap per scene and setting (shared minus per-object)

Mean over all settings of each scene, with the range. Every setting is in `reports/gaps.csv` and `reports/summary.json`.

| scene | settings | mean gap in hit rate | min gap | max gap | mean gap in calls per frame | min | max |
|---|---:|---:|---:|---:|---:|---:|---:|
| S10 | 48 | -0.000 | -0.000 | 0.000 | 0.00 | 0.00 | 0.00 |
| S10_T100k1 | 48 | 0.001 | -0.000 | 0.003 | -0.00 | -0.01 | 0.00 |

## Holes: visible parts served hidden from a stored entry (sampled; reported, not gated)

The mask the cache would serve (the network at the stored eye, majority of 3 seeds, CUDA) against idea 149's tool at the actual eye. Shared cache, unbounded capacity, shells 2.0, leave scale 1.0. Share = wrongly hidden / visible parts. 'Outside' = the actual eye lies outside 149's trained distance range.

| scene | zone (deg) | group | pairs | wrong share of visible parts | wrong share of visible pixels |
|---|---:|---|---:|---:|---:|
| S10_T100k1 | 2 | all | 40 | 0.0244 | 0.0010 |
| S10_T100k1 | 2 | inside_trained_range | 39 | 0.0245 | 0.0010 |
| S10_T100k1 | 2 | outside_trained_range | 1 | 0.0110 | 0.0018 |
| S10_T100k1 | 4 | all | 40 | 0.0237 | 0.0009 |
| S10_T100k1 | 4 | inside_trained_range | 38 | 0.0235 | 0.0009 |
| S10_T100k1 | 4 | outside_trained_range | 2 | 0.0385 | 0.0147 |
| S10_T100k1 | 8 | all | 40 | 0.0269 | 0.0010 |
| S10_T100k1 | 8 | inside_trained_range | 36 | 0.0275 | 0.0010 |
| S10_T100k1 | 8 | outside_trained_range | 4 | 0.0081 | 0.0013 |
| S10_T100k1 | 16 | all | 40 | 0.0224 | 0.0010 |
| S10_T100k1 | 16 | inside_trained_range | 40 | 0.0224 | 0.0010 |

Share of sampled pairs outside 149's trained distance range (frozen zone): S10_T100k1 2.5 %.
Tool's parts file against the pinned train_parts.bin: 1464 parts vs 1464 pinned; count equal True; bytes (count and order) equal True.

## GPU batch timing (torch on CUDA; transfers and read-back included; reported only)

| batch | per call (us, median) | per item (us) |
|---:|---:|---:|
| 1 | 396.4 | 396.40 |
| 4 | 448.4 | 112.11 |
| 16 | 737.9 | 46.12 |
| 64 | 1967.2 | 30.74 |

## Read-out (go / stop)

**STOP**: go if, in the single-mesh scenes at the frozen setting, the shared cache's hit rate rises with the copy count and its network calls per frame are below the per-object arm's at every copy count.
- hit rate rises with the copy count: no.
- shared calls per frame below per-object at every copy count: yes.
- single-mesh settings (of 48) where the same pattern holds: 0. Reported for information; the read-out uses the frozen setting only.

## What the count does not cover

- A copy hidden behind a different object: the scene's own depth test, not counted here.
- Frame time: no time is claimed. The GPU rows are per call and per item only.
- Copies moved and rotated (uniform scale in principle only); no stretch, no deformation.
- Holes: a sample of hits (400 per single-mesh scene and zone); the truth is the mesh alone (idea 149's tool), not the scene with other objects; the sample is at unbounded capacity only.

A passing validity gate means the count is valid. It never means that a method wins.

Choice: 12 of the 12 settings at leave scale 1.0 keep the zone at the nearest occupied shell at z0 (the rule); no nearest occupied shell was recorded. The choice uses leave scale 1.0 only, like the fixed zones.

## Distance-aware zone

Shared model, shells 2.0, unbounded capacity, every path pooled per scene. Fixed zones 2 and 16 degrees are read from the first count (not recomputed). Best = lod d0=2 p=1 zmax=16 L=1 (fewest shared calls per frame at S640 with the zone at the nearest occupied shell still 2 degrees; ties to the smaller zmax).

| scene | arm | hit rate | network calls per frame | share of frames with no call | entries (mean per path) | cache MB (mean per path) |
|---|---|---:|---:|---:|---:|---:|
| S10 | fixed zone 2 degrees L=1 | 95.5 % | 0.16 | 89.1 % | 74 | 0.03 |
| S10 | fixed zone 16 degrees L=1 | 98.0 % | 0.07 | 96.9 % | 36 | 0.02 |
| S10 | best distance-aware (lod d0=2 p=1 zmax=16 L=1) | 95.8 % | 0.14 | 90.2 % | 68 | 0.03 |
| S10_T100k1 | fixed zone 2 degrees L=1 | 94.9 % | 0.15 | 89.2 % | 68 | 0.01 |
| S10_T100k1 | fixed zone 16 degrees L=1 | 98.1 % | 0.06 | 97.2 % | 28 | 0.01 |
| S10_T100k1 | best distance-aware (lod d0=2 p=1 zmax=16 L=1) | 95.8 % | 0.12 | 91.4 % | 56 | 0.01 |

Distribution of copies by distance shell and the zone each shell gets (S640, best setting and zone 2):


What this does not say: no frame time; uniform scale only, no stretch, no deformation; the cache stops at the mask, and the network was trained for 1.6 to 9.5 units.

## Inference budget with priority by screen size

Shared model. Per frame at most B network answers; misses ranked by screen size (largest first). Unanswered misses are served stale (held entry) or unculled (no mask). Budget none = the unbudgeted run of the same setting. Stale frames count kept frames only (frames in which the copy is in view).

| scene | arm | budget | answered calls per frame (max) | fresh share | answered this frame share | stale share | unculled share | stale angle mean / p95 (deg) | stale frames mean / p95 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|

Check: the unbudgeted fixed zone 2 run reproduces the first count's hits and calls: yes, in every scene.

What this does not say: no frame time; uniform scale only, no stretch, no deformation; the network was trained for 1.6 to 9.5 units; a stale mask is the mask of an earlier eye, and its error is not measured here.

## Holes weighted by screen pixels

Single-mesh scenes; served lookups only (fresh and stale; unculled copies carry no mask). Truth: idea 149's tool renders the mesh alone at the copy's actual eye (1024 by 1024 image, 45 degree field), so a pixel is a pixel of that image. Pooled = sum of wrongly hidden pixels over the sum of visible pixels.

| scene | arm | group | pairs | mean wrong share of visible parts | mean wrong share of visible pixels | pooled screen-weighted pixel share | served share of lookups | unculled share |
|---|---|---|---:|---:|---:|---:|---:|---:|
| S10_T100k1 | best_lod | all | 40 | 2.2 % | 0.1 % | 0.1 % | 100.0 % | 0.0 % |
| S10_T100k1 | best_lod | middle (4 to 9.5 units) | 14 | 1.5 % | 0.1 % | 0.1 % | 100.0 % | 0.0 % |
| S10_T100k1 | best_lod | near (under 4 units) | 26 | 2.5 % | 0.1 % | 0.1 % | 100.0 % | 0.0 % |
| S10_T100k1 | best_lod_budget_4 | all | 40 | 2.3 % | 0.1 % | 0.1 % | 99.9 % | 0.1 % |
| S10_T100k1 | best_lod_budget_4 | far (above 9.5 units) | 1 | 0.7 % | 0.5 % | 0.5 % | 99.9 % | 0.1 % |
| S10_T100k1 | best_lod_budget_4 | middle (4 to 9.5 units) | 18 | 2.4 % | 0.2 % | 0.2 % | 99.9 % | 0.1 % |
| S10_T100k1 | best_lod_budget_4 | near (under 4 units) | 21 | 2.4 % | 0.1 % | 0.1 % | 99.9 % | 0.1 % |
| S10_T100k1 | fixed_zone_16 | all | 40 | 2.3 % | 0.1 % | 0.1 % | 100.0 % | 0.0 % |
| S10_T100k1 | fixed_zone_16 | middle (4 to 9.5 units) | 14 | 1.5 % | 0.1 % | 0.1 % | 100.0 % | 0.0 % |
| S10_T100k1 | fixed_zone_16 | near (under 4 units) | 26 | 2.7 % | 0.1 % | 0.1 % | 100.0 % | 0.0 % |
| S10_T100k1 | fixed_zone_2 | all | 40 | 2.2 % | 0.1 % | 0.1 % | 100.0 % | 0.0 % |
| S10_T100k1 | fixed_zone_2 | middle (4 to 9.5 units) | 14 | 1.5 % | 0.1 % | 0.1 % | 100.0 % | 0.0 % |
| S10_T100k1 | fixed_zone_2 | near (under 4 units) | 26 | 2.5 % | 0.1 % | 0.1 % | 100.0 % | 0.0 % |

What this does not say: no frame time; uniform scale only, no stretch, no deformation; the sample is 400 served lookups per arm and scene (unculled lookups are not in the pooled figure, their share is reported); the network was trained for 1.6 to 9.5 units, and the near band below 4 units and the far band above 9.5 units are reported as they are.
