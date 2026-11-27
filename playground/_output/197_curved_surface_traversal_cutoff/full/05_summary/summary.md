# Idea 197, step 1: the count (full run)

Untimed, CPU only. No network is trained. No timing claim.

**Verdict line: GO.** the oracle saves at least 5 % on at least 4 meshes in held, wide; the cutoff at the declared pair saves at least 5 % on 5 of 5 meshes in wide (needs 4)

For view set held (pooled over 5 meshes, cutoff at seed 1337): 100.0 % of the cutoff's saved weighted tests come from rays that miss the mesh, and rays that hit save 0.0 %; for the oracle, 99.5 % come from misses and rays that hit save 0.2 %.
For view set wide (pooled over 5 meshes, cutoff at seed 1337): 100.0 % of the cutoff's saved weighted tests come from rays that miss the mesh, and rays that hit save 0.0 %; for the oracle, 99.9 % come from misses and rays that hit save 0.1 %.

Stop rule: weighted tests = 1.0 x box + 1.2 x triangle tests; threshold 5 %; at least 4 of 5 meshes; the oracle first, then the cutoff at the declared pair (16 tiles of 16 px, margin 1 cell radius) in the view set with the most passing meshes (wide). A mesh's cutoff saving is the lowest of its model seeds.

Limit of the cutoff arm (fixed before any run): per tile, the largest of |centroid - eye| + r x (1 + margin) over the kept cells touching the tile; a tile touched by no kept cell gets 0.

## View set held (fov scale 1)

| mesh | oracle saving | cutoff saving (min of seeds) | none: box, tri per ray | miss share |
|---|---:|---:|---|---:|
| armadillo | 29.6 % | 12.4 % | 3.82, 0.25 | 96.1 % |
| happy_buddha | 27.3 % | 16.6 % | 3.55, 0.25 | 96.2 % |
| lucy_2m5 | 34.4 % | 4.0 % | 2.92, 0.15 | 97.7 % |
| thai_statue_2m5 | 32.3 % | 8.4 % | 3.01, 0.19 | 97.2 % |
| dragon_res1 | 23.0 % | 13.9 % | 4.62, 0.32 | 95.5 % |

Per seed, cutoff at the declared pair (hit and miss split per ray: box and triangle tests, none to cutoff):

| mesh | seed | saving | hits lost (share of hit rays) | hits changed | visible cells lost (median share) | hit: box | hit: tri | miss: box | miss: tri |
|---|---|---:|---:|---:|---:|---|---|---|---|
| armadillo | 1337 | 12.4 % | 0.000 % | 0 | 0.0 % | 49.06 to 49.06 | 5.91 to 5.91 | 2.00 to 1.47 | 0.02 to 0.02 |
| armadillo | 2024 | 12.4 % | 0.000 % | 0 | 0.0 % | 49.06 to 49.06 | 5.91 to 5.91 | 2.00 to 1.47 | 0.02 to 0.02 |
| armadillo | 7 | 12.4 % | 0.000 % | 0 | 0.0 % | 49.06 to 49.06 | 5.91 to 5.91 | 2.00 to 1.47 | 0.02 to 0.02 |
| happy_buddha | 1337 | 17.0 % | 0.000 % | 0 | 0.0 % | 56.89 to 56.89 | 6.41 to 6.41 | 1.48 to 0.83 | 0.01 to 0.01 |
| happy_buddha | 2024 | 17.2 % | 0.000 % | 0 | 0.0 % | 56.89 to 56.89 | 6.41 to 6.41 | 1.48 to 0.83 | 0.01 to 0.01 |
| happy_buddha | 7 | 16.6 % | 0.000 % | 0 | 0.0 % | 56.89 to 56.89 | 6.41 to 6.41 | 1.48 to 0.83 | 0.01 to 0.01 |
| lucy_2m5 | 1337 | 4.1 % | 0.000 % | 0 | 0.0 % | 58.65 to 58.65 | 6.12 to 6.12 | 1.54 to 1.41 | 0.00 to 0.00 |
| lucy_2m5 | 2024 | 4.1 % | 0.000 % | 0 | 0.0 % | 58.65 to 58.65 | 6.12 to 6.12 | 1.54 to 1.43 | 0.00 to 0.00 |
| lucy_2m5 | 7 | 4.0 % | 0.000 % | 0 | 0.0 % | 58.65 to 58.65 | 6.12 to 6.12 | 1.54 to 1.41 | 0.00 to 0.00 |
| thai_statue_2m5 | 1337 | 8.4 % | 0.000 % | 0 | 0.0 % | 58.58 to 58.58 | 6.65 to 6.65 | 1.41 to 1.18 | 0.00 to 0.00 |
| thai_statue_2m5 | 2024 | 8.4 % | 0.000 % | 0 | 0.0 % | 58.58 to 58.58 | 6.65 to 6.65 | 1.41 to 1.18 | 0.00 to 0.00 |
| thai_statue_2m5 | 7 | 8.5 % | 0.000 % | 0 | 0.0 % | 58.58 to 58.58 | 6.65 to 6.65 | 1.41 to 1.16 | 0.00 to 0.00 |
| dragon_res1 | 1337 | 13.9 % | 0.000 % | 0 | 0.0 % | 57.41 to 57.41 | 6.38 to 6.38 | 1.89 to 1.17 | 0.02 to 0.02 |
| dragon_res1 | 2024 | 14.0 % | 0.000 % | 0 | 0.0 % | 57.41 to 57.41 | 6.38 to 6.38 | 1.89 to 1.17 | 0.02 to 0.02 |
| dragon_res1 | 7 | 14.0 % | 0.000 % | 0 | 0.0 % | 57.41 to 57.41 | 6.38 to 6.38 | 1.89 to 1.17 | 0.02 to 0.02 |

## View set wide (fov scale 2)

| mesh | oracle saving | cutoff saving (min of seeds) | none: box, tri per ray | miss share |
|---|---:|---:|---|---:|
| armadillo | 65.3 % | 58.3 % | 1.48, 0.04 | 99.3 % |
| happy_buddha | 65.9 % | 60.7 % | 1.44, 0.04 | 99.3 % |
| lucy_2m5 | 72.7 % | 57.6 % | 1.33, 0.03 | 99.6 % |
| thai_statue_2m5 | 70.6 % | 60.5 % | 1.35, 0.03 | 99.5 % |
| dragon_res1 | 59.5 % | 55.2 % | 1.62, 0.06 | 99.2 % |

Per seed, cutoff at the declared pair (hit and miss split per ray: box and triangle tests, none to cutoff):

| mesh | seed | saving | hits lost (share of hit rays) | hits changed | visible cells lost (median share) | hit: box | hit: tri | miss: box | miss: tri |
|---|---|---:|---:|---:|---:|---|---|---|---|
| armadillo | 1337 | 58.3 % | 0.000 % | 0 | 0.0 % | 49.37 to 49.37 | 5.88 to 5.88 | 1.17 to 0.26 | 0.00 to 0.00 |
| armadillo | 2024 | 58.3 % | 0.000 % | 0 | 0.0 % | 49.37 to 49.37 | 5.88 to 5.88 | 1.17 to 0.26 | 0.00 to 0.00 |
| armadillo | 7 | 58.3 % | 0.000 % | 0 | 0.0 % | 49.37 to 49.37 | 5.88 to 5.88 | 1.17 to 0.26 | 0.00 to 0.00 |
| happy_buddha | 1337 | 60.9 % | 0.000 % | 0 | 0.0 % | 56.61 to 56.61 | 6.36 to 6.36 | 1.08 to 0.16 | 0.00 to 0.00 |
| happy_buddha | 2024 | 60.9 % | 0.000 % | 0 | 0.0 % | 56.61 to 56.61 | 6.36 to 6.36 | 1.08 to 0.16 | 0.00 to 0.00 |
| happy_buddha | 7 | 60.7 % | 0.000 % | 0 | 0.0 % | 56.61 to 56.61 | 6.36 to 6.36 | 1.08 to 0.16 | 0.00 to 0.00 |
| lucy_2m5 | 1337 | 58.0 % | 0.000 % | 0 | 0.0 % | 58.74 to 58.74 | 6.03 to 6.03 | 1.09 to 0.30 | 0.00 to 0.00 |
| lucy_2m5 | 2024 | 57.8 % | 0.000 % | 0 | 0.0 % | 58.74 to 58.74 | 6.03 to 6.03 | 1.09 to 0.30 | 0.00 to 0.00 |
| lucy_2m5 | 7 | 57.6 % | 0.000 % | 0 | 0.0 % | 58.74 to 58.74 | 6.03 to 6.03 | 1.09 to 0.30 | 0.00 to 0.00 |
| thai_statue_2m5 | 1337 | 60.5 % | 0.000 % | 0 | 0.0 % | 58.80 to 58.80 | 6.74 to 6.74 | 1.07 to 0.22 | 0.00 to 0.00 |
| thai_statue_2m5 | 2024 | 60.5 % | 0.000 % | 0 | 0.0 % | 58.80 to 58.80 | 6.74 to 6.74 | 1.07 to 0.22 | 0.00 to 0.00 |
| thai_statue_2m5 | 7 | 60.6 % | 0.000 % | 0 | 0.0 % | 58.80 to 58.80 | 6.74 to 6.74 | 1.07 to 0.22 | 0.00 to 0.00 |
| dragon_res1 | 1337 | 55.2 % | 0.000 % | 0 | 0.0 % | 57.27 to 57.27 | 6.31 to 6.31 | 1.14 to 0.21 | 0.00 to 0.00 |
| dragon_res1 | 2024 | 55.2 % | 0.000 % | 0 | 0.0 % | 57.27 to 57.27 | 6.31 to 6.31 | 1.14 to 0.21 | 0.00 to 0.00 |
| dragon_res1 | 7 | 55.2 % | 0.000 % | 0 | 0.0 % | 57.27 to 57.27 | 6.31 to 6.31 | 1.14 to 0.21 | 0.00 to 0.00 |

## Control: the same tile limit without the learned surface (an added arm, decided in the owner's absence 2026-11-27; reported beside the rule, never part of it)

the learned surface adds at least 5 points over the control on 0 of 5 meshes (held) and 0 of 5 (wide); the learned surface adds nothing clear over a plain tile mask for ray traversal.

View set held:

| mesh | cutoff saving (min of seeds) | control saving | difference (points) |
|---|---:|---:|---:|
| armadillo | 12.4 % | 12.4 % | 0.0 |
| happy_buddha | 16.6 % | 15.1 % | 1.5 |
| lucy_2m5 | 4.0 % | 4.0 % | 0.0 |
| thai_statue_2m5 | 8.4 % | 8.2 % | 0.2 |
| dragon_res1 | 13.9 % | 13.5 % | 0.4 |

View set wide:

| mesh | cutoff saving (min of seeds) | control saving | difference (points) |
|---|---:|---:|---:|
| armadillo | 58.3 % | 58.3 % | 0.0 |
| happy_buddha | 60.7 % | 60.3 % | 0.3 |
| lucy_2m5 | 57.6 % | 57.6 % | 0.0 |
| thai_statue_2m5 | 60.5 % | 60.4 % | 0.1 |
| dragon_res1 | 55.2 % | 55.2 % | 0.0 |

## Sweep (seed 1337, reported only, never a verdict)

| view set | mesh | T16 m1 | T32 m0.5 | T32 m1 | T32 m2 | T16 m0.5 | T16 m2 | T8 m0.5 | T8 m1 | T8 m2 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| held | armadillo | 12.4 % | 13.4 % | 13.4 % | 13.4 % | 12.4 % | 12.4 % | 10.2 % | 10.2 % | 10.2 % |
| held | happy_buddha | 17.0 % | 17.6 % | 17.6 % | 17.6 % | 17.0 % | 17.0 % | 15.2 % | 15.2 % | 15.2 % |
| held | lucy_2m5 | 4.1 % | 5.4 % | 5.4 % | 5.4 % | 4.1 % | 4.1 % | 3.9 % | 3.9 % | 3.9 % |
| held | thai_statue_2m5 | 8.4 % | 8.9 % | 8.9 % | 8.9 % | 8.4 % | 8.4 % | 3.8 % | 3.8 % | 3.8 % |
| held | dragon_res1 | 13.9 % | 14.8 % | 14.8 % | 14.8 % | 13.9 % | 13.9 % | 12.5 % | 12.5 % | 12.5 % |
| wide | armadillo | 58.3 % | 59.6 % | 59.6 % | 59.6 % | 58.3 % | 58.3 % | 54.8 % | 54.8 % | 54.8 % |
| wide | happy_buddha | 60.9 % | 62.2 % | 62.2 % | 62.2 % | 60.9 % | 60.9 % | 59.2 % | 59.2 % | 59.2 % |
| wide | lucy_2m5 | 58.0 % | 59.9 % | 59.9 % | 59.9 % | 58.0 % | 58.0 % | 53.7 % | 53.7 % | 53.7 % |
| wide | thai_statue_2m5 | 60.5 % | 61.7 % | 61.7 % | 61.7 % | 60.5 % | 60.5 % | 55.7 % | 55.7 % | 55.7 % |
| wide | dragon_res1 | 55.2 % | 56.0 % | 56.0 % | 56.0 % | 55.2 % | 55.2 % | 55.0 % | 55.0 % | 55.0 % |

## Seconds per stage (wall time of the stage, not a timing claim)

- source: 0.268 s
- tool: 0.022 s
- limits: 375.805 s
- count: 40.445 s

Scope: idea 183's held views (and wide views, fov doubled); the field's kept cells as 183 cuts them (f >= tau, outside the trained shells everything is kept), scored here in float64 on the CPU; the tree is one bvh-index build (bucket 4) over every triangle.

## Shadow rays (added 2026-11-27 on the owner's word; the count rule is unchanged; separate verdicts per light kind; the primary verdict above stays as it is)

Weighted tests = 1.0 x box + 1.2 x triangle tests per shadow ray; saving against any_hit_no_limit (median over views, lights of the kind pooled; a learned mesh value is the lowest of its seeds). False shadows are shown as a share of the lit rays and of the declared rays: a saving with false shadows is not free. Back-facing hit points are not counted in any arm.

**Shadow verdict, view set held, directional lights: BLOCKED.** learned arm BLOCKED: no eye for a directional light; the best possible saving (a ceiling) reaches at least 5 % on 5 of 5 meshes, so no GO is possible

learned arm BLOCKED: no eye for a directional light, so no learned-minus-control line

best possible minus control, points: armadillo 8.1, happy_buddha 14.3, lucy_2m5 11.7, thai_statue_2m5 15.2, dragon_res1 14.9

| mesh | best possible saving | best: false shadows (% of lit / % of declared) | learned saving | learned: false shadows (% of lit / % of declared) | control saving | learned minus control (points) | back-facing share |
|---|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 8.1 % | 0.0 % / 0.0 % | BLOCKED | n/a | 0.0 % | BLOCKED | 12.4 % |
| happy_buddha | 14.3 % | 0.0 % / 0.0 % | BLOCKED | n/a | 0.0 % | BLOCKED | 12.0 % |
| lucy_2m5 | 11.7 % | 0.0 % / 0.0 % | BLOCKED | n/a | 0.0 % | BLOCKED | 13.3 % |
| thai_statue_2m5 | 15.2 % | 0.0 % / 0.0 % | BLOCKED | n/a | 0.0 % | BLOCKED | 11.8 % |
| dragon_res1 | 14.9 % | 0.0 % / 0.0 % | BLOCKED | n/a | 0.0 % | BLOCKED | 12.6 % |

**Shadow verdict, view set held, point_at_eye lights: GO.** GO: the best possible limit saves at least 5 % on 5 of 5 meshes and the learned arm on 5 (needs 4 each)

the point control declares nothing (it equals the baseline), so learned minus control equals the learned saving: the learned surface from the light adds at least 5 points over the control on 5 of 5 meshes: adds a clear saving

best possible minus control, points: armadillo 26.2, happy_buddha 40.8, lucy_2m5 37.5, thai_statue_2m5 44.8, dragon_res1 34.3

| mesh | best possible saving | best: false shadows (% of lit / % of declared) | learned saving | learned: false shadows (% of lit / % of declared) | control saving | learned minus control (points) | back-facing share |
|---|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 26.2 % | 0.0 % / 0.0 % | 12.7 % | 0.4 % / 3.0 % | 0.0 % | 12.7 | 55.2 % |
| happy_buddha | 40.8 % | 0.0 % / 0.0 % | 19.2 % | 0.4 % / 1.4 % | 0.0 % | 19.2 | 61.1 % |
| lucy_2m5 | 37.5 % | 0.0 % / 0.0 % | 15.7 % | 0.3 % / 1.6 % | 0.0 % | 15.7 | 57.9 % |
| thai_statue_2m5 | 44.8 % | 0.0 % / 0.0 % | 18.3 % | 1.8 % / 8.0 % | 0.0 % | 18.3 | 60.1 % |
| dragon_res1 | 34.3 % | 0.0 % / 0.0 % | 16.9 % | 0.4 % / 2.1 % | 0.0 % | 16.9 | 55.6 % |

**Shadow verdict, view set wide, directional lights: BLOCKED.** learned arm BLOCKED: no eye for a directional light; the best possible saving (a ceiling) reaches at least 5 % on 5 of 5 meshes, so no GO is possible

learned arm BLOCKED: no eye for a directional light, so no learned-minus-control line

best possible minus control, points: armadillo 11.1, happy_buddha 17.5, lucy_2m5 16.3, thai_statue_2m5 18.9, dragon_res1 16.9

| mesh | best possible saving | best: false shadows (% of lit / % of declared) | learned saving | learned: false shadows (% of lit / % of declared) | control saving | learned minus control (points) | back-facing share |
|---|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 11.1 % | 0.0 % / 0.0 % | BLOCKED | n/a | 0.0 % | BLOCKED | 12.3 % |
| happy_buddha | 17.5 % | 0.0 % / 0.0 % | BLOCKED | n/a | 0.0 % | BLOCKED | 12.0 % |
| lucy_2m5 | 16.3 % | 0.0 % / 0.0 % | BLOCKED | n/a | 0.0 % | BLOCKED | 13.2 % |
| thai_statue_2m5 | 18.9 % | 0.0 % / 0.0 % | BLOCKED | n/a | 0.0 % | BLOCKED | 11.7 % |
| dragon_res1 | 16.9 % | 0.0 % / 0.0 % | BLOCKED | n/a | 0.0 % | BLOCKED | 12.6 % |

**Shadow verdict, view set wide, point_at_eye lights: GO.** GO: the best possible limit saves at least 5 % on 5 of 5 meshes and the learned arm on 5 (needs 4 each)

the point control declares nothing (it equals the baseline), so learned minus control equals the learned saving: the learned surface from the light adds at least 5 points over the control on 5 of 5 meshes: adds a clear saving

best possible minus control, points: armadillo 28.3, happy_buddha 41.3, lucy_2m5 38.2, thai_statue_2m5 43.8, dragon_res1 35.3

| mesh | best possible saving | best: false shadows (% of lit / % of declared) | learned saving | learned: false shadows (% of lit / % of declared) | control saving | learned minus control (points) | back-facing share |
|---|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 28.3 % | 0.0 % / 0.0 % | 12.9 % | 0.4 % / 2.9 % | 0.0 % | 12.9 | 55.2 % |
| happy_buddha | 41.3 % | 0.0 % / 0.0 % | 19.1 % | 0.4 % / 1.4 % | 0.0 % | 19.1 | 61.2 % |
| lucy_2m5 | 38.2 % | 0.0 % / 0.0 % | 15.3 % | 0.3 % / 1.6 % | 0.0 % | 15.3 | 57.9 % |
| thai_statue_2m5 | 43.8 % | 0.0 % / 0.0 % | 18.4 % | 1.8 % / 8.0 % | 0.0 % | 18.4 | 60.0 % |
| dragon_res1 | 35.3 % | 0.0 % / 0.0 % | 17.0 % | 0.2 % / 1.2 % | 0.0 % | 17.0 | 55.6 % |

