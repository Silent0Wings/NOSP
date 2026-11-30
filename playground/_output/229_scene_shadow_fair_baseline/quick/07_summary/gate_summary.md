# Idea 229: scene shadow fair baseline, summary (QUICK RUN (wiring and control only; never a result))

Plain English; percentages are of the shadow pass. Shadow pass time = max(GPU, submit) + decide, per frame (every cost inside: row lookup, draw, host decision). Holes (wrongly dropped casters and texels) are reported only.

## Deciding number per scene size (t_sun, fixed sun, worst of the three seeded suns; the median over the timed rounds, and the 95 % upper end)

- S10: against grp_frustum_tuned_md median 0.5613 (upper end 0.5644); against shadow_all median 0.7040 (upper end 0.7110); size PASS.

A fixed sun: an object's table row does not change between frames, so the gated arm amounts to one stored list per object. The lookup only does work in the moving-sun rows.

## Declared gate: one verdict per scene size, against grp_frustum_tuned_md and shadow_all

| scene size | median vs shadow_all | upper vs shadow_all | median vs grp_frustum_tuned_md | upper vs grp_frustum_tuned_md | size verdict |
|---|---:|---:|---:|---:|---|
| S10 | 0.7040 | 0.7110 | 0.5613 | 0.5644 | PASS |

## A/A control (grp_frustum_tuned_md_b against grp_frustum_tuned_md, per size, every round of the fixed suns)

| size | ratio | error from 1 | half-width | rounds | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 0.99589 | 0.00411 | 0.00553 | 15 | NO |

## Reported beside the gate, never gated: the old baseline grp_frustum_tuned (fixed sun)

| size | t_sun against grp_frustum_tuned | grp_frustum_tuned_md against grp_frustum_tuned |
|---|---:|---:|
| S10 | 0.5650 | 0.9999 |

## Time by part of each arm (fixed sun, median over the three suns, microseconds per frame)

The shadow pass is the draw part (max of the GPU pass and the submit) plus the host's decision. Shares are of their sum.

| size | arm | GPU pass us | submit us | draw part us | decision us | shadow pass us | share draw | share decision |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| S10 | shadow_all | 316.2 | 0.3 | 316.2 | 0.4 | 316.6 | 99.9 % | 0.1 % |
| S10 | grp_frustum_tuned | 308.3 | 0.6 | 308.3 | 87.1 | 395.3 | 78.0 % | 22.0 % |
| S10 | grp_frustum_tuned_md | 309.8 | 20.8 | 309.8 | 87.6 | 397.2 | 78.0 % | 22.0 % |
| S10 | grp_frustum_tuned_md_b | 307.7 | 19.8 | 307.7 | 87.3 | 395.4 | 77.9 % | 22.1 % |
| S10 | t_sun | 223.5 | 0.5 | 223.5 | 0.6 | 224.2 | 99.7 % | 0.3 % |

## Per size and sun: time, groups and triangles drawn, dropped casters

| size | sun set | arm | shadow pass us | p50 us | p95 us | p99 us | vs shadow_all | vs grp_frustum_tuned_md | vs grp_frustum_tuned | objects drawn | groups drawn | triangles drawn | groups owned | wrongly dropped | hidden only by another object |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | fixed | shadow_all | 316.6 | 316.6 | 324.4 | 324.4 | 1.0000 | 0.7928 | 0.7976 | 10.0 | 35493.0 | 2258560 | 11515.0 | 0.00 | 0.00 |
| S10 | fixed | grp_frustum_tuned | 395.3 | 395.3 | 409.7 | 409.7 | 1.2538 | 1.0001 | 1.0000 | 10.0 | 35493.0 | 2258560 | 11515.0 | 0.00 | 0.00 |
| S10 | fixed | grp_frustum_tuned_md | 397.2 | 397.2 | 405.1 | 405.1 | 1.2613 | 1.0000 | 0.9999 | 10.0 | 35493.0 | 2258560 | 11515.0 | 0.00 | 0.00 |
| S10 | fixed | grp_frustum_tuned_md_b | 395.4 | 395.4 | 405.8 | 405.8 | 1.2511 | 0.9957 | 0.9959 | 10.0 | 35493.0 | 2258560 | 11515.0 | 0.00 | 0.00 |
| S10 | fixed | t_sun | 224.2 | 224.2 | 228.1 | 228.1 | 0.7040 | 0.5613 | 0.5650 | 10.0 | 23115.0 | 1471210 | 11515.0 | 0.00 | 0.00 |
| S10 | moving_1p0 | shadow_all | 331.0 | 331.0 | 346.6 | 346.6 | 1.0000 | 0.8082 | 0.8057 | 10.0 | 35493.0 | 2258560 | 11656.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | grp_frustum_tuned | 411.5 | 411.5 | 426.5 | 426.5 | 1.2412 | 1.0032 | 1.0000 | 10.0 | 35493.0 | 2258560 | 11656.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | grp_frustum_tuned_md | 411.7 | 411.7 | 425.1 | 425.1 | 1.2373 | 1.0000 | 0.9968 | 10.0 | 35493.0 | 2258560 | 11656.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | grp_frustum_tuned_md_b | 412.1 | 412.1 | 435.2 | 435.2 | 1.2419 | 1.0028 | 1.0033 | 10.0 | 35493.0 | 2258560 | 11656.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | t_sun | 241.3 | 241.3 | 251.7 | 251.7 | 0.7286 | 0.5891 | 0.5879 | 10.0 | 23844.5 | 1517710 | 11656.2 | 0.00 | 0.00 |

## Conditional results (moving sun; decide nothing)

- sun turn 0.1 deg per frame: no conditional cells measured
- sun turn 1.0 deg per frame: beats both baselines in every moving-sun cell measured (1 of 1 cells)
- beats both baselines on the 1.0 deg per frame sun at S10: median vs shadow_all 0.7286, vs grp_frustum_tuned_md 0.5891

## Checks and table fill (reported; the shadow pixel lines of shadow_all, grp_frustum_tuned and grp_frustum_tuned_md are errors when not 0)

- [x149] SHADOW_ORDER_CHECK objects=10 meshes=9 res=4096 side=37.2957 covered_texels=378178 differing_texels=0
- [x149] SHADOW_CHECK arm=shadow_all sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned_md sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=222.3910,51.3306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=shadow_all sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned_md sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=169.2327,59.1306 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=shadow_all sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=grp_frustum_tuned_md sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] SHADOW_CHECK arm=t_sun sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0000
- [x149] MIXED_CHECK differing=0 objects=10 meshes=9 inject=0 count_mismatch=0
- {'S10': ['[x149] MD_FLAGS_CHECK sun=222.3910,51.3306 differing_flags=0', '[x149] MD_FLAGS_CHECK sun=169.2327,59.1306 differing_flags=0', '[x149] MD_FLAGS_CHECK sun=116.5798,36.0340 differing_flags=0']}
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

- grp_frustum_tuned_md draws the same kept runs as grp_frustum_tuned, with one glMultiDrawElements per object; its count and offset arrays are built inside its timed decision.
- The shadow pass of every arm is timed with its own draws; the stats pass is untimed (one fixed sun: one pass).
- Wrongly dropped casters: groups dropped that own a texel of the full scene's sun map (reported only).
- Hidden only by another object: groups dropped that own a texel alone but not in the full scene (listed apart).
- The fill check (200 random directions per mesh, seed 169) counts wrongly dropped groups of the stored tables: reported only.
