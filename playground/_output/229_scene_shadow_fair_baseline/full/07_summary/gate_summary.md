# Idea 229: scene shadow fair baseline, summary (FULL RUN)

Plain English; percentages are of the shadow pass. Shadow pass time = max(GPU, submit) + decide, per frame (every cost inside: row lookup, draw, host decision). Holes (wrongly dropped casters and texels) are reported only.

## Deciding number per scene size (t_sun, fixed sun, worst of the three seeded suns; the median over the timed rounds, and the 95 % upper end)

- S10: against grp_frustum_tuned_md median 0.5641 (upper end 0.5661); against shadow_all median 0.7142 (upper end 0.7180); size PASS.
- S40: against grp_frustum_tuned_md median 0.5717 (upper end 0.5754); against shadow_all median 0.7303 (upper end 0.7317); size PASS.
- S160: against grp_frustum_tuned_md median 0.5620 (upper end 0.5648); against shadow_all median 0.7315 (upper end 0.7324); size PASS.

A fixed sun: an object's table row does not change between frames, so the gated arm amounts to one stored list per object. The lookup only does work in the moving-sun rows.

## Declared gate: one verdict per scene size, against grp_frustum_tuned_md and shadow_all

| scene size | median vs shadow_all | upper vs shadow_all | median vs grp_frustum_tuned_md | upper vs grp_frustum_tuned_md | size verdict |
|---|---:|---:|---:|---:|---|
| S10 | 0.7142 | 0.7180 | 0.5641 | 0.5661 | PASS |
| S40 | 0.7303 | 0.7317 | 0.5717 | 0.5754 | PASS |
| S160 | 0.7315 | 0.7324 | 0.5620 | 0.5648 | PASS |

## A/A control (grp_frustum_tuned_md_b against grp_frustum_tuned_md, per size, every round of the fixed suns)

| size | ratio | error from 1 | half-width | rounds | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 1.00246 | 0.00246 | 0.00429 | 45 | yes |
| S160 | 0.99657 | 0.00343 | 0.00431 | 45 | yes |
| S40 | 1.00200 | 0.00200 | 0.00439 | 45 | yes |

## Reported beside the gate, never gated: the old baseline grp_frustum_tuned (fixed sun)

| size | t_sun against grp_frustum_tuned | grp_frustum_tuned_md against grp_frustum_tuned |
|---|---:|---:|
| S10 | 0.5571 | 1.0000 |
| S160 | 0.5549 | 1.0003 |
| S40 | 0.5670 | 0.9981 |

## Time by part of each arm (fixed sun, median over the three suns, microseconds per frame)

The shadow pass is the draw part (max of the GPU pass and the submit) plus the host's decision. Shares are of their sum.

| size | arm | GPU pass us | submit us | draw part us | decision us | shadow pass us | share draw | share decision |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| S10 | shadow_all | 307.9 | 0.3 | 307.9 | 0.3 | 308.3 | 99.9 % | 0.1 % |
| S10 | grp_frustum_tuned | 304.6 | 0.6 | 304.6 | 84.4 | 389.2 | 78.3 % | 21.7 % |
| S10 | grp_frustum_tuned_md | 305.2 | 20.8 | 305.2 | 85.8 | 389.6 | 78.1 % | 21.9 % |
| S10 | grp_frustum_tuned_md_b | 306.0 | 20.5 | 306.0 | 85.7 | 390.8 | 78.1 % | 21.9 % |
| S10 | t_sun | 215.8 | 0.4 | 215.8 | 0.5 | 216.4 | 99.8 % | 0.2 % |
| S40 | shadow_all | 1249.5 | 1.0 | 1249.5 | 0.9 | 1250.3 | 99.9 % | 0.1 % |
| S40 | grp_frustum_tuned | 1251.1 | 1.8 | 1251.1 | 346.8 | 1595.8 | 78.3 % | 21.7 % |
| S40 | grp_frustum_tuned_md | 1249.7 | 66.2 | 1249.7 | 344.0 | 1595.7 | 78.4 % | 21.6 % |
| S40 | grp_frustum_tuned_md_b | 1249.4 | 64.4 | 1249.4 | 345.0 | 1596.8 | 78.4 % | 21.6 % |
| S40 | t_sun | 901.9 | 1.8 | 901.9 | 1.6 | 903.6 | 99.8 % | 0.2 % |
| S160 | shadow_all | 5150.2 | 3.8 | 5150.2 | 3.0 | 5154.1 | 99.9 % | 0.1 % |
| S160 | grp_frustum_tuned | 5157.1 | 6.4 | 5157.1 | 1547.4 | 6717.5 | 76.9 % | 23.1 % |
| S160 | grp_frustum_tuned_md | 5158.5 | 260.5 | 5158.5 | 1531.8 | 6707.1 | 77.1 % | 22.9 % |
| S160 | grp_frustum_tuned_md_b | 5158.9 | 259.8 | 5158.9 | 1536.5 | 6722.7 | 77.1 % | 22.9 % |
| S160 | t_sun | 3736.8 | 6.2 | 3736.8 | 5.6 | 3742.6 | 99.9 % | 0.1 % |

## Per size and sun: time, groups and triangles drawn, dropped casters

| size | sun set | arm | shadow pass us | p50 us | p95 us | p99 us | vs shadow_all | vs grp_frustum_tuned_md | vs grp_frustum_tuned | objects drawn | groups drawn | triangles drawn | groups owned | wrongly dropped | hidden only by another object |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | fixed | shadow_all | 308.3 | 308.3 | 311.1 | 311.1 | 1.0000 | 0.7910 | 0.7927 | 10.0 | 35493.0 | 2258560 | 11257.0 | 0.00 | 0.00 |
| S10 | fixed | grp_frustum_tuned | 389.2 | 389.2 | 395.5 | 395.5 | 1.2615 | 1.0000 | 1.0000 | 10.0 | 35493.0 | 2258560 | 11257.0 | 0.00 | 0.00 |
| S10 | fixed | grp_frustum_tuned_md | 389.6 | 389.6 | 394.3 | 394.3 | 1.2643 | 1.0000 | 1.0000 | 10.0 | 35493.0 | 2258560 | 11257.0 | 0.00 | 0.00 |
| S10 | fixed | grp_frustum_tuned_md_b | 390.8 | 390.8 | 399.4 | 399.4 | 1.2665 | 1.0005 | 1.0019 | 10.0 | 35493.0 | 2258560 | 11257.0 | 0.00 | 0.00 |
| S10 | fixed | t_sun | 216.4 | 216.4 | 219.0 | 219.0 | 0.7037 | 0.5568 | 0.5571 | 10.0 | 23115.0 | 1471210 | 11257.0 | 0.00 | 0.00 |
| S10 | moving_0p1 | shadow_all | 309.7 | 309.7 | 313.5 | 313.5 | 1.0000 | 0.7893 | 0.7919 | 10.0 | 35493.0 | 2258560 | 11143.8 | 0.00 | 0.00 |
| S10 | moving_0p1 | grp_frustum_tuned | 392.2 | 392.2 | 399.9 | 399.9 | 1.2628 | 1.0003 | 1.0000 | 10.0 | 35493.0 | 2258560 | 11143.8 | 0.00 | 0.00 |
| S10 | moving_0p1 | grp_frustum_tuned_md | 392.7 | 392.7 | 403.2 | 403.2 | 1.2670 | 1.0000 | 0.9997 | 10.0 | 35493.0 | 2258560 | 11143.8 | 0.00 | 0.00 |
| S10 | moving_0p1 | grp_frustum_tuned_md_b | 392.8 | 392.8 | 404.3 | 404.3 | 1.2694 | 1.0024 | 1.0039 | 10.0 | 35493.0 | 2258560 | 11143.8 | 0.00 | 0.00 |
| S10 | moving_0p1 | t_sun | 220.2 | 220.2 | 222.0 | 222.0 | 0.7088 | 0.5586 | 0.5555 | 10.0 | 23227.2 | 1478450 | 11143.8 | 0.00 | 0.00 |
| S10 | moving_1p0 | shadow_all | 310.6 | 310.6 | 312.6 | 312.6 | 1.0000 | 0.7946 | 0.7961 | 10.0 | 35493.0 | 2258560 | 11418.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | grp_frustum_tuned | 390.3 | 390.3 | 392.4 | 392.4 | 1.2561 | 0.9943 | 1.0000 | 10.0 | 35493.0 | 2258560 | 11418.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | grp_frustum_tuned_md | 390.8 | 390.8 | 403.7 | 403.7 | 1.2585 | 1.0000 | 1.0057 | 10.0 | 35493.0 | 2258560 | 11418.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | grp_frustum_tuned_md_b | 390.1 | 390.1 | 395.2 | 395.2 | 1.2590 | 0.9988 | 1.0021 | 10.0 | 35493.0 | 2258560 | 11418.2 | 0.00 | 0.00 |
| S10 | moving_1p0 | t_sun | 225.1 | 225.1 | 228.3 | 228.3 | 0.7244 | 0.5714 | 0.5751 | 10.0 | 23844.5 | 1517710 | 11418.2 | 0.00 | 0.00 |
| S40 | fixed | shadow_all | 1250.3 | 1250.3 | 1256.5 | 1256.5 | 1.0000 | 0.7848 | 0.7834 | 40.0 | 144169.0 | 9174380 | 33114.0 | 0.00 | 0.00 |
| S40 | fixed | grp_frustum_tuned | 1595.8 | 1595.8 | 1642.0 | 1642.0 | 1.2765 | 1.0019 | 1.0000 | 40.0 | 144169.0 | 9174380 | 33114.0 | 0.00 | 0.00 |
| S40 | fixed | grp_frustum_tuned_md | 1595.7 | 1595.7 | 1637.5 | 1637.5 | 1.2742 | 1.0000 | 0.9981 | 40.0 | 144169.0 | 9174380 | 33114.0 | 0.00 | 0.00 |
| S40 | fixed | grp_frustum_tuned_md_b | 1596.8 | 1596.8 | 1633.0 | 1633.0 | 1.2753 | 1.0012 | 1.0009 | 40.0 | 144169.0 | 9174380 | 33114.0 | 0.00 | 0.00 |
| S40 | fixed | t_sun | 903.6 | 903.6 | 908.6 | 908.6 | 0.7228 | 0.5665 | 0.5670 | 40.0 | 95626.0 | 6086700 | 33114.0 | 0.00 | 0.00 |
| S40 | moving_0p1 | shadow_all | 1250.9 | 1250.9 | 1258.5 | 1258.5 | 1.0000 | 0.7838 | 0.7851 | 40.0 | 144169.0 | 9174380 | 33537.2 | 0.00 | 0.00 |
| S40 | moving_0p1 | grp_frustum_tuned | 1595.3 | 1595.3 | 1658.5 | 1658.5 | 1.2738 | 1.0001 | 1.0000 | 40.0 | 144169.0 | 9174380 | 33537.2 | 0.00 | 0.00 |
| S40 | moving_0p1 | grp_frustum_tuned_md | 1602.0 | 1602.0 | 1628.3 | 1628.3 | 1.2759 | 1.0000 | 0.9999 | 40.0 | 144169.0 | 9174380 | 33537.2 | 0.00 | 0.00 |
| S40 | moving_0p1 | grp_frustum_tuned_md_b | 1601.7 | 1601.7 | 1659.2 | 1659.2 | 1.2761 | 1.0018 | 1.0022 | 40.0 | 144169.0 | 9174380 | 33537.2 | 0.00 | 0.00 |
| S40 | moving_0p1 | t_sun | 902.2 | 902.2 | 907.6 | 907.6 | 0.7208 | 0.5657 | 0.5666 | 40.0 | 95564.2 | 6082670 | 33537.2 | 0.00 | 0.00 |
| S40 | moving_1p0 | shadow_all | 1251.3 | 1251.3 | 1261.3 | 1261.3 | 1.0000 | 0.7835 | 0.7845 | 40.0 | 144169.0 | 9174380 | 33090.2 | 0.00 | 0.00 |
| S40 | moving_1p0 | grp_frustum_tuned | 1597.3 | 1597.3 | 1612.9 | 1612.9 | 1.2747 | 0.9986 | 1.0000 | 40.0 | 144169.0 | 9174380 | 33090.2 | 0.00 | 0.00 |
| S40 | moving_1p0 | grp_frustum_tuned_md | 1598.8 | 1598.8 | 1633.1 | 1633.1 | 1.2763 | 1.0000 | 1.0014 | 40.0 | 144169.0 | 9174380 | 33090.2 | 0.00 | 0.00 |
| S40 | moving_1p0 | grp_frustum_tuned_md_b | 1598.6 | 1598.6 | 1634.3 | 1634.3 | 1.2763 | 1.0005 | 1.0007 | 40.0 | 144169.0 | 9174380 | 33090.2 | 0.00 | 0.00 |
| S40 | moving_1p0 | t_sun | 901.2 | 901.2 | 907.3 | 907.3 | 0.7191 | 0.5642 | 0.5645 | 40.0 | 95433.5 | 6074570 | 33090.2 | 0.00 | 0.00 |
| S160 | fixed | shadow_all | 5154.1 | 5154.1 | 5198.7 | 5198.7 | 1.0000 | 0.7709 | 0.7706 | 160.0 | 599325.0 | 38146900 | 78207.0 | 0.00 | 0.00 |
| S160 | fixed | grp_frustum_tuned | 6717.5 | 6717.5 | 7013.5 | 7013.5 | 1.2977 | 0.9997 | 1.0000 | 160.0 | 599325.0 | 38146900 | 78207.0 | 0.00 | 0.00 |
| S160 | fixed | grp_frustum_tuned_md | 6707.1 | 6707.1 | 6860.0 | 6860.0 | 1.2972 | 1.0000 | 1.0003 | 160.0 | 599325.0 | 38146900 | 78207.0 | 0.00 | 0.00 |
| S160 | fixed | grp_frustum_tuned_md_b | 6722.7 | 6722.7 | 6913.9 | 6913.9 | 1.2976 | 1.0001 | 0.9989 | 160.0 | 599325.0 | 38146900 | 78207.0 | 0.00 | 0.00 |
| S160 | fixed | t_sun | 3742.6 | 3742.6 | 3746.2 | 3746.2 | 0.7273 | 0.5545 | 0.5549 | 160.0 | 396937.0 | 25270300 | 78207.0 | 0.00 | 0.00 |
| S160 | moving_0p1 | shadow_all | 5163.6 | 5163.6 | 5202.9 | 5202.9 | 1.0000 | 0.7681 | 0.7698 | 160.0 | 599325.0 | 38146900 | 78768.2 | 0.00 | 0.00 |
| S160 | moving_0p1 | grp_frustum_tuned | 6689.7 | 6689.7 | 6862.5 | 6862.5 | 1.2991 | 0.9992 | 1.0000 | 160.0 | 599325.0 | 38146900 | 78768.2 | 0.00 | 0.00 |
| S160 | moving_0p1 | grp_frustum_tuned_md | 6714.4 | 6714.4 | 6913.6 | 6913.6 | 1.3019 | 1.0000 | 1.0008 | 160.0 | 599325.0 | 38146900 | 78768.2 | 0.00 | 0.00 |
| S160 | moving_0p1 | grp_frustum_tuned_md_b | 6693.9 | 6693.9 | 6922.0 | 6922.0 | 1.2988 | 1.0008 | 0.9997 | 160.0 | 599325.0 | 38146900 | 78768.2 | 0.00 | 0.00 |
| S160 | moving_0p1 | t_sun | 3750.0 | 3750.0 | 3758.6 | 3758.6 | 0.7262 | 0.5539 | 0.5535 | 160.0 | 396739.0 | 25257800 | 78768.2 | 0.00 | 0.00 |
| S160 | moving_1p0 | shadow_all | 5165.8 | 5165.8 | 5189.9 | 5189.9 | 1.0000 | 0.7715 | 0.7722 | 160.0 | 599325.0 | 38146900 | 83399.8 | 0.00 | 0.00 |
| S160 | moving_1p0 | grp_frustum_tuned | 6690.6 | 6690.6 | 6817.1 | 6817.1 | 1.2951 | 1.0007 | 1.0000 | 160.0 | 599325.0 | 38146900 | 83399.8 | 0.00 | 0.00 |
| S160 | moving_1p0 | grp_frustum_tuned_md | 6707.2 | 6707.2 | 6894.0 | 6894.0 | 1.2962 | 1.0000 | 0.9993 | 160.0 | 599325.0 | 38146900 | 83399.8 | 0.00 | 0.00 |
| S160 | moving_1p0 | grp_frustum_tuned_md_b | 6715.7 | 6715.7 | 6853.7 | 6853.7 | 1.2997 | 1.0022 | 1.0023 | 160.0 | 599325.0 | 38146900 | 83399.8 | 0.00 | 0.00 |
| S160 | moving_1p0 | t_sun | 3752.1 | 3752.1 | 3760.6 | 3760.6 | 0.7262 | 0.5577 | 0.5585 | 160.0 | 396584.0 | 25248100 | 83399.8 | 0.25 | 0.00 |

## Conditional results (moving sun; decide nothing)

- sun turn 0.1 deg per frame: beats both baselines in every moving-sun cell measured (3 of 3 cells)
- beats both baselines on the 0.1 deg per frame sun at S10: median vs shadow_all 0.7088, vs grp_frustum_tuned_md 0.5586
- beats both baselines on the 0.1 deg per frame sun at S160: median vs shadow_all 0.7262, vs grp_frustum_tuned_md 0.5539
- beats both baselines on the 0.1 deg per frame sun at S40: median vs shadow_all 0.7208, vs grp_frustum_tuned_md 0.5657
- sun turn 1.0 deg per frame: beats both baselines in every moving-sun cell measured (3 of 3 cells)
- beats both baselines on the 1.0 deg per frame sun at S10: median vs shadow_all 0.7244, vs grp_frustum_tuned_md 0.5714
- beats both baselines on the 1.0 deg per frame sun at S160: median vs shadow_all 0.7262, vs grp_frustum_tuned_md 0.5577
- beats both baselines on the 1.0 deg per frame sun at S40: median vs shadow_all 0.7191, vs grp_frustum_tuned_md 0.5642

## Checks and table fill (reported; the shadow pixel lines of shadow_all, grp_frustum_tuned and grp_frustum_tuned_md are errors when not 0)

- [x149] SHADOW_ORDER_CHECK objects=10 meshes=9 res=4096 side=37.2957 covered_texels=378178 differing_texels=0
- [x149] SHADOW_ORDER_CHECK objects=160 meshes=9 res=4096 side=160.2541 covered_texels=344214 differing_texels=0
- [x149] SHADOW_ORDER_CHECK objects=40 meshes=9 res=4096 side=79.1778 covered_texels=334373 differing_texels=0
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
- [x149] SHADOW_CHECK arm=t_sun sun=116.5798,36.0340 differing_texels_pct=0.0000 wrongly_dropped_groups_pct=0.0011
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
- {'S10': ['[x149] MD_FLAGS_CHECK sun=222.3910,51.3306 differing_flags=0', '[x149] MD_FLAGS_CHECK sun=169.2327,59.1306 differing_flags=0', '[x149] MD_FLAGS_CHECK sun=116.5798,36.0340 differing_flags=0'], 'S160': ['[x149] MD_FLAGS_CHECK sun=222.3910,51.3306 differing_flags=0', '[x149] MD_FLAGS_CHECK sun=169.2327,59.1306 differing_flags=0', '[x149] MD_FLAGS_CHECK sun=116.5798,36.0340 differing_flags=0'], 'S40': ['[x149] MD_FLAGS_CHECK sun=222.3910,51.3306 differing_flags=0', '[x149] MD_FLAGS_CHECK sun=169.2327,59.1306 differing_flags=0', '[x149] MD_FLAGS_CHECK sun=116.5798,36.0340 differing_flags=0']}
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
