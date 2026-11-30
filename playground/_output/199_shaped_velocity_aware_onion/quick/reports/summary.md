# Idea 199, step 1: the count (shaped validity region)

MEASUREMENT ONLY. PASS means the count is valid, never a win. The go / no-go read-out of the lopsidedness rule is reported in summary.md and never decides the verdict.

The go rule reads the RAW ladder reaches (the diagonal guard only changes the replay). Only ladder points on or inside the plane are tested; the diagonals are sideways quadrants only, with no radial-sideways diagonals.

QUICK RUN: one mesh per tier, few anchors, one seed, two views per path. Wiring only, never a result.

## Lopsidedness per tier: raw reaches, median over anchors, per seed (1-point margin)

Sideways = mean of left, right, up, down; radial = mean of toward, away. A radial mean of 0 with sideways above 0 is an infinite ratio (kept). The go rule reads the worst seed's median per tier.

| tier | seed 1337 | worst seed median | anchors | infinite | NaN | median anchor censored radial | verdict |
|---|---:|---:|---:|---:|---:|---|
| T100k | 0.369 | 0.369 (seed 1337) | 4 | 0 | 0 | yes | NO GO |
| T250k | 0.403 | 0.403 (seed 1337) | 4 | 0 | 0 | yes | NO GO |
| T500k | 0.496 | 0.496 (seed 1337) | 4 | 0 | 0 | yes | NO GO |

## Read-out

**NO GO**: go if the worst seed's median sideways over radial raw reach ratio at the 1-point margin is at least 2 in EVERY size tier. A tier whose median anchor has a censored radial reach gives only an upper bound and passes only if its cautious ratio (censored reach held at the largest step) is still at least 2.

Ratio status: **still capped, ratio not trustworthy; toward capped by geometry on 100.0 % of anchors**. A direction counts as capped when more than 20 % of its anchor reaches (1-point margin) passed the largest ladder step, in any tier, seed or direction (table below). A capped reach is only a lower bound, so a capped ratio is not a measurement of the shape.

## Lopsidedness per tier and margin (all seeds pooled, raw reaches)

| tier | margin (points) | anchors | median ratio | share at or above 2 | median left/right | median up/down | censored share (toward, away, left, right, up, down) | diagonal failures per anchor | geometry failures per anchor | plane volume over winner volume |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| T100k | 0.5 | 4 | 0.319 | 0.000 | 1.000 | 0.750 | 0.00, 1.00, 0.00, 0.00, 0.00, 0.00 | 0.00 | 1.00 | 1376.0 |
| T100k | 1 | 4 | 0.369 | 0.000 | 2.000 | 0.750 | 0.00, 1.00, 0.00, 0.00, 0.00, 0.00 | 0.00 | 1.00 | 1867.4 |
| T100k | 2 | 4 | 0.425 | 0.000 | 1.500 | 0.750 | 0.00, 1.00, 0.00, 0.00, 0.00, 0.25 | 0.00 | 1.00 | 2309.7 |
| T250k | 0.5 | 4 | 0.257 | 0.000 | 1.500 | 0.750 | 0.00, 0.75, 0.00, 0.00, 0.00, 0.00 | 0.00 | 1.00 | 442.3 |
| T250k | 1 | 4 | 0.403 | 0.000 | 1.000 | 0.750 | 0.00, 0.75, 0.00, 0.00, 0.00, 0.00 | 0.00 | 1.00 | 1179.4 |
| T250k | 2 | 4 | 0.319 | 0.000 | 1.000 | 0.500 | 0.00, 1.00, 0.00, 0.00, 0.00, 0.00 | 0.00 | 1.00 | 1376.0 |
| T500k | 0.5 | 4 | 0.410 | 0.000 | 1.000 | 0.750 | 0.00, 0.75, 0.00, 0.00, 0.00, 0.00 | 0.00 | 1.00 | 1670.9 |
| T500k | 1 | 4 | 0.496 | 0.000 | 2.000 | 0.500 | 0.00, 1.00, 0.25, 0.25, 0.00, 0.25 | 0.00 | 1.00 | 3472.8 |
| T500k | 2 | 4 | 0.583 | 0.000 | 1.500 | 0.750 | 0.00, 1.00, 0.25, 0.25, 0.25, 0.25 | 0.00 | 1.00 | 4619.4 |

## Capped reaches (passed the largest step), per direction, tier and seed

Share of anchor reaches at the 1-point margin that passed the largest ladder step (censored; 2.56 radial, 2.56 sideways). Over 20 % in any cell: still capped, ratio not trustworthy.

| tier | seed | toward | away | left | right | up | down | toward at ceiling |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1337 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| T250k | 1337 | 0.000 | 0.750 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| T500k | 1337 | 0.000 | 1.000 | 0.250 | 0.250 | 0.000 | 0.250 | 1.000 |

## Capped shares per distance band (all tiers and seeds pooled)

Toward ceiling: the geometric ceiling of the toward reach at the band's median anchor distance (the largest toward step that keeps the eye in front of the object and outside the bounding sphere). Toward at ceiling: the share of anchors whose toward reach equals that ceiling for their own distance.

| band | anchors | toward ceiling | toward at ceiling | capped toward | capped away | capped left | capped right | capped up | capped down |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| near (under 2.83 units) | 6 | 0.32 | 1.000 | 0.000 | 1.000 | 0.167 | 0.167 | 0.000 | 0.167 |
| mid (2.83 to 5.66 units) | 1 | 0.64 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| far (5.66 units or more) | 5 | 0.64 | 1.000 | 0.000 | 0.800 | 0.000 | 0.000 | 0.000 | 0.000 |

## Ratios and capped shares per tier, seed and distance band (1-point margin, anchors)

The go rule's declared ratio is unchanged and still decides. Alone, sideways over away and sideways over toward show what each radial reach does. The toward reach is capped by geometry: its ceiling can be the limit, so a short toward reach lowers the radial mean and can raise the declared ratio up to about twice the sideways-over-away value. Medians over anchors; a zero denominator gives infinity (kept).

| tier | seed | band | anchors | declared ratio | sideways over away | sideways over toward | toward ceiling | toward at ceiling | capped toward | capped away | capped left | capped right | capped up | capped down |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1337 | near (under 2.83 units) | 2 | 0.528 | 0.297 | 2.375 | 0.32 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| T100k | 1337 | mid (2.83 to 5.66 units) | 1 | 0.350 | 0.219 | 0.875 | 0.64 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| T100k | 1337 | far (5.66 units or more) | 1 | 0.300 | 0.188 | 0.750 | 0.64 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| T250k | 1337 | near (under 2.83 units) | 2 | 0.417 | 0.234 | 1.875 | 0.32 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| T250k | 1337 | far (5.66 units or more) | 2 | 0.296 | 0.211 | 0.531 | 0.64 | 1.000 | 0.000 | 0.500 | 0.000 | 0.000 | 0.000 | 0.000 |
| T500k | 1337 | near (under 2.83 units) | 2 | 1.111 | 0.625 | 5.000 | 0.32 | 1.000 | 0.000 | 1.000 | 0.500 | 0.500 | 0.000 | 0.500 |
| T500k | 1337 | far (5.66 units or more) | 2 | 0.312 | 0.195 | 0.781 | 0.64 | 1.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 |

## Path-created points against the band median (raw reaches, 1-point margin)

6 points checked (12 per mesh in full mode). Deviation = |reach - band median| / band median, over the six raw reaches. Median 0.100, 90th percentile 0.633.

## Replay on 180's held paths (untimed)

Capacity 4 with least-recently-used eviction (winner 165's tuned store) for every arm except winner180_rule, which runs winner 180's own configuration (K 1, ring, arc2 prefetch). Stale share = wrongly hidden pixels over visible pixels on hit frames; own = the network's answer at the same frames; excess = stale minus own. Lead share = share of frames whose lead point lies outside every stored region (momentum arms only).

| tier | speed (deg/frame) | arm | hit rate | runs per frame | stale share | own share | excess over own | lead outside share | even zone (deg) | note |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 0.125 | even_wide__shaped | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | n/a | 64.0 |  |
| T100k | 0.125 | even_wide__shaped_leave1.2 | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | n/a | 64.0 |  |
| T100k | 0.125 | even_wide__shaped_momentum_lead1 | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | n/a | 64.0 |  |
| T100k | 0.125 | even_wide__shaped_momentum_lead4 | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | n/a | 64.0 |  |
| T100k | 0.125 | shaped | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | shaped_leave1.2 | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | shaped_momentum_lead1 | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | 0.000 |  |  |
| T100k | 0.125 | shaped_momentum_lead4 | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | 0.000 |  |  |
| T100k | 0.125 | winner180_rule | 0.984 | 0.016 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone2deg_cap4 | 0.875 | 0.125 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_12 | 0.969 | 0.031 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_16 | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_24 | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_3 | 0.906 | 0.094 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_32 | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_4 | 0.938 | 0.062 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_48 | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_6 | 0.953 | 0.047 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_64 | 0.984 | 0.016 | 0.0002 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_8 | 0.969 | 0.031 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.5 | even_wide__shaped | 0.984 | 0.016 | 0.0034 | 0.0001 | 0.0033 | n/a | 64.0 |  |
| T100k | 0.5 | even_wide__shaped_leave1.2 | 0.984 | 0.016 | 0.0034 | 0.0001 | 0.0033 | n/a | 64.0 |  |
| T100k | 0.5 | even_wide__shaped_momentum_lead1 | 0.984 | 0.016 | 0.0034 | 0.0001 | 0.0033 | n/a | 64.0 |  |
| T100k | 0.5 | even_wide__shaped_momentum_lead4 | 0.984 | 0.016 | 0.0034 | 0.0001 | 0.0033 | n/a | 64.0 |  |
| T100k | 0.5 | shaped | 0.984 | 0.016 | 0.0034 | 0.0001 | 0.0033 | n/a |  |  |
| T100k | 0.5 | shaped_leave1.2 | 0.984 | 0.016 | 0.0034 | 0.0001 | 0.0033 | n/a |  |  |
| T100k | 0.5 | shaped_momentum_lead1 | 0.984 | 0.016 | 0.0034 | 0.0001 | 0.0033 | 0.000 |  |  |
| T100k | 0.5 | shaped_momentum_lead4 | 0.984 | 0.016 | 0.0034 | 0.0001 | 0.0033 | 0.000 |  |  |
| T100k | 0.5 | winner180_rule | 0.969 | 0.031 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone2deg_cap4 | 0.602 | 0.398 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_12 | 0.906 | 0.094 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_16 | 0.938 | 0.062 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_24 | 0.953 | 0.047 | 0.0002 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_3 | 0.719 | 0.281 | 0.0001 | 0.0001 | -0.0000 | n/a |  |  |
| T100k | 0.5 | zone_32 | 0.969 | 0.031 | 0.0002 | 0.0001 | 0.0001 | n/a |  |  |
| T100k | 0.5 | zone_4 | 0.773 | 0.227 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_48 | 0.969 | 0.031 | 0.0007 | 0.0001 | 0.0006 | n/a |  |  |
| T100k | 0.5 | zone_6 | 0.844 | 0.156 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_64 | 0.984 | 0.016 | 0.0034 | 0.0001 | 0.0033 | n/a |  |  |
| T100k | 0.5 | zone_8 | 0.875 | 0.125 | 0.0001 | 0.0001 | 0.0000 | n/a |  |  |
| T100k | 2 | even_wide__shaped | 0.906 | 0.094 | 0.0009 | 0.0002 | 0.0006 | n/a | 48.0 |  |
| T100k | 2 | even_wide__shaped_leave1.2 | 0.938 | 0.062 | 0.0025 | 0.0002 | 0.0023 | n/a | 64.0 |  |
| T100k | 2 | even_wide__shaped_momentum_lead1 | 0.938 | 0.062 | 0.0025 | 0.0002 | 0.0023 | n/a | 64.0 |  |
| T100k | 2 | even_wide__shaped_momentum_lead4 | 0.938 | 0.062 | 0.0025 | 0.0002 | 0.0023 | n/a | 64.0 |  |
| T100k | 2 | shaped | 0.922 | 0.078 | 0.0019 | 0.0002 | 0.0016 | n/a |  |  |
| T100k | 2 | shaped_leave1.2 | 0.938 | 0.062 | 0.0045 | 0.0002 | 0.0042 | n/a |  |  |
| T100k | 2 | shaped_momentum_lead1 | 0.938 | 0.062 | 0.0045 | 0.0002 | 0.0042 | 0.095 |  |  |
| T100k | 2 | shaped_momentum_lead4 | 0.938 | 0.062 | 0.0045 | 0.0002 | 0.0042 | 0.238 |  |  |
| T100k | 2 | winner180_rule | 0.953 | 0.047 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 2 | zone2deg_cap4 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_12 | 0.727 | 0.273 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 2 | zone_16 | 0.781 | 0.219 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 2 | zone_24 | 0.844 | 0.156 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 2 | zone_3 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_32 | 0.875 | 0.125 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_4 | 0.352 | 0.648 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 2 | zone_48 | 0.906 | 0.094 | 0.0009 | 0.0002 | 0.0006 | n/a |  |  |
| T100k | 2 | zone_6 | 0.500 | 0.500 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 2 | zone_64 | 0.938 | 0.062 | 0.0025 | 0.0002 | 0.0023 | n/a |  |  |
| T100k | 2 | zone_8 | 0.609 | 0.391 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T250k | 0.125 | even_wide__shaped | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | n/a | 64.0 |  |
| T250k | 0.125 | even_wide__shaped_leave1.2 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | n/a | 64.0 |  |
| T250k | 0.125 | even_wide__shaped_momentum_lead1 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | n/a | 64.0 |  |
| T250k | 0.125 | even_wide__shaped_momentum_lead4 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | n/a | 64.0 |  |
| T250k | 0.125 | shaped | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | n/a |  |  |
| T250k | 0.125 | shaped_leave1.2 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | n/a |  |  |
| T250k | 0.125 | shaped_momentum_lead1 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | 0.000 |  |  |
| T250k | 0.125 | shaped_momentum_lead4 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | 0.000 |  |  |
| T250k | 0.125 | winner180_rule | 0.984 | 0.016 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone2deg_cap4 | 0.875 | 0.125 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone_12 | 0.969 | 0.031 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone_16 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | n/a |  |  |
| T250k | 0.125 | zone_24 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | n/a |  |  |
| T250k | 0.125 | zone_3 | 0.914 | 0.086 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone_32 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | n/a |  |  |
| T250k | 0.125 | zone_4 | 0.938 | 0.062 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone_48 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | n/a |  |  |
| T250k | 0.125 | zone_6 | 0.953 | 0.047 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone_64 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0001 | n/a |  |  |
| T250k | 0.125 | zone_8 | 0.969 | 0.031 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T250k | 0.5 | even_wide__shaped | 0.969 | 0.031 | 0.0007 | 0.0003 | 0.0004 | n/a | 48.0 |  |
| T250k | 0.5 | even_wide__shaped_leave1.2 | 0.969 | 0.031 | 0.0007 | 0.0003 | 0.0004 | n/a | 48.0 |  |
| T250k | 0.5 | even_wide__shaped_momentum_lead1 | 0.969 | 0.031 | 0.0007 | 0.0003 | 0.0004 | n/a | 48.0 |  |
| T250k | 0.5 | even_wide__shaped_momentum_lead4 | 0.969 | 0.031 | 0.0007 | 0.0003 | 0.0004 | n/a | 48.0 |  |
| T250k | 0.5 | shaped | 0.969 | 0.031 | 0.0008 | 0.0002 | 0.0005 | n/a |  |  |
| T250k | 0.5 | shaped_leave1.2 | 0.969 | 0.031 | 0.0013 | 0.0002 | 0.0010 | n/a |  |  |
| T250k | 0.5 | shaped_momentum_lead1 | 0.969 | 0.031 | 0.0013 | 0.0002 | 0.0010 | 0.032 |  |  |
| T250k | 0.5 | shaped_momentum_lead4 | 0.969 | 0.031 | 0.0013 | 0.0002 | 0.0010 | 0.079 |  |  |
| T250k | 0.5 | winner180_rule | 0.977 | 0.023 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone2deg_cap4 | 0.609 | 0.391 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T250k | 0.5 | zone_12 | 0.914 | 0.086 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone_16 | 0.938 | 0.062 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone_24 | 0.953 | 0.047 | 0.0003 | 0.0003 | 0.0001 | n/a |  |  |
| T250k | 0.5 | zone_3 | 0.719 | 0.281 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T250k | 0.5 | zone_32 | 0.969 | 0.031 | 0.0004 | 0.0003 | 0.0002 | n/a |  |  |
| T250k | 0.5 | zone_4 | 0.766 | 0.234 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone_48 | 0.969 | 0.031 | 0.0007 | 0.0003 | 0.0004 | n/a |  |  |
| T250k | 0.5 | zone_6 | 0.844 | 0.156 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T250k | 0.5 | zone_64 | 0.984 | 0.016 | 0.0017 | 0.0002 | 0.0014 | n/a |  |  |
| T250k | 0.5 | zone_8 | 0.875 | 0.125 | 0.0002 | 0.0003 | -0.0000 | n/a |  |  |
| T250k | 2 | even_wide__shaped | 0.875 | 0.125 | 0.0006 | 0.0005 | 0.0002 | n/a | 32.0 |  |
| T250k | 2 | even_wide__shaped_leave1.2 | 0.914 | 0.086 | 0.0011 | 0.0005 | 0.0007 | n/a | 48.0 |  |
| T250k | 2 | even_wide__shaped_momentum_lead1 | 0.914 | 0.086 | 0.0011 | 0.0005 | 0.0007 | n/a | 48.0 |  |
| T250k | 2 | even_wide__shaped_momentum_lead4 | 0.914 | 0.086 | 0.0011 | 0.0005 | 0.0007 | n/a | 48.0 |  |
| T250k | 2 | shaped | 0.906 | 0.094 | 0.0008 | 0.0005 | 0.0004 | n/a |  |  |
| T250k | 2 | shaped_leave1.2 | 0.922 | 0.078 | 0.0012 | 0.0005 | 0.0007 | n/a |  |  |
| T250k | 2 | shaped_momentum_lead1 | 0.922 | 0.078 | 0.0012 | 0.0005 | 0.0007 | 0.127 |  |  |
| T250k | 2 | shaped_momentum_lead4 | 0.922 | 0.078 | 0.0012 | 0.0005 | 0.0007 | 0.333 |  |  |
| T250k | 2 | winner180_rule | 0.953 | 0.047 | 0.0005 | 0.0005 | -0.0000 | n/a |  |  |
| T250k | 2 | zone2deg_cap4 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T250k | 2 | zone_12 | 0.711 | 0.289 | 0.0005 | 0.0005 | -0.0000 | n/a |  |  |
| T250k | 2 | zone_16 | 0.773 | 0.227 | 0.0005 | 0.0005 | 0.0000 | n/a |  |  |
| T250k | 2 | zone_24 | 0.844 | 0.156 | 0.0005 | 0.0005 | 0.0001 | n/a |  |  |
| T250k | 2 | zone_3 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T250k | 2 | zone_32 | 0.875 | 0.125 | 0.0006 | 0.0005 | 0.0002 | n/a |  |  |
| T250k | 2 | zone_4 | 0.367 | 0.633 | 0.0005 | 0.0005 | -0.0000 | n/a |  |  |
| T250k | 2 | zone_48 | 0.914 | 0.086 | 0.0011 | 0.0005 | 0.0007 | n/a |  |  |
| T250k | 2 | zone_6 | 0.500 | 0.500 | 0.0005 | 0.0005 | -0.0000 | n/a |  |  |
| T250k | 2 | zone_64 | 0.938 | 0.062 | 0.0018 | 0.0005 | 0.0013 | n/a |  |  |
| T250k | 2 | zone_8 | 0.594 | 0.406 | 0.0005 | 0.0005 | -0.0000 | n/a |  |  |
| T500k | 0.125 | even_wide__shaped | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a | 64.0 |  |
| T500k | 0.125 | even_wide__shaped_leave1.2 | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a | 64.0 |  |
| T500k | 0.125 | even_wide__shaped_momentum_lead1 | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a | 64.0 |  |
| T500k | 0.125 | even_wide__shaped_momentum_lead4 | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a | 64.0 |  |
| T500k | 0.125 | shaped | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.125 | shaped_leave1.2 | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.125 | shaped_momentum_lead1 | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | 0.000 |  |  |
| T500k | 0.125 | shaped_momentum_lead4 | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | 0.000 |  |  |
| T500k | 0.125 | winner180_rule | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone2deg_cap4 | 0.875 | 0.125 | 0.0003 | 0.0003 | -0.0000 | n/a |  |  |
| T500k | 0.125 | zone_12 | 0.969 | 0.031 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_16 | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_24 | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_3 | 0.914 | 0.086 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_32 | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_4 | 0.938 | 0.062 | 0.0003 | 0.0003 | -0.0000 | n/a |  |  |
| T500k | 0.125 | zone_48 | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_6 | 0.953 | 0.047 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_64 | 0.984 | 0.016 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_8 | 0.969 | 0.031 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T500k | 0.5 | even_wide__shaped | 0.984 | 0.016 | 0.0006 | 0.0002 | 0.0004 | n/a | 64.0 |  |
| T500k | 0.5 | even_wide__shaped_leave1.2 | 0.984 | 0.016 | 0.0006 | 0.0002 | 0.0004 | n/a | 64.0 |  |
| T500k | 0.5 | even_wide__shaped_momentum_lead1 | 0.984 | 0.016 | 0.0006 | 0.0002 | 0.0004 | n/a | 64.0 |  |
| T500k | 0.5 | even_wide__shaped_momentum_lead4 | 0.984 | 0.016 | 0.0006 | 0.0002 | 0.0004 | n/a | 64.0 |  |
| T500k | 0.5 | shaped | 0.984 | 0.016 | 0.0006 | 0.0002 | 0.0004 | n/a |  |  |
| T500k | 0.5 | shaped_leave1.2 | 0.984 | 0.016 | 0.0006 | 0.0002 | 0.0004 | n/a |  |  |
| T500k | 0.5 | shaped_momentum_lead1 | 0.984 | 0.016 | 0.0006 | 0.0002 | 0.0004 | 0.000 |  |  |
| T500k | 0.5 | shaped_momentum_lead4 | 0.984 | 0.016 | 0.0006 | 0.0002 | 0.0004 | 0.000 |  |  |
| T500k | 0.5 | winner180_rule | 0.969 | 0.031 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone2deg_cap4 | 0.609 | 0.391 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_12 | 0.922 | 0.078 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T500k | 0.5 | zone_16 | 0.938 | 0.062 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T500k | 0.5 | zone_24 | 0.953 | 0.047 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T500k | 0.5 | zone_3 | 0.719 | 0.281 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_32 | 0.969 | 0.031 | 0.0003 | 0.0002 | 0.0001 | n/a |  |  |
| T500k | 0.5 | zone_4 | 0.766 | 0.234 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_48 | 0.969 | 0.031 | 0.0004 | 0.0002 | 0.0002 | n/a |  |  |
| T500k | 0.5 | zone_6 | 0.844 | 0.156 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_64 | 0.984 | 0.016 | 0.0006 | 0.0002 | 0.0004 | n/a |  |  |
| T500k | 0.5 | zone_8 | 0.875 | 0.125 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T500k | 2 | even_wide__shaped | 0.938 | 0.062 | 0.0009 | 0.0004 | 0.0005 | n/a | 64.0 |  |
| T500k | 2 | even_wide__shaped_leave1.2 | 0.938 | 0.062 | 0.0009 | 0.0004 | 0.0005 | n/a | 64.0 |  |
| T500k | 2 | even_wide__shaped_momentum_lead1 | 0.938 | 0.062 | 0.0009 | 0.0004 | 0.0005 | n/a | 64.0 |  |
| T500k | 2 | even_wide__shaped_momentum_lead4 | 0.938 | 0.062 | 0.0009 | 0.0004 | 0.0005 | n/a | 64.0 |  |
| T500k | 2 | shaped | 0.953 | 0.047 | 0.0090 | 0.0004 | 0.0086 | n/a |  |  |
| T500k | 2 | shaped_leave1.2 | 0.953 | 0.047 | 0.0073 | 0.0004 | 0.0068 | n/a |  |  |
| T500k | 2 | shaped_momentum_lead1 | 0.953 | 0.047 | 0.0073 | 0.0004 | 0.0068 | 0.063 |  |  |
| T500k | 2 | shaped_momentum_lead4 | 0.953 | 0.047 | 0.0073 | 0.0004 | 0.0068 | 0.159 |  |  |
| T500k | 2 | winner180_rule | 0.953 | 0.047 | 0.0005 | 0.0004 | 0.0000 | n/a |  |  |
| T500k | 2 | zone2deg_cap4 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_12 | 0.719 | 0.281 | 0.0004 | 0.0004 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_16 | 0.773 | 0.227 | 0.0004 | 0.0004 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_24 | 0.844 | 0.156 | 0.0005 | 0.0004 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_3 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_32 | 0.875 | 0.125 | 0.0005 | 0.0004 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_4 | 0.367 | 0.633 | 0.0004 | 0.0004 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_48 | 0.906 | 0.094 | 0.0007 | 0.0004 | 0.0003 | n/a |  |  |
| T500k | 2 | zone_6 | 0.500 | 0.500 | 0.0005 | 0.0005 | -0.0000 | n/a |  |  |
| T500k | 2 | zone_64 | 0.938 | 0.062 | 0.0009 | 0.0004 | 0.0005 | n/a |  |  |
| T500k | 2 | zone_8 | 0.609 | 0.391 | 0.0004 | 0.0004 | -0.0000 | n/a |  |  |

## Validity

Mesh and seed units with covered poses and shares in [0, 1]: 3 of 3.

## Time (reported only)

| stage | seconds |
|---|---:|
| source | 0.2 |
| probes | 0.4 |
| truth | 13.1 |
| anchors | 6.3 |
| reaches | 0.1 |
| replay | 1.7 |

| tool call | rows | seconds | rows per second |
|---|---:|---:|---:|
| T100k_1 labels | 1092 | 4.0 | 273.7 |
| T250k_1 labels | 1091 | 4.2 | 256.7 |
| T500k_1 labels | 1092 | 4.9 | 223.8 |
| T100k_1 infer seed 1337 | 500 | 1.7 | 292.4 |
| T250k_1 infer seed 1337 | 499 | 2.0 | 243.4 |
| T500k_1 infer seed 1337 | 500 | 2.5 | 201.6 |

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
