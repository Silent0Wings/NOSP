# Idea 199, step 1: the count (shaped validity region)

MEASUREMENT ONLY. PASS means the count is valid, never a win. The go / no-go read-out of the lopsidedness rule is reported in summary.md and never decides the verdict.

The go rule reads the RAW ladder reaches (the diagonal guard only changes the replay). Only ladder points on or inside the plane are tested; the diagonals are sideways quadrants only, with no radial-sideways diagonals.

## Lopsidedness per tier: raw reaches, median over anchors, per seed (1-point margin)

Sideways = mean of left, right, up, down; radial = mean of toward, away. A radial mean of 0 with sideways above 0 is an infinite ratio (kept). The go rule reads the worst seed's median per tier.

| tier | seed 1337 | seed 2024 | seed 7 | worst seed median | anchors | infinite | NaN | median anchor censored radial | verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 0.422 | 0.422 | 0.444 | 0.422 (seed 1337) | 324 | 0 | 0 | yes | NO GO |
| T250k | 0.300 | 0.350 | 0.350 | 0.300 (seed 1337) | 324 | 0 | 0 | yes | NO GO |
| T500k | 0.444 | 0.394 | 0.375 | 0.375 (seed 7) | 324 | 0 | 0 | no | NO GO |

## Read-out

**NO GO**: go if the worst seed's median sideways over radial raw reach ratio at the 1-point margin is at least 2 in EVERY size tier. A tier whose median anchor has a censored radial reach gives only an upper bound and passes only if its cautious ratio (censored reach held at the largest step) is still at least 2.

Ratio status: **still capped, ratio not trustworthy; toward capped by geometry on 100.0 % of anchors**. A direction counts as capped when more than 20 % of its anchor reaches (1-point margin) passed the largest ladder step, in any tier, seed or direction (table below). A capped reach is only a lower bound, so a capped ratio is not a measurement of the shape.

## Lopsidedness per tier and margin (all seeds pooled, raw reaches)

| tier | margin (points) | anchors | median ratio | share at or above 2 | median left/right | median up/down | censored share (toward, away, left, right, up, down) | diagonal failures per anchor | geometry failures per anchor | plane volume over winner volume |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| T100k | 0.5 | 324 | 0.389 | 0.006 | 1.000 | 0.500 | 0.00, 0.92, 0.07, 0.05, 0.03, 0.10 | 0.06 | 0.59 | 1769.1 |
| T100k | 1 | 324 | 0.444 | 0.000 | 1.000 | 0.500 | 0.00, 0.97, 0.14, 0.12, 0.05, 0.12 | 0.02 | 0.59 | 2358.9 |
| T100k | 2 | 324 | 0.500 | 0.000 | 1.000 | 1.000 | 0.00, 1.00, 0.19, 0.23, 0.10, 0.16 | 0.00 | 0.59 | 3538.3 |
| T250k | 0.5 | 324 | 0.250 | 0.003 | 1.000 | 0.500 | 0.00, 0.89, 0.00, 0.00, 0.00, 0.00 | 0.06 | 0.70 | 737.1 |
| T250k | 1 | 324 | 0.325 | 0.000 | 1.000 | 0.500 | 0.00, 0.98, 0.00, 0.01, 0.00, 0.02 | 0.00 | 0.70 | 1474.3 |
| T250k | 2 | 324 | 0.425 | 0.000 | 1.000 | 0.500 | 0.00, 1.00, 0.05, 0.04, 0.01, 0.06 | 0.01 | 0.70 | 2457.1 |
| T500k | 0.5 | 324 | 0.333 | 0.009 | 1.000 | 1.000 | 0.00, 0.89, 0.00, 0.00, 0.00, 0.00 | 0.10 | 0.80 | 1326.9 |
| T500k | 1 | 324 | 0.400 | 0.000 | 1.000 | 1.000 | 0.00, 0.96, 0.01, 0.01, 0.00, 0.00 | 0.01 | 0.80 | 1965.7 |
| T500k | 2 | 324 | 0.500 | 0.000 | 1.000 | 0.500 | 0.00, 1.00, 0.08, 0.08, 0.02, 0.06 | 0.00 | 0.80 | 3538.3 |

## Capped reaches (passed the largest step), per direction, tier and seed

Share of anchor reaches at the 1-point margin that passed the largest ladder step (censored; 2.56 radial, 2.56 sideways). Over 20 % in any cell: still capped, ratio not trustworthy.

| tier | seed | toward | away | left | right | up | down | toward at ceiling |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1337 | 0.000 | 0.963 | 0.148 | 0.120 | 0.056 | 0.120 | 1.000 |
| T100k | 2024 | 0.000 | 0.963 | 0.130 | 0.139 | 0.065 | 0.120 | 1.000 |
| T100k | 7 | 0.000 | 0.991 | 0.139 | 0.093 | 0.037 | 0.130 | 1.000 |
| T250k | 1337 | 0.000 | 0.972 | 0.000 | 0.009 | 0.000 | 0.009 | 1.000 |
| T250k | 2024 | 0.000 | 0.991 | 0.009 | 0.009 | 0.000 | 0.019 | 1.000 |
| T250k | 7 | 0.000 | 0.991 | 0.000 | 0.009 | 0.000 | 0.019 | 1.000 |
| T500k | 1337 | 0.000 | 0.954 | 0.019 | 0.019 | 0.000 | 0.000 | 1.000 |
| T500k | 2024 | 0.000 | 0.944 | 0.000 | 0.000 | 0.000 | 0.009 | 1.000 |
| T500k | 7 | 0.000 | 0.972 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |

## Capped shares per distance band (all tiers and seeds pooled)

Toward ceiling: the geometric ceiling of the toward reach at the band's median anchor distance (the largest toward step that keeps the eye in front of the object and outside the bounding sphere). Toward at ceiling: the share of anchors whose toward reach equals that ceiling for their own distance.

| band | anchors | toward ceiling | toward at ceiling | capped toward | capped away | capped left | capped right | capped up | capped down |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| near (under 2.83 units) | 339 | 0.32 | 1.000 | 0.000 | 1.000 | 0.065 | 0.065 | 0.038 | 0.047 |
| mid (2.83 to 5.66 units) | 321 | 0.64 | 1.000 | 0.000 | 1.000 | 0.044 | 0.031 | 0.012 | 0.047 |
| far (5.66 units or more) | 312 | 0.64 | 1.000 | 0.000 | 0.910 | 0.038 | 0.035 | 0.000 | 0.048 |

## Ratios and capped shares per tier, seed and distance band (1-point margin, anchors)

The go rule's declared ratio is unchanged and still decides. Alone, sideways over away and sideways over toward show what each radial reach does. The toward reach is capped by geometry: its ceiling can be the limit, so a short toward reach lowers the radial mean and can raise the declared ratio up to about twice the sideways-over-away value. Medians over anchors; a zero denominator gives infinity (kept).

| tier | seed | band | anchors | declared ratio | sideways over away | sideways over toward | toward ceiling | toward at ceiling | capped toward | capped away | capped left | capped right | capped up | capped down |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1337 | near (under 2.83 units) | 32 | 0.556 | 0.312 | 2.500 | 0.32 | 1.000 | 0.000 | 1.000 | 0.219 | 0.188 | 0.156 | 0.125 |
| T100k | 1337 | mid (2.83 to 5.66 units) | 39 | 0.350 | 0.219 | 0.875 | 0.64 | 1.000 | 0.000 | 1.000 | 0.103 | 0.077 | 0.026 | 0.103 |
| T100k | 1337 | far (5.66 units or more) | 37 | 0.350 | 0.219 | 0.750 | 0.64 | 1.000 | 0.000 | 0.892 | 0.135 | 0.108 | 0.000 | 0.135 |
| T100k | 2024 | near (under 2.83 units) | 32 | 0.556 | 0.312 | 2.500 | 0.32 | 1.000 | 0.000 | 1.000 | 0.219 | 0.188 | 0.156 | 0.125 |
| T100k | 2024 | mid (2.83 to 5.66 units) | 39 | 0.350 | 0.219 | 0.875 | 0.64 | 1.000 | 0.000 | 1.000 | 0.128 | 0.128 | 0.051 | 0.103 |
| T100k | 2024 | far (5.66 units or more) | 37 | 0.350 | 0.219 | 0.875 | 0.64 | 1.000 | 0.000 | 0.892 | 0.054 | 0.108 | 0.000 | 0.135 |
| T100k | 7 | near (under 2.83 units) | 32 | 0.556 | 0.312 | 2.500 | 0.32 | 1.000 | 0.000 | 1.000 | 0.156 | 0.156 | 0.094 | 0.156 |
| T100k | 7 | mid (2.83 to 5.66 units) | 39 | 0.350 | 0.219 | 0.875 | 0.64 | 1.000 | 0.000 | 1.000 | 0.128 | 0.051 | 0.026 | 0.103 |
| T100k | 7 | far (5.66 units or more) | 37 | 0.350 | 0.219 | 0.875 | 0.64 | 1.000 | 0.000 | 0.973 | 0.135 | 0.081 | 0.000 | 0.135 |
| T250k | 1337 | near (under 2.83 units) | 38 | 0.444 | 0.250 | 2.000 | 0.32 | 1.000 | 0.000 | 1.000 | 0.000 | 0.026 | 0.000 | 0.000 |
| T250k | 1337 | mid (2.83 to 5.66 units) | 35 | 0.250 | 0.156 | 0.625 | 0.64 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.029 |
| T250k | 1337 | far (5.66 units or more) | 35 | 0.225 | 0.141 | 0.500 | 0.64 | 1.000 | 0.000 | 0.914 | 0.000 | 0.000 | 0.000 | 0.000 |
| T250k | 2024 | near (under 2.83 units) | 38 | 0.472 | 0.266 | 2.125 | 0.32 | 1.000 | 0.000 | 1.000 | 0.026 | 0.026 | 0.000 | 0.026 |
| T250k | 2024 | mid (2.83 to 5.66 units) | 35 | 0.300 | 0.188 | 0.750 | 0.64 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.029 |
| T250k | 2024 | far (5.66 units or more) | 35 | 0.225 | 0.141 | 0.500 | 0.64 | 1.000 | 0.000 | 0.971 | 0.000 | 0.000 | 0.000 | 0.000 |
| T250k | 7 | near (under 2.83 units) | 38 | 0.444 | 0.250 | 2.000 | 0.32 | 1.000 | 0.000 | 1.000 | 0.000 | 0.026 | 0.000 | 0.026 |
| T250k | 7 | mid (2.83 to 5.66 units) | 35 | 0.300 | 0.188 | 0.750 | 0.64 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.029 |
| T250k | 7 | far (5.66 units or more) | 35 | 0.250 | 0.156 | 0.625 | 0.64 | 1.000 | 0.000 | 0.971 | 0.000 | 0.000 | 0.000 | 0.000 |
| T500k | 1337 | near (under 2.83 units) | 43 | 0.556 | 0.312 | 2.500 | 0.32 | 1.000 | 0.000 | 1.000 | 0.047 | 0.047 | 0.000 | 0.000 |
| T500k | 1337 | mid (2.83 to 5.66 units) | 33 | 0.350 | 0.219 | 0.875 | 0.64 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| T500k | 1337 | far (5.66 units or more) | 32 | 0.250 | 0.156 | 0.625 | 0.64 | 1.000 | 0.000 | 0.844 | 0.000 | 0.000 | 0.000 | 0.000 |
| T500k | 2024 | near (under 2.83 units) | 43 | 0.556 | 0.312 | 2.500 | 0.32 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.023 |
| T500k | 2024 | mid (2.83 to 5.66 units) | 33 | 0.350 | 0.219 | 0.875 | 0.64 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| T500k | 2024 | far (5.66 units or more) | 32 | 0.250 | 0.156 | 0.562 | 0.64 | 1.000 | 0.000 | 0.812 | 0.000 | 0.000 | 0.000 | 0.000 |
| T500k | 7 | near (under 2.83 units) | 43 | 0.444 | 0.250 | 2.000 | 0.32 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| T500k | 7 | mid (2.83 to 5.66 units) | 33 | 0.350 | 0.219 | 0.875 | 0.64 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| T500k | 7 | far (5.66 units or more) | 32 | 0.250 | 0.156 | 0.562 | 0.64 | 1.000 | 0.000 | 0.906 | 0.000 | 0.000 | 0.000 | 0.000 |

## Path-created points against the band median (raw reaches, 1-point margin)

324 points checked (12 per mesh in full mode). Deviation = |reach - band median| / band median, over the six raw reaches. Median 0.000, 90th percentile 0.750.

## Replay on 180's held paths (untimed)

Capacity 4 with least-recently-used eviction (winner 165's tuned store) for every arm except winner180_rule, which runs winner 180's own configuration (K 1, ring, arc2 prefetch). Stale share = wrongly hidden pixels over visible pixels on hit frames; own = the network's answer at the same frames; excess = stale minus own. Lead share = share of frames whose lead point lies outside every stored region (momentum arms only).

| tier | speed (deg/frame) | arm | hit rate | runs per frame | stale share | own share | excess over own | lead outside share | even zone (deg) | note |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 0.125 | even_wide__shaped | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a | 64.0 |  |
| T100k | 0.125 | even_wide__shaped_leave1.2 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a | 64.0 |  |
| T100k | 0.125 | even_wide__shaped_momentum_lead1 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a | 64.0 |  |
| T100k | 0.125 | even_wide__shaped_momentum_lead4 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a | 64.0 |  |
| T100k | 0.125 | shaped | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | shaped_leave1.2 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | shaped_momentum_lead1 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | 0.000 |  |  |
| T100k | 0.125 | shaped_momentum_lead4 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | 0.000 |  |  |
| T100k | 0.125 | winner180_rule | 0.984 | 0.016 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone2deg_cap4 | 0.875 | 0.125 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 0.125 | zone_12 | 0.969 | 0.031 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_16 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_24 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_3 | 0.909 | 0.091 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_32 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_4 | 0.938 | 0.062 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_48 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_6 | 0.953 | 0.047 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_64 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_8 | 0.969 | 0.031 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.5 | even_wide__shaped | 0.969 | 0.031 | 0.0006 | 0.0002 | 0.0003 | n/a | 48.0 |  |
| T100k | 0.5 | even_wide__shaped_leave1.2 | 0.969 | 0.031 | 0.0006 | 0.0002 | 0.0003 | n/a | 48.0 |  |
| T100k | 0.5 | even_wide__shaped_momentum_lead1 | 0.969 | 0.031 | 0.0006 | 0.0002 | 0.0003 | n/a | 48.0 |  |
| T100k | 0.5 | even_wide__shaped_momentum_lead4 | 0.969 | 0.031 | 0.0006 | 0.0002 | 0.0003 | n/a | 48.0 |  |
| T100k | 0.5 | shaped | 0.980 | 0.020 | 0.0012 | 0.0002 | 0.0010 | n/a |  |  |
| T100k | 0.5 | shaped_leave1.2 | 0.981 | 0.019 | 0.0012 | 0.0002 | 0.0010 | n/a |  |  |
| T100k | 0.5 | shaped_momentum_lead1 | 0.981 | 0.019 | 0.0012 | 0.0002 | 0.0010 | 0.007 |  |  |
| T100k | 0.5 | shaped_momentum_lead4 | 0.981 | 0.019 | 0.0012 | 0.0002 | 0.0010 | 0.018 |  |  |
| T100k | 0.5 | winner180_rule | 0.976 | 0.024 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone2deg_cap4 | 0.608 | 0.392 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 0.5 | zone_12 | 0.910 | 0.090 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_16 | 0.938 | 0.062 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_24 | 0.953 | 0.047 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_3 | 0.715 | 0.285 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 0.5 | zone_32 | 0.969 | 0.031 | 0.0003 | 0.0002 | 0.0001 | n/a |  |  |
| T100k | 0.5 | zone_4 | 0.776 | 0.224 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 0.5 | zone_48 | 0.969 | 0.031 | 0.0006 | 0.0002 | 0.0003 | n/a |  |  |
| T100k | 0.5 | zone_6 | 0.843 | 0.157 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 0.5 | zone_64 | 0.984 | 0.016 | 0.0014 | 0.0002 | 0.0012 | n/a |  |  |
| T100k | 0.5 | zone_8 | 0.875 | 0.125 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 2 | even_wide__shaped | 0.938 | 0.062 | 0.0017 | 0.0003 | 0.0014 | n/a | 64.0 |  |
| T100k | 2 | even_wide__shaped_leave1.2 | 0.938 | 0.062 | 0.0017 | 0.0003 | 0.0014 | n/a | 64.0 |  |
| T100k | 2 | even_wide__shaped_momentum_lead1 | 0.938 | 0.062 | 0.0017 | 0.0003 | 0.0014 | n/a | 64.0 |  |
| T100k | 2 | even_wide__shaped_momentum_lead4 | 0.938 | 0.062 | 0.0017 | 0.0003 | 0.0014 | n/a | 64.0 |  |
| T100k | 2 | shaped | 0.922 | 0.078 | 0.0028 | 0.0003 | 0.0025 | n/a |  |  |
| T100k | 2 | shaped_leave1.2 | 0.931 | 0.069 | 0.0049 | 0.0003 | 0.0047 | n/a |  |  |
| T100k | 2 | shaped_momentum_lead1 | 0.931 | 0.069 | 0.0049 | 0.0003 | 0.0047 | 0.113 |  |  |
| T100k | 2 | shaped_momentum_lead4 | 0.931 | 0.069 | 0.0049 | 0.0003 | 0.0047 | 0.292 |  |  |
| T100k | 2 | winner180_rule | 0.953 | 0.047 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T100k | 2 | zone2deg_cap4 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_12 | 0.716 | 0.284 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_16 | 0.775 | 0.225 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_24 | 0.843 | 0.157 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_3 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_32 | 0.875 | 0.125 | 0.0004 | 0.0003 | 0.0001 | n/a |  |  |
| T100k | 2 | zone_4 | 0.364 | 0.636 | 0.0003 | 0.0003 | -0.0000 | n/a |  |  |
| T100k | 2 | zone_48 | 0.910 | 0.090 | 0.0008 | 0.0003 | 0.0005 | n/a |  |  |
| T100k | 2 | zone_6 | 0.500 | 0.500 | 0.0003 | 0.0003 | -0.0000 | n/a |  |  |
| T100k | 2 | zone_64 | 0.938 | 0.062 | 0.0017 | 0.0003 | 0.0014 | n/a |  |  |
| T100k | 2 | zone_8 | 0.606 | 0.394 | 0.0003 | 0.0003 | -0.0000 | n/a |  |  |
| T250k | 0.125 | even_wide__shaped | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a | 64.0 |  |
| T250k | 0.125 | even_wide__shaped_leave1.2 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a | 64.0 |  |
| T250k | 0.125 | even_wide__shaped_momentum_lead1 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a | 64.0 |  |
| T250k | 0.125 | even_wide__shaped_momentum_lead4 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a | 64.0 |  |
| T250k | 0.125 | shaped | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a |  |  |
| T250k | 0.125 | shaped_leave1.2 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a |  |  |
| T250k | 0.125 | shaped_momentum_lead1 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | 0.000 |  |  |
| T250k | 0.125 | shaped_momentum_lead4 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | 0.000 |  |  |
| T250k | 0.125 | winner180_rule | 0.984 | 0.016 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone2deg_cap4 | 0.875 | 0.125 | 0.0006 | 0.0006 | -0.0000 | n/a |  |  |
| T250k | 0.125 | zone_12 | 0.969 | 0.031 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone_16 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a |  |  |
| T250k | 0.125 | zone_24 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a |  |  |
| T250k | 0.125 | zone_3 | 0.910 | 0.090 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone_32 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a |  |  |
| T250k | 0.125 | zone_4 | 0.938 | 0.062 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone_48 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a |  |  |
| T250k | 0.125 | zone_6 | 0.953 | 0.047 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone_64 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a |  |  |
| T250k | 0.125 | zone_8 | 0.969 | 0.031 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.5 | even_wide__shaped | 0.969 | 0.031 | 0.0014 | 0.0006 | 0.0007 | n/a | 48.0 |  |
| T250k | 0.5 | even_wide__shaped_leave1.2 | 0.969 | 0.031 | 0.0014 | 0.0006 | 0.0007 | n/a | 48.0 |  |
| T250k | 0.5 | even_wide__shaped_momentum_lead1 | 0.969 | 0.031 | 0.0014 | 0.0006 | 0.0007 | n/a | 48.0 |  |
| T250k | 0.5 | even_wide__shaped_momentum_lead4 | 0.969 | 0.031 | 0.0014 | 0.0006 | 0.0007 | n/a | 48.0 |  |
| T250k | 0.5 | shaped | 0.972 | 0.028 | 0.0019 | 0.0006 | 0.0012 | n/a |  |  |
| T250k | 0.5 | shaped_leave1.2 | 0.973 | 0.027 | 0.0020 | 0.0006 | 0.0013 | n/a |  |  |
| T250k | 0.5 | shaped_momentum_lead1 | 0.973 | 0.027 | 0.0020 | 0.0006 | 0.0013 | 0.023 |  |  |
| T250k | 0.5 | shaped_momentum_lead4 | 0.973 | 0.027 | 0.0020 | 0.0006 | 0.0013 | 0.058 |  |  |
| T250k | 0.5 | winner180_rule | 0.977 | 0.023 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone2deg_cap4 | 0.608 | 0.392 | 0.0006 | 0.0006 | -0.0000 | n/a |  |  |
| T250k | 0.5 | zone_12 | 0.910 | 0.090 | 0.0007 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone_16 | 0.938 | 0.062 | 0.0007 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone_24 | 0.953 | 0.047 | 0.0008 | 0.0006 | 0.0001 | n/a |  |  |
| T250k | 0.5 | zone_3 | 0.715 | 0.285 | 0.0006 | 0.0006 | -0.0000 | n/a |  |  |
| T250k | 0.5 | zone_32 | 0.969 | 0.031 | 0.0009 | 0.0006 | 0.0003 | n/a |  |  |
| T250k | 0.5 | zone_4 | 0.776 | 0.224 | 0.0006 | 0.0006 | -0.0000 | n/a |  |  |
| T250k | 0.5 | zone_48 | 0.969 | 0.031 | 0.0014 | 0.0006 | 0.0007 | n/a |  |  |
| T250k | 0.5 | zone_6 | 0.843 | 0.157 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone_64 | 0.984 | 0.016 | 0.0028 | 0.0006 | 0.0022 | n/a |  |  |
| T250k | 0.5 | zone_8 | 0.875 | 0.125 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 2 | even_wide__shaped | 0.910 | 0.090 | 0.0017 | 0.0008 | 0.0009 | n/a | 48.0 |  |
| T250k | 2 | even_wide__shaped_leave1.2 | 0.910 | 0.090 | 0.0017 | 0.0008 | 0.0009 | n/a | 48.0 |  |
| T250k | 2 | even_wide__shaped_momentum_lead1 | 0.910 | 0.090 | 0.0017 | 0.0008 | 0.0009 | n/a | 48.0 |  |
| T250k | 2 | even_wide__shaped_momentum_lead4 | 0.910 | 0.090 | 0.0017 | 0.0008 | 0.0009 | n/a | 48.0 |  |
| T250k | 2 | shaped | 0.894 | 0.106 | 0.0020 | 0.0008 | 0.0012 | n/a |  |  |
| T250k | 2 | shaped_leave1.2 | 0.909 | 0.091 | 0.0026 | 0.0008 | 0.0018 | n/a |  |  |
| T250k | 2 | shaped_momentum_lead1 | 0.909 | 0.091 | 0.0026 | 0.0008 | 0.0018 | 0.158 |  |  |
| T250k | 2 | shaped_momentum_lead4 | 0.909 | 0.091 | 0.0026 | 0.0008 | 0.0018 | 0.408 |  |  |
| T250k | 2 | winner180_rule | 0.953 | 0.047 | 0.0008 | 0.0008 | 0.0000 | n/a |  |  |
| T250k | 2 | zone2deg_cap4 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T250k | 2 | zone_12 | 0.715 | 0.285 | 0.0008 | 0.0008 | 0.0000 | n/a |  |  |
| T250k | 2 | zone_16 | 0.775 | 0.225 | 0.0008 | 0.0008 | 0.0000 | n/a |  |  |
| T250k | 2 | zone_24 | 0.843 | 0.157 | 0.0009 | 0.0008 | 0.0001 | n/a |  |  |
| T250k | 2 | zone_3 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T250k | 2 | zone_32 | 0.875 | 0.125 | 0.0010 | 0.0008 | 0.0003 | n/a |  |  |
| T250k | 2 | zone_4 | 0.365 | 0.635 | 0.0008 | 0.0008 | -0.0000 | n/a |  |  |
| T250k | 2 | zone_48 | 0.910 | 0.090 | 0.0017 | 0.0008 | 0.0009 | n/a |  |  |
| T250k | 2 | zone_6 | 0.500 | 0.500 | 0.0008 | 0.0008 | -0.0000 | n/a |  |  |
| T250k | 2 | zone_64 | 0.938 | 0.062 | 0.0031 | 0.0008 | 0.0023 | n/a |  |  |
| T250k | 2 | zone_8 | 0.607 | 0.393 | 0.0008 | 0.0008 | 0.0000 | n/a |  |  |
| T500k | 0.125 | even_wide__shaped | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a | 64.0 |  |
| T500k | 0.125 | even_wide__shaped_leave1.2 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a | 64.0 |  |
| T500k | 0.125 | even_wide__shaped_momentum_lead1 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a | 64.0 |  |
| T500k | 0.125 | even_wide__shaped_momentum_lead4 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a | 64.0 |  |
| T500k | 0.125 | shaped | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | shaped_leave1.2 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | shaped_momentum_lead1 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | 0.000 |  |  |
| T500k | 0.125 | shaped_momentum_lead4 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | 0.000 |  |  |
| T500k | 0.125 | winner180_rule | 0.984 | 0.016 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone2deg_cap4 | 0.875 | 0.125 | 0.0006 | 0.0006 | -0.0000 | n/a |  |  |
| T500k | 0.125 | zone_12 | 0.969 | 0.031 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_16 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_24 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_3 | 0.910 | 0.090 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_32 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_4 | 0.938 | 0.062 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_48 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_6 | 0.953 | 0.047 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_64 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_8 | 0.969 | 0.031 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.5 | even_wide__shaped | 0.969 | 0.031 | 0.0011 | 0.0007 | 0.0005 | n/a | 48.0 |  |
| T500k | 0.5 | even_wide__shaped_leave1.2 | 0.969 | 0.031 | 0.0011 | 0.0007 | 0.0005 | n/a | 48.0 |  |
| T500k | 0.5 | even_wide__shaped_momentum_lead1 | 0.969 | 0.031 | 0.0011 | 0.0007 | 0.0005 | n/a | 48.0 |  |
| T500k | 0.5 | even_wide__shaped_momentum_lead4 | 0.969 | 0.031 | 0.0011 | 0.0007 | 0.0005 | n/a | 48.0 |  |
| T500k | 0.5 | shaped | 0.976 | 0.024 | 0.0015 | 0.0006 | 0.0009 | n/a |  |  |
| T500k | 0.5 | shaped_leave1.2 | 0.977 | 0.023 | 0.0016 | 0.0006 | 0.0009 | n/a |  |  |
| T500k | 0.5 | shaped_momentum_lead1 | 0.977 | 0.023 | 0.0016 | 0.0006 | 0.0009 | 0.014 |  |  |
| T500k | 0.5 | shaped_momentum_lead4 | 0.977 | 0.023 | 0.0016 | 0.0006 | 0.0009 | 0.035 |  |  |
| T500k | 0.5 | winner180_rule | 0.976 | 0.024 | 0.0007 | 0.0007 | 0.0000 | n/a |  |  |
| T500k | 0.5 | zone2deg_cap4 | 0.607 | 0.393 | 0.0006 | 0.0007 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_12 | 0.910 | 0.090 | 0.0007 | 0.0007 | 0.0000 | n/a |  |  |
| T500k | 0.5 | zone_16 | 0.938 | 0.062 | 0.0007 | 0.0007 | 0.0000 | n/a |  |  |
| T500k | 0.5 | zone_24 | 0.953 | 0.047 | 0.0007 | 0.0007 | 0.0001 | n/a |  |  |
| T500k | 0.5 | zone_3 | 0.714 | 0.286 | 0.0007 | 0.0007 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_32 | 0.969 | 0.031 | 0.0008 | 0.0007 | 0.0002 | n/a |  |  |
| T500k | 0.5 | zone_4 | 0.776 | 0.224 | 0.0007 | 0.0007 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_48 | 0.969 | 0.031 | 0.0011 | 0.0007 | 0.0005 | n/a |  |  |
| T500k | 0.5 | zone_6 | 0.843 | 0.157 | 0.0007 | 0.0007 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_64 | 0.984 | 0.016 | 0.0020 | 0.0007 | 0.0013 | n/a |  |  |
| T500k | 0.5 | zone_8 | 0.875 | 0.125 | 0.0007 | 0.0007 | 0.0000 | n/a |  |  |
| T500k | 2 | even_wide__shaped | 0.910 | 0.090 | 0.0017 | 0.0010 | 0.0007 | n/a | 48.0 |  |
| T500k | 2 | even_wide__shaped_leave1.2 | 0.938 | 0.062 | 0.0027 | 0.0010 | 0.0017 | n/a | 64.0 |  |
| T500k | 2 | even_wide__shaped_momentum_lead1 | 0.938 | 0.062 | 0.0027 | 0.0010 | 0.0017 | n/a | 64.0 |  |
| T500k | 2 | even_wide__shaped_momentum_lead4 | 0.938 | 0.062 | 0.0027 | 0.0010 | 0.0017 | n/a | 64.0 |  |
| T500k | 2 | shaped | 0.905 | 0.095 | 0.0023 | 0.0010 | 0.0013 | n/a |  |  |
| T500k | 2 | shaped_leave1.2 | 0.920 | 0.080 | 0.0044 | 0.0010 | 0.0035 | n/a |  |  |
| T500k | 2 | shaped_momentum_lead1 | 0.920 | 0.080 | 0.0044 | 0.0010 | 0.0035 | 0.138 |  |  |
| T500k | 2 | shaped_momentum_lead4 | 0.920 | 0.080 | 0.0044 | 0.0010 | 0.0035 | 0.357 |  |  |
| T500k | 2 | winner180_rule | 0.953 | 0.047 | 0.0010 | 0.0010 | 0.0000 | n/a |  |  |
| T500k | 2 | zone2deg_cap4 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_12 | 0.715 | 0.285 | 0.0010 | 0.0010 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_16 | 0.774 | 0.226 | 0.0010 | 0.0010 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_24 | 0.843 | 0.157 | 0.0011 | 0.0010 | 0.0001 | n/a |  |  |
| T500k | 2 | zone_3 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_32 | 0.875 | 0.125 | 0.0012 | 0.0010 | 0.0002 | n/a |  |  |
| T500k | 2 | zone_4 | 0.363 | 0.637 | 0.0010 | 0.0010 | -0.0000 | n/a |  |  |
| T500k | 2 | zone_48 | 0.910 | 0.090 | 0.0017 | 0.0010 | 0.0007 | n/a |  |  |
| T500k | 2 | zone_6 | 0.500 | 0.500 | 0.0010 | 0.0010 | -0.0000 | n/a |  |  |
| T500k | 2 | zone_64 | 0.938 | 0.062 | 0.0027 | 0.0010 | 0.0017 | n/a |  |  |
| T500k | 2 | zone_8 | 0.606 | 0.394 | 0.0010 | 0.0010 | -0.0000 | n/a |  |  |

## Validity

Mesh and seed units with covered poses and shares in [0, 1]: 27 of 27.

## Time (reported only)

| stage | seconds |
|---|---:|
| source | 0.1 |
| probes | 10.3 |
| truth | 107.8 |
| anchors | 113.3 |
| reaches | 5.9 |
| replay | 570.3 |
| summary | 0.1 |

| tool call | rows | seconds | rows per second |
|---|---:|---:|---:|
| T100k_1 labels | 31523 | 9.8 | 3206.8 |
| T100k_2 labels | 31544 | 9.3 | 3384.5 |
| T100k_3 labels | 31548 | 9.8 | 3215.9 |
| T250k_1 labels | 31529 | 11.4 | 2756.0 |
| T250k_2 labels | 31533 | 10.8 | 2933.3 |
| T250k_3 labels | 31541 | 10.7 | 2942.3 |
| T500k_1 labels | 31542 | 15.4 | 2048.2 |
| T500k_2 labels | 31528 | 15.8 | 1998.0 |
| T500k_3 labels | 31526 | 14.5 | 2180.2 |
| T100k_1 infer seed 1337 | 26759 | 3.6 | 7392.0 |
| T100k_1 infer seed 2024 | 26759 | 3.6 | 7371.6 |
| T100k_1 infer seed 7 | 26759 | 2.5 | 10922.0 |
| T100k_2 infer seed 1337 | 26776 | 3.7 | 7315.8 |
| T100k_2 infer seed 2024 | 26776 | 3.4 | 7875.3 |
| T100k_2 infer seed 7 | 26776 | 3.6 | 7335.9 |
| T100k_3 infer seed 1337 | 26780 | 3.6 | 7501.4 |
| T100k_3 infer seed 2024 | 26780 | 3.6 | 7397.8 |
| T100k_3 infer seed 7 | 26780 | 3.3 | 8214.7 |
| T250k_1 infer seed 1337 | 26765 | 4.1 | 6576.2 |
| T250k_1 infer seed 2024 | 26765 | 3.7 | 7292.9 |
| T250k_1 infer seed 7 | 26765 | 4.1 | 6544.0 |
| T250k_2 infer seed 1337 | 26767 | 3.9 | 6793.7 |
| T250k_2 infer seed 2024 | 26767 | 3.9 | 6810.9 |
| T250k_2 infer seed 7 | 26767 | 3.9 | 6810.9 |
| T250k_3 infer seed 1337 | 26771 | 3.9 | 6935.5 |
| T250k_3 infer seed 2024 | 26771 | 3.9 | 6953.5 |
| T250k_3 infer seed 7 | 26771 | 4.0 | 6743.3 |
| T500k_1 infer seed 1337 | 26774 | 4.9 | 5441.9 |
| T500k_1 infer seed 2024 | 26774 | 4.5 | 6016.6 |
| T500k_1 infer seed 7 | 26774 | 4.7 | 5720.9 |
| T500k_2 infer seed 1337 | 26762 | 4.8 | 5552.3 |
| T500k_2 infer seed 2024 | 26762 | 4.5 | 5907.7 |
| T500k_2 infer seed 7 | 26762 | 4.8 | 5517.9 |
| T500k_3 infer seed 1337 | 26770 | 4.3 | 6225.6 |
| T500k_3 infer seed 2024 | 26770 | 4.8 | 5553.9 |
| T500k_3 infer seed 7 | 26770 | 4.6 | 5845.0 |

## What the count does not cover

- Frame time: nothing is timed here. The tool rows above are timing of the tool calls only.
- Far probes: at 8 units the away 2.56 probe leaves the object about 43 pixels in radius (1024 by 1024 image, 45 degree fovy). Small parts drop to zero pixels there, so their holes weigh nothing, which favours long away reaches.
- Sideways and diagonal probes orbit the eye round the object centre at constant distance (since 2026-11-27); the first count shifted the eye, which also moved it away by sqrt(1 + q^2).
- The stored answers and the truth are idea 149's tool, not a render of the full scene.
- A radial probe past the object (toward 1.28 and 2.56) is kept when its camera stands outside the bounding sphere; it is a camera on the far side, judged by position only.
- Momentum: the lead point only chooses among containing stored points; with capacity 4 that choice can act, and the lead outside share and frame counts show how often the lead point lies in no stored region.
- Winner 180's rule runs its arc2 prefetch from its own trace (decisions depend on eyes only); the replay has no frame time, and the prefetch runs are counted as network work, not timed.
- Winner 165's tuned zone is 4 degrees; the sphere and shaped arms here use the 2 degree zone of winner 180 at capacity 4, so the like-for-like reference is zone2deg_cap4.

A passing validity gate means the count is valid. It never means that a method wins.
