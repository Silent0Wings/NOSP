# Idea 169: scene shadow tables, summary (FULL RUN)

Plain English; percentages are of the shadow pass. Shadow pass time = max(GPU, submit) + decide, per frame (every cost inside: row lookup, draw, host decision). Holes (wrongly dropped casters and texels) are reported only.

A fixed sun: an object's table row does not change between frames, so the gated arm amounts to one stored list per object. The lookup only does work in the moving-sun rows.

grp_frustum_tuned keeps every group under a sun that covers the whole scene (the sun's frustum covers the scene box), so the group test costs time and removes nothing here.

## Declared gate: one verdict per scene size (t_sun, fixed sun, worst of the three suns)

| scene size | median vs shadow_all | upper vs shadow_all | median vs grp_frustum_tuned | upper vs grp_frustum_tuned | size verdict |
|---|---:|---:|---:|---:|---|
| S10 | 0.7148 | 0.7149 | 0.5667 | 0.5674 | PASS |
| S40 | 0.7330 | 0.7331 | 0.5802 | 0.5805 | PASS |
| S160 | 0.7339 | 0.7340 | 0.5801 | 0.5806 | PASS |

## A/A control (grp_frustum_tuned_b against grp_frustum_tuned, per size, every round of the fixed suns)

| size | ratio | error from 1 | half-width | rounds | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 1.00160 | 0.00160 | 0.00162 | 45 | yes |
| S160 | 0.99938 | 0.00062 | 0.00140 | 45 | yes |
| S40 | 1.00182 | 0.00182 | 0.00340 | 45 | yes |

## Per size and sun: time, groups and triangles drawn, dropped casters (fixed sun = the gate)

| size | sun set | arm | shadow pass us | p50 us | p95 us | p99 us | vs shadow_all | vs grp_frustum_tuned | objects drawn | groups drawn | triangles drawn | groups owned | wrongly dropped | hidden only by another object |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | fixed | shadow_all | 309.4 | 309.4 | 309.5 | 309.5 | 1.0000 | 0.7929 | 10.0 | 35493.0 | 2258560 | 11257.0 | 0.00 | 0.00 |
| S10 | fixed | grp_frustum_tuned | 390.3 | 390.3 | 392.4 | 392.4 | 1.2612 | 1.0000 | 10.0 | 35493.0 | 2258560 | 11257.0 | 0.00 | 0.00 |
| S10 | fixed | grp_frustum_tuned_b | 390.5 | 390.5 | 392.3 | 392.3 | 1.2621 | 1.0017 | 10.0 | 35493.0 | 2258560 | 11257.0 | 0.00 | 0.00 |
| S10 | fixed | t_sun | 217.8 | 217.8 | 217.8 | 217.8 | 0.7072 | 0.5596 | 10.0 | 23115.0 | 1471210 | 11257.0 | 0.00 | 0.00 |
| S10 | moving_0p1 | shadow_all | 310.2 | 310.2 | 311.3 | 311.3 | 1.0000 | 0.7919 | 10.0 | 35493.0 | 2258560 | 11143.8 | 0.00 | 0.00 |
| S10 | moving_0p1 | grp_frustum_tuned | 391.4 | 391.4 | 398.8 | 398.8 | 1.2628 | 1.0000 | 10.0 | 35493.0 | 2258560 | 11143.8 | 0.00 | 0.00 |
| S10 | moving_0p1 | grp_frustum_tuned_b | 391.0 | 391.0 | 392.6 | 392.6 | 1.2610 | 0.9997 | 10.0 | 35493.0 | 2258560 | 11143.8 | 0.00 | 0.00 |
| S10 | moving_0p1 | t_sun | 219.5 | 219.5 | 220.7 | 220.7 | 0.7114 | 0.5621 | 10.0 | 23227.2 | 1478450 | 11143.8 | 0.00 | 0.00 |
| S10 | moving_1p0 | shadow_all | 310.1 | 310.1 | 313.3 | 313.3 | 1.0000 | 0.7930 | 10.0 | 35493.0 | 2258560 | 11418.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | grp_frustum_tuned | 391.1 | 391.1 | 395.1 | 395.1 | 1.2611 | 1.0000 | 10.0 | 35493.0 | 2258560 | 11418.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | grp_frustum_tuned_b | 391.4 | 391.4 | 395.5 | 395.5 | 1.2622 | 1.0008 | 10.0 | 35493.0 | 2258560 | 11418.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | t_sun | 226.2 | 226.2 | 228.8 | 228.8 | 0.7258 | 0.5770 | 10.0 | 23844.5 | 1517710 | 11418.2 | 0.00 | 0.00 |
| S40 | fixed | shadow_all | 1256.2 | 1256.2 | 1258.4 | 1258.4 | 1.0000 | 0.7910 | 40.0 | 144169.0 | 9174380 | 33114.0 | 0.00 | 0.00 |
| S40 | fixed | grp_frustum_tuned | 1587.0 | 1587.0 | 1599.2 | 1599.2 | 1.2643 | 1.0000 | 40.0 | 144169.0 | 9174380 | 33114.0 | 0.00 | 0.00 |
| S40 | fixed | grp_frustum_tuned_b | 1586.9 | 1586.9 | 1594.2 | 1594.2 | 1.2635 | 0.9999 | 40.0 | 144169.0 | 9174380 | 33114.0 | 0.00 | 0.00 |
| S40 | fixed | t_sun | 911.3 | 911.3 | 912.3 | 912.3 | 0.7243 | 0.5712 | 40.0 | 95626.0 | 6086700 | 33114.0 | 0.00 | 0.00 |
| S40 | moving_0p1 | shadow_all | 1260.2 | 1260.2 | 1260.4 | 1260.4 | 1.0000 | 0.7918 | 40.0 | 144169.0 | 9174380 | 33537.2 | 0.00 | 0.00 |
| S40 | moving_0p1 | grp_frustum_tuned | 1590.7 | 1590.7 | 1615.0 | 1615.0 | 1.2630 | 1.0000 | 40.0 | 144169.0 | 9174380 | 33537.2 | 0.00 | 0.00 |
| S40 | moving_0p1 | grp_frustum_tuned_b | 1589.4 | 1589.4 | 1614.1 | 1614.1 | 1.2635 | 1.0001 | 40.0 | 144169.0 | 9174380 | 33537.2 | 0.00 | 0.00 |
| S40 | moving_0p1 | t_sun | 913.7 | 913.7 | 924.9 | 924.9 | 0.7243 | 0.5745 | 40.0 | 95564.2 | 6082670 | 33537.2 | 0.00 | 0.00 |
| S40 | moving_1p0 | shadow_all | 1260.4 | 1260.4 | 1260.6 | 1260.6 | 1.0000 | 0.7905 | 40.0 | 144169.0 | 9174380 | 33090.2 | 0.00 | 0.00 |
| S40 | moving_1p0 | grp_frustum_tuned | 1591.8 | 1591.8 | 1621.0 | 1621.0 | 1.2651 | 1.0000 | 40.0 | 144169.0 | 9174380 | 33090.2 | 0.00 | 0.00 |
| S40 | moving_1p0 | grp_frustum_tuned_b | 1591.6 | 1591.6 | 1628.6 | 1628.6 | 1.2670 | 0.9995 | 40.0 | 144169.0 | 9174380 | 33090.2 | 0.00 | 0.00 |
| S40 | moving_1p0 | t_sun | 907.4 | 907.4 | 907.7 | 907.7 | 0.7222 | 0.5722 | 40.0 | 95433.5 | 6074570 | 33090.2 | 0.00 | 0.00 |
| S160 | fixed | shadow_all | 5225.3 | 5225.3 | 5226.5 | 5226.5 | 1.0000 | 0.7905 | 160.0 | 599325.0 | 38146900 | 78207.0 | 0.00 | 0.00 |
| S160 | fixed | grp_frustum_tuned | 6608.0 | 6608.0 | 6685.0 | 6685.0 | 1.2650 | 1.0000 | 160.0 | 599325.0 | 38146900 | 78207.0 | 0.00 | 0.00 |
| S160 | fixed | grp_frustum_tuned_b | 6609.2 | 6609.2 | 6658.5 | 6658.5 | 1.2648 | 0.9999 | 160.0 | 599325.0 | 38146900 | 78207.0 | 0.00 | 0.00 |
| S160 | fixed | t_sun | 3797.7 | 3797.7 | 3807.4 | 3807.4 | 0.7289 | 0.5751 | 160.0 | 396937.0 | 25270300 | 78207.0 | 0.00 | 0.00 |
| S160 | moving_0p1 | shadow_all | 5221.2 | 5221.2 | 5222.6 | 5222.6 | 1.0000 | 0.7759 | 160.0 | 599325.0 | 38146900 | 78768.2 | 0.00 | 0.00 |
| S160 | moving_0p1 | grp_frustum_tuned | 6731.8 | 6731.8 | 6859.8 | 6859.8 | 1.2888 | 1.0000 | 160.0 | 599325.0 | 38146900 | 78768.2 | 0.00 | 0.00 |
| S160 | moving_0p1 | grp_frustum_tuned_b | 6745.8 | 6745.8 | 6832.8 | 6832.8 | 1.2862 | 1.0008 | 160.0 | 599325.0 | 38146900 | 78768.2 | 0.00 | 0.00 |
| S160 | moving_0p1 | t_sun | 3804.7 | 3804.7 | 3806.2 | 3806.2 | 0.7287 | 0.5664 | 160.0 | 396739.0 | 25257800 | 78768.2 | 0.00 | 0.00 |
| S160 | moving_1p0 | shadow_all | 5211.7 | 5211.7 | 5212.2 | 5212.2 | 1.0000 | 0.7888 | 160.0 | 599325.0 | 38146900 | 83399.8 | 0.00 | 0.00 |
| S160 | moving_1p0 | grp_frustum_tuned | 6624.7 | 6624.7 | 6762.6 | 6762.6 | 1.2677 | 1.0000 | 160.0 | 599325.0 | 38146900 | 83399.8 | 0.00 | 0.00 |
| S160 | moving_1p0 | grp_frustum_tuned_b | 6632.0 | 6632.0 | 6744.3 | 6744.3 | 1.2687 | 1.0007 | 160.0 | 599325.0 | 38146900 | 83399.8 | 0.00 | 0.00 |
| S160 | moving_1p0 | t_sun | 3807.3 | 3807.3 | 3809.0 | 3809.0 | 0.7285 | 0.5737 | 160.0 | 396584.0 | 25248100 | 83399.8 | 0.25 | 0.00 |

Decision time per frame (the host's row lookup and test, p50): S10 t_sun fixed 0.47 us; S40 t_sun fixed 1.34 us; S160 t_sun fixed 4.81 us.

## Conditional results (moving sun; decide nothing)

- sun turn 0.1 deg per frame: beats both baselines in every moving-sun cell measured (3 of 3 cells)
- beats both baselines on the 0.1 deg per frame sun at S10: median vs shadow_all 0.7114, vs grp_frustum_tuned 0.5621
- beats both baselines on the 0.1 deg per frame sun at S160: median vs shadow_all 0.7287, vs grp_frustum_tuned 0.5664
- beats both baselines on the 0.1 deg per frame sun at S40: median vs shadow_all 0.7243, vs grp_frustum_tuned 0.5745
- sun turn 1.0 deg per frame: beats both baselines in every moving-sun cell measured (3 of 3 cells)
- beats both baselines on the 1.0 deg per frame sun at S10: median vs shadow_all 0.7258, vs grp_frustum_tuned 0.5770
- beats both baselines on the 1.0 deg per frame sun at S160: median vs shadow_all 0.7285, vs grp_frustum_tuned 0.5737
- beats both baselines on the 1.0 deg per frame sun at S40: median vs shadow_all 0.7222, vs grp_frustum_tuned 0.5722

## Shadow check and table fill (reported; the shadow check's shadow_all and grp_frustum_tuned lines are errors when not 0)

- [x149] SHADOW_ORDER_CHECK objects=10 meshes=9 res=4096 side=37.2957 covered_texels=378178 differing_texels=0
- [x149] SHADOW_ORDER_CHECK objects=160 meshes=9 res=4096 side=160.2541 covered_texels=344214 differing_texels=0
- [x149] SHADOW_ORDER_CHECK objects=40 meshes=9 res=4096 side=79.1778 covered_texels=334373 differing_texels=0
- [x149] SHADOW_CHECK arm=shadow_all sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=shadow_all sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=shadow_all sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=shadow_all sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=shadow_all sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=shadow_all sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0011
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
