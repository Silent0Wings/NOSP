# Idea 169: scene shadow tables, summary (QUICK RUN (wiring and control only; never a result))

Plain English; percentages are of the shadow pass. Shadow pass time = max(GPU, submit) + decide, per frame (every cost inside: row lookup, draw, host decision). Holes (wrongly dropped casters and texels) are reported only.

A fixed sun: an object's table row does not change between frames, so the gated arm amounts to one stored list per object. The lookup only does work in the moving-sun rows.

grp_frustum_tuned keeps every group under a sun that covers the whole scene (the sun's frustum covers the scene box), so the group test costs time and removes nothing here.

## Declared gate: one verdict per scene size (t_sun, fixed sun, worst of the three suns)

| scene size | median vs shadow_all | upper vs shadow_all | median vs grp_frustum_tuned | upper vs grp_frustum_tuned | size verdict |
|---|---:|---:|---:|---:|---|
| S10 | 0.7070 | 0.7074 | 0.5604 | 0.5607 | PASS |

## A/A control (grp_frustum_tuned_b against grp_frustum_tuned, per size, every round of the fixed suns)

| size | ratio | error from 1 | half-width | rounds | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 1.00014 | 0.00014 | 0.00196 | 15 | yes |

## Per size and sun: time, groups and triangles drawn, dropped casters (fixed sun = the gate)

| size | sun set | arm | shadow pass us | p50 us | p95 us | p99 us | vs shadow_all | vs grp_frustum_tuned | objects drawn | groups drawn | triangles drawn | groups owned | wrongly dropped | hidden only by another object |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | fixed | shadow_all | 308.2 | 308.2 | 309.5 | 309.5 | 1.0000 | 0.7920 | 10.0 | 35493.0 | 2258560 | 11515.0 | 0.00 | 0.00 |
| S10 | fixed | grp_frustum_tuned | 389.1 | 389.1 | 391.5 | 391.5 | 1.2627 | 1.0000 | 10.0 | 35493.0 | 2258560 | 11515.0 | 0.00 | 0.00 |
| S10 | fixed | grp_frustum_tuned_b | 389.4 | 389.4 | 392.1 | 392.1 | 1.2651 | 1.0001 | 10.0 | 35493.0 | 2258560 | 11515.0 | 0.00 | 0.00 |
| S10 | fixed | t_sun | 217.9 | 217.9 | 219.5 | 219.5 | 0.7070 | 0.5604 | 10.0 | 23115.0 | 1471210 | 11515.0 | 0.00 | 0.00 |
| S10 | moving_1p0 | shadow_all | 309.9 | 309.9 | 311.8 | 311.8 | 1.0000 | 0.7901 | 10.0 | 35493.0 | 2258560 | 11656.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | grp_frustum_tuned | 391.0 | 391.0 | 394.4 | 394.4 | 1.2657 | 1.0000 | 10.0 | 35493.0 | 2258560 | 11656.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | grp_frustum_tuned_b | 390.9 | 390.9 | 398.0 | 398.0 | 1.2612 | 0.9996 | 10.0 | 35493.0 | 2258560 | 11656.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | t_sun | 226.6 | 226.6 | 227.5 | 227.5 | 0.7308 | 0.5786 | 10.0 | 23844.5 | 1517710 | 11656.2 | 0.00 | 0.00 |

Decision time per frame (the host's row lookup and test, p50): S10 t_sun fixed 0.48 us.

## Conditional results (moving sun; decide nothing)

- sun turn 0.1 deg per frame: no conditional cells measured
- sun turn 1.0 deg per frame: beats both baselines in every moving-sun cell measured (1 of 1 cells)
- beats both baselines on the 1.0 deg per frame sun at S10: median vs shadow_all 0.7308, vs grp_frustum_tuned 0.5786

## Shadow check and table fill (reported; the shadow check's shadow_all and grp_frustum_tuned lines are errors when not 0)

- [x149] SHADOW_ORDER_CHECK objects=10 meshes=9 res=4096 side=37.2957 covered_texels=378178 differing_texels=0
- [x149] SHADOW_CHECK arm=shadow_all sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=shadow_all sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=shadow_all sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] MIXED_CHECK differing=0 objects=10 meshes=9 inject=0 count_mismatch=0
- [x149] FILL_CHECK mesh=0 directions=200 wrongly_dropped_groups=9 of_visible_groups=72165 kept_share_pct=52.57
- [x149] FILL_CHECK mesh=1 directions=200 wrongly_dropped_groups=0 of_visible_groups=161563 kept_share_pct=68.97
- [x149] FILL_CHECK mesh=2 directions=200 wrongly_dropped_groups=2 of_visible_groups=36163 kept_share_pct=28.55
- [x149] FILL_CHECK mesh=3 directions=200 wrongly_dropped_groups=14 of_visible_groups=251298 kept_share_pct=66.00
- [x149] FILL_CHECK mesh=4 directions=200 wrongly_dropped_groups=12 of_visible_groups=238272 kept_share_pct=64.21
- [x149] FILL_CHECK mesh=5 directions=200 wrongly_dropped_groups=4 of_visible_groups=244132 kept_share_pct=66.77
- [x149] FILL_CHECK mesh=6 directions=200 wrongly_dropped_groups=23 of_visible_groups=345273 kept_share_pct=53.02
- [x149] FILL_CHECK mesh=7 directions=200 wrongly_dropped_groups=20 of_visible_groups=498951 kept_share_pct=63.94
- [x149] FILL_CHECK mesh=8 directions=200 wrongly_dropped_groups=9 of_visible_groups=357499 kept_share_pct=50.71

## Rows missing

- none

## Notes

- The shadow pass of every arm is timed with its own draws; the stats pass is untimed (one fixed sun: one pass).
- Wrongly dropped casters: groups dropped that own a texel of the full scene's sun map (reported only).
- Hidden only by another object: groups dropped that own a texel alone but not in the full scene (listed apart).
- The fill check (200 random directions per mesh, seed 169) counts wrongly dropped groups of the stored tables: reported only.
