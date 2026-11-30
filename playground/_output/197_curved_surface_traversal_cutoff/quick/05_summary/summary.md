# Idea 197, step 1: the count (quick run)

Untimed, CPU only. No network is trained. No timing claim.

**Verdict line: NO GO.** NO GO: the oracle saves at least 5 % on 1 of the meshes at best (needs 4); a per-tile depth limit cannot save enough work

For view set held (pooled over 1 meshes, cutoff at seed 1337): n/a of the cutoff's saved weighted tests come from rays that miss the mesh, and rays that hit save 0.0 %; for the oracle, 95.4 % come from misses and rays that hit save 1.6 %.

Stop rule: weighted tests = 1.0 x box + 1.2 x triangle tests; threshold 5 %; at least 4 of 1 meshes; the oracle first, then the cutoff at the declared pair (16 tiles of 4 px, margin 1 cell radius) in the view set with the most passing meshes (held). A mesh's cutoff saving is the lowest of its model seeds.

Limit of the cutoff arm (fixed before any run): per tile, the largest of |centroid - eye| + r x (1 + margin) over the kept cells touching the tile; a tile touched by no kept cell gets 0.

## View set held (fov scale 1)

| mesh | oracle saving | cutoff saving (min of seeds) | none: box, tri per ray | miss share |
|---|---:|---:|---|---:|
| armadillo | 23.2 % | 0.0 % | 12.59, 0.98 | 84.0 % |

Per seed, cutoff at the declared pair (hit and miss split per ray: box and triangle tests, none to cutoff):

| mesh | seed | saving | hits lost (share of hit rays) | hits changed | visible cells lost (median share) | hit: box | hit: tri | miss: box | miss: tri |
|---|---|---:|---:|---:|---:|---|---|---|---|
| armadillo | 1337 | 0.0 % | 0.000 % | 0 | 0.0 % | 49.90 to 49.90 | 5.92 to 5.92 | 5.48 to 5.48 | 0.06 to 0.06 |

## Control: the same tile limit without the learned surface (an added arm, decided in the owner's absence 2026-11-27; reported beside the rule, never part of it)

the learned surface adds at least 5 points over the control on 0 of 1 meshes (held) and 0 of 0 (wide); the learned surface adds nothing clear over a plain tile mask for ray traversal.

View set held:

| mesh | cutoff saving (min of seeds) | control saving | difference (points) |
|---|---:|---:|---:|
| armadillo | 0.0 % | 0.0 % | 0.0 |

## Sweep (seed 1337, reported only, never a verdict)

| view set | mesh | T16 m1 | T32 m0.5 | T32 m1 | T32 m2 | T16 m0.5 | T16 m2 | T8 m0.5 | T8 m1 | T8 m2 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| held | armadillo | 0.0 % | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |

## Seconds per stage (wall time of the stage, not a timing claim)

- source: 0.265 s
- tool: 0.031 s
- limits: 1.016 s
- count: 0.778 s

Scope: idea 183's held views (and wide views, fov doubled); the field's kept cells as 183 cuts them (f >= tau, outside the trained shells everything is kept), scored here in float64 on the CPU; the tree is one bvh-index build (bucket 4) over every triangle.

## Shadow rays (added 2026-11-27 on the owner's word; the count rule is unchanged; separate verdicts per light kind; the primary verdict above stays as it is)

Weighted tests = 1.0 x box + 1.2 x triangle tests per shadow ray; saving against any_hit_no_limit (median over views, lights of the kind pooled; a learned mesh value is the lowest of its seeds). False shadows are shown as a share of the lit rays and of the declared rays: a saving with false shadows is not free. Back-facing hit points are not counted in any arm.

**Shadow verdict, view set held, directional lights: NO GO.** NO GO: the best possible limit from the light saves at least 5 % on 1 of 1 meshes (needs 4)

learned arm BLOCKED: no eye for a directional light, so no learned-minus-control line

best possible minus control, points: armadillo 8.6

| mesh | best possible saving | best: false shadows (% of lit / % of declared) | learned saving | learned: false shadows (% of lit / % of declared) | control saving | learned minus control (points) | back-facing share |
|---|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 8.6 % | 0.0 % / 0.0 % | BLOCKED | n/a | 0.0 % | BLOCKED | 10.9 % |

**Shadow verdict, view set held, point_at_eye lights: NO GO.** NO GO: the best possible limit from the light saves at least 5 % on 1 of 1 meshes (needs 4)

the point control declares nothing (it equals the baseline), so learned minus control equals the learned saving: the learned surface from the light adds at least 5 points over the control on 1 of 1 meshes: adds nothing clear

best possible minus control, points: armadillo 22.8

| mesh | best possible saving | best: false shadows (% of lit / % of declared) | learned saving | learned: false shadows (% of lit / % of declared) | control saving | learned minus control (points) | back-facing share |
|---|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 22.8 % | 0.0 % / 0.0 % | 8.7 % | 0.1 % / 0.8 % | 0.0 % | 8.7 | 22.0 % |

