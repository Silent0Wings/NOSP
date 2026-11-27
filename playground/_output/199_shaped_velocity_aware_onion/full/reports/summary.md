# Idea 199, step 1: the count (shaped validity region)

MEASUREMENT ONLY. PASS means the count is valid, never a win. The go / no-go read-out of the lopsidedness rule is reported in summary.md and never decides the verdict.

The go rule reads the RAW ladder reaches (the diagonal guard only changes the replay). Only ladder points on or inside the plane are tested; the diagonals are sideways quadrants only, with no radial-sideways diagonals.

## Lopsidedness per tier: raw reaches, median over anchors, per seed (1-point margin)

Sideways = mean of left, right, up, down; radial = mean of toward, away. A radial mean of 0 with sideways above 0 is an infinite ratio (kept). The go rule reads the worst seed's median per tier.

| tier | seed 1337 | seed 2024 | seed 7 | worst seed median | anchors | infinite | NaN | median anchor censored radial | verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 0.333 | 0.333 | 0.333 | 0.333 (seed 1337) | 324 | 0 | 0 | yes | NO GO |
| T250k | 0.333 | 0.333 | 0.333 | 0.333 (seed 1337) | 324 | 0 | 0 | yes | NO GO |
| T500k | 0.333 | 0.333 | 0.333 | 0.333 (seed 1337) | 324 | 0 | 0 | yes | NO GO |

## Read-out

**NO GO**: go if the worst seed's median sideways over radial raw reach ratio at the 1-point margin is at least 2 in EVERY size tier. A tier whose median anchor has a censored radial reach gives only an upper bound and passes only if its cautious ratio (censored reach held at the largest step) is still at least 2.

## Lopsidedness per tier and margin (all seeds pooled, raw reaches)

| tier | margin (points) | anchors | median ratio | share at or above 2 | median left/right | median up/down | censored share (toward, away, left, right, up, down) | diagonal failures per anchor | geometry failures per anchor | plane volume over winner volume |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| T100k | 0.5 | 324 | 0.333 | 0.006 | 1.000 | 1.000 | 0.00, 0.94, 0.83, 0.88, 0.86, 0.93 | 0.05 | 0.59 | 327.6 |
| T100k | 1 | 324 | 0.333 | 0.000 | 1.000 | 1.000 | 0.00, 0.98, 0.95, 0.95, 0.93, 0.99 | 0.01 | 0.59 | 393.1 |
| T100k | 2 | 324 | 0.333 | 0.000 | 1.000 | 1.000 | 0.00, 1.00, 1.00, 1.00, 0.99, 1.00 | 0.00 | 0.59 | 393.1 |
| T250k | 0.5 | 324 | 0.333 | 0.003 | 1.000 | 1.000 | 0.00, 0.93, 0.69, 0.69, 0.77, 0.89 | 0.06 | 0.70 | 327.6 |
| T250k | 1 | 324 | 0.333 | 0.000 | 1.000 | 1.000 | 0.00, 1.00, 0.84, 0.85, 0.90, 0.98 | 0.00 | 0.70 | 327.6 |
| T250k | 2 | 324 | 0.333 | 0.000 | 1.000 | 1.000 | 0.00, 1.00, 0.98, 0.96, 0.98, 1.00 | 0.00 | 0.70 | 393.1 |
| T500k | 0.5 | 324 | 0.333 | 0.009 | 1.000 | 1.000 | 0.00, 0.94, 0.81, 0.83, 0.90, 0.93 | 0.10 | 0.80 | 327.6 |
| T500k | 1 | 324 | 0.333 | 0.000 | 1.000 | 1.000 | 0.00, 1.00, 0.94, 0.96, 0.99, 1.00 | 0.01 | 0.80 | 327.6 |
| T500k | 2 | 324 | 0.333 | 0.000 | 1.000 | 1.000 | 0.00, 1.00, 0.99, 0.98, 1.00, 1.00 | 0.00 | 0.80 | 393.1 |

## Path-created points against the band median (raw reaches, 1-point margin)

324 points checked (12 per mesh in full mode). Deviation = |reach - band median| / band median, over the six raw reaches. Median 0.000, 90th percentile 0.000.

## Replay on 180's held paths (untimed)

Capacity 4 with least-recently-used eviction (winner 165's tuned store) for every arm except winner180_rule, which runs winner 180's own configuration (K 1, ring, arc2 prefetch). Stale share = wrongly hidden pixels over visible pixels on hit frames; own = the network's answer at the same frames; excess = stale minus own. Lead share = share of frames whose lead point lies outside every stored region (momentum arms only).

| tier | speed (deg/frame) | arm | hit rate | runs per frame | stale share | own share | excess over own | lead outside share | even zone (deg) | note |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 0.125 | even_wide__shaped | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a | 32.0 |  |
| T100k | 0.125 | even_wide__shaped_leave1.2 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a | 32.0 |  |
| T100k | 0.125 | even_wide__shaped_momentum_lead1 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a | 32.0 |  |
| T100k | 0.125 | even_wide__shaped_momentum_lead4 | 0.984 | 0.016 | 0.0003 | 0.0002 | 0.0000 | n/a | 32.0 |  |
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
| T100k | 0.125 | zone_6 | 0.953 | 0.047 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.125 | zone_8 | 0.969 | 0.031 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.5 | even_wide__shaped | 0.953 | 0.047 | 0.0003 | 0.0002 | 0.0000 | n/a | 24.0 |  |
| T100k | 0.5 | even_wide__shaped_leave1.2 | 0.969 | 0.031 | 0.0003 | 0.0002 | 0.0001 | n/a | 32.0 |  |
| T100k | 0.5 | even_wide__shaped_momentum_lead1 | 0.969 | 0.031 | 0.0003 | 0.0002 | 0.0001 | n/a | 32.0 |  |
| T100k | 0.5 | even_wide__shaped_momentum_lead4 | 0.969 | 0.031 | 0.0003 | 0.0002 | 0.0001 | n/a | 32.0 |  |
| T100k | 0.5 | shaped | 0.953 | 0.047 | 0.0003 | 0.0002 | 0.0001 | n/a |  |  |
| T100k | 0.5 | shaped_leave1.2 | 0.968 | 0.032 | 0.0004 | 0.0002 | 0.0002 | n/a |  |  |
| T100k | 0.5 | shaped_momentum_lead1 | 0.968 | 0.032 | 0.0004 | 0.0002 | 0.0002 | 0.034 |  |  |
| T100k | 0.5 | shaped_momentum_lead4 | 0.968 | 0.032 | 0.0004 | 0.0002 | 0.0002 | 0.085 |  |  |
| T100k | 0.5 | winner180_rule | 0.976 | 0.024 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone2deg_cap4 | 0.608 | 0.392 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 0.5 | zone_12 | 0.910 | 0.090 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_16 | 0.938 | 0.062 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_24 | 0.953 | 0.047 | 0.0003 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 0.5 | zone_3 | 0.715 | 0.285 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 0.5 | zone_32 | 0.969 | 0.031 | 0.0003 | 0.0002 | 0.0001 | n/a |  |  |
| T100k | 0.5 | zone_4 | 0.776 | 0.224 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 0.5 | zone_6 | 0.843 | 0.157 | 0.0002 | 0.0002 | -0.0000 | n/a |  |  |
| T100k | 0.5 | zone_8 | 0.875 | 0.125 | 0.0002 | 0.0002 | 0.0000 | n/a |  |  |
| T100k | 2 | even_wide__shaped | 0.843 | 0.157 | 0.0003 | 0.0003 | 0.0000 | n/a | 24.0 |  |
| T100k | 2 | even_wide__shaped_leave1.2 | 0.875 | 0.125 | 0.0004 | 0.0003 | 0.0001 | n/a | 32.0 |  |
| T100k | 2 | even_wide__shaped_momentum_lead1 | 0.875 | 0.125 | 0.0004 | 0.0003 | 0.0001 | n/a | 32.0 |  |
| T100k | 2 | even_wide__shaped_momentum_lead4 | 0.875 | 0.125 | 0.0004 | 0.0003 | 0.0001 | n/a | 32.0 |  |
| T100k | 2 | shaped | 0.858 | 0.142 | 0.0004 | 0.0003 | 0.0001 | n/a |  |  |
| T100k | 2 | shaped_leave1.2 | 0.875 | 0.125 | 0.0004 | 0.0003 | 0.0001 | n/a |  |  |
| T100k | 2 | shaped_momentum_lead1 | 0.875 | 0.125 | 0.0004 | 0.0003 | 0.0001 | 0.224 |  |  |
| T100k | 2 | shaped_momentum_lead4 | 0.875 | 0.125 | 0.0004 | 0.0003 | 0.0001 | 0.571 |  |  |
| T100k | 2 | winner180_rule | 0.953 | 0.047 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T100k | 2 | zone2deg_cap4 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_12 | 0.716 | 0.284 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_16 | 0.775 | 0.225 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_24 | 0.843 | 0.157 | 0.0003 | 0.0003 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_3 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T100k | 2 | zone_32 | 0.875 | 0.125 | 0.0004 | 0.0003 | 0.0001 | n/a |  |  |
| T100k | 2 | zone_4 | 0.364 | 0.636 | 0.0003 | 0.0003 | -0.0000 | n/a |  |  |
| T100k | 2 | zone_6 | 0.500 | 0.500 | 0.0003 | 0.0003 | -0.0000 | n/a |  |  |
| T100k | 2 | zone_8 | 0.606 | 0.394 | 0.0003 | 0.0003 | -0.0000 | n/a |  |  |
| T250k | 0.125 | even_wide__shaped | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a | 32.0 |  |
| T250k | 0.125 | even_wide__shaped_leave1.2 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a | 32.0 |  |
| T250k | 0.125 | even_wide__shaped_momentum_lead1 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a | 32.0 |  |
| T250k | 0.125 | even_wide__shaped_momentum_lead4 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0001 | n/a | 32.0 |  |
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
| T250k | 0.125 | zone_6 | 0.953 | 0.047 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.125 | zone_8 | 0.969 | 0.031 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.5 | even_wide__shaped | 0.953 | 0.047 | 0.0008 | 0.0006 | 0.0001 | n/a | 24.0 |  |
| T250k | 0.5 | even_wide__shaped_leave1.2 | 0.969 | 0.031 | 0.0009 | 0.0006 | 0.0003 | n/a | 32.0 |  |
| T250k | 0.5 | even_wide__shaped_momentum_lead1 | 0.969 | 0.031 | 0.0009 | 0.0006 | 0.0003 | n/a | 32.0 |  |
| T250k | 0.5 | even_wide__shaped_momentum_lead4 | 0.969 | 0.031 | 0.0009 | 0.0006 | 0.0003 | n/a | 32.0 |  |
| T250k | 0.5 | shaped | 0.951 | 0.049 | 0.0009 | 0.0006 | 0.0002 | n/a |  |  |
| T250k | 0.5 | shaped_leave1.2 | 0.964 | 0.036 | 0.0010 | 0.0006 | 0.0003 | n/a |  |  |
| T250k | 0.5 | shaped_momentum_lead1 | 0.964 | 0.036 | 0.0010 | 0.0006 | 0.0003 | 0.042 |  |  |
| T250k | 0.5 | shaped_momentum_lead4 | 0.964 | 0.036 | 0.0010 | 0.0006 | 0.0003 | 0.105 |  |  |
| T250k | 0.5 | winner180_rule | 0.977 | 0.023 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone2deg_cap4 | 0.608 | 0.392 | 0.0006 | 0.0006 | -0.0000 | n/a |  |  |
| T250k | 0.5 | zone_12 | 0.910 | 0.090 | 0.0007 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone_16 | 0.938 | 0.062 | 0.0007 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone_24 | 0.953 | 0.047 | 0.0008 | 0.0006 | 0.0001 | n/a |  |  |
| T250k | 0.5 | zone_3 | 0.715 | 0.285 | 0.0006 | 0.0006 | -0.0000 | n/a |  |  |
| T250k | 0.5 | zone_32 | 0.969 | 0.031 | 0.0009 | 0.0006 | 0.0003 | n/a |  |  |
| T250k | 0.5 | zone_4 | 0.776 | 0.224 | 0.0006 | 0.0006 | -0.0000 | n/a |  |  |
| T250k | 0.5 | zone_6 | 0.843 | 0.157 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 0.5 | zone_8 | 0.875 | 0.125 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T250k | 2 | even_wide__shaped | 0.843 | 0.157 | 0.0009 | 0.0008 | 0.0001 | n/a | 24.0 |  |
| T250k | 2 | even_wide__shaped_leave1.2 | 0.843 | 0.157 | 0.0009 | 0.0008 | 0.0001 | n/a | 24.0 |  |
| T250k | 2 | even_wide__shaped_momentum_lead1 | 0.843 | 0.157 | 0.0009 | 0.0008 | 0.0001 | n/a | 24.0 |  |
| T250k | 2 | even_wide__shaped_momentum_lead4 | 0.843 | 0.157 | 0.0009 | 0.0008 | 0.0001 | n/a | 24.0 |  |
| T250k | 2 | shaped | 0.851 | 0.149 | 0.0009 | 0.0008 | 0.0002 | n/a |  |  |
| T250k | 2 | shaped_leave1.2 | 0.868 | 0.132 | 0.0010 | 0.0008 | 0.0002 | n/a |  |  |
| T250k | 2 | shaped_momentum_lead1 | 0.868 | 0.132 | 0.0010 | 0.0008 | 0.0002 | 0.237 |  |  |
| T250k | 2 | shaped_momentum_lead4 | 0.868 | 0.132 | 0.0010 | 0.0008 | 0.0002 | 0.603 |  |  |
| T250k | 2 | winner180_rule | 0.953 | 0.047 | 0.0008 | 0.0008 | 0.0000 | n/a |  |  |
| T250k | 2 | zone2deg_cap4 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T250k | 2 | zone_12 | 0.715 | 0.285 | 0.0008 | 0.0008 | 0.0000 | n/a |  |  |
| T250k | 2 | zone_16 | 0.775 | 0.225 | 0.0008 | 0.0008 | 0.0000 | n/a |  |  |
| T250k | 2 | zone_24 | 0.843 | 0.157 | 0.0009 | 0.0008 | 0.0001 | n/a |  |  |
| T250k | 2 | zone_3 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T250k | 2 | zone_32 | 0.875 | 0.125 | 0.0010 | 0.0008 | 0.0003 | n/a |  |  |
| T250k | 2 | zone_4 | 0.365 | 0.635 | 0.0008 | 0.0008 | -0.0000 | n/a |  |  |
| T250k | 2 | zone_6 | 0.500 | 0.500 | 0.0008 | 0.0008 | -0.0000 | n/a |  |  |
| T250k | 2 | zone_8 | 0.607 | 0.393 | 0.0008 | 0.0008 | 0.0000 | n/a |  |  |
| T500k | 0.125 | even_wide__shaped | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a | 32.0 |  |
| T500k | 0.125 | even_wide__shaped_leave1.2 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a | 32.0 |  |
| T500k | 0.125 | even_wide__shaped_momentum_lead1 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a | 32.0 |  |
| T500k | 0.125 | even_wide__shaped_momentum_lead4 | 0.984 | 0.016 | 0.0007 | 0.0006 | 0.0000 | n/a | 32.0 |  |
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
| T500k | 0.125 | zone_6 | 0.953 | 0.047 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.125 | zone_8 | 0.969 | 0.031 | 0.0006 | 0.0006 | 0.0000 | n/a |  |  |
| T500k | 0.5 | even_wide__shaped | 0.953 | 0.047 | 0.0007 | 0.0007 | 0.0001 | n/a | 24.0 |  |
| T500k | 0.5 | even_wide__shaped_leave1.2 | 0.969 | 0.031 | 0.0008 | 0.0007 | 0.0002 | n/a | 32.0 |  |
| T500k | 0.5 | even_wide__shaped_momentum_lead1 | 0.969 | 0.031 | 0.0008 | 0.0007 | 0.0002 | n/a | 32.0 |  |
| T500k | 0.5 | even_wide__shaped_momentum_lead4 | 0.969 | 0.031 | 0.0008 | 0.0007 | 0.0002 | n/a | 32.0 |  |
| T500k | 0.5 | shaped | 0.953 | 0.047 | 0.0008 | 0.0007 | 0.0002 | n/a |  |  |
| T500k | 0.5 | shaped_leave1.2 | 0.969 | 0.031 | 0.0009 | 0.0007 | 0.0003 | n/a |  |  |
| T500k | 0.5 | shaped_momentum_lead1 | 0.969 | 0.031 | 0.0009 | 0.0007 | 0.0003 | 0.032 |  |  |
| T500k | 0.5 | shaped_momentum_lead4 | 0.969 | 0.031 | 0.0009 | 0.0007 | 0.0003 | 0.079 |  |  |
| T500k | 0.5 | winner180_rule | 0.976 | 0.024 | 0.0007 | 0.0007 | 0.0000 | n/a |  |  |
| T500k | 0.5 | zone2deg_cap4 | 0.607 | 0.393 | 0.0006 | 0.0007 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_12 | 0.910 | 0.090 | 0.0007 | 0.0007 | 0.0000 | n/a |  |  |
| T500k | 0.5 | zone_16 | 0.938 | 0.062 | 0.0007 | 0.0007 | 0.0000 | n/a |  |  |
| T500k | 0.5 | zone_24 | 0.953 | 0.047 | 0.0007 | 0.0007 | 0.0001 | n/a |  |  |
| T500k | 0.5 | zone_3 | 0.714 | 0.286 | 0.0007 | 0.0007 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_32 | 0.969 | 0.031 | 0.0008 | 0.0007 | 0.0002 | n/a |  |  |
| T500k | 0.5 | zone_4 | 0.776 | 0.224 | 0.0007 | 0.0007 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_6 | 0.843 | 0.157 | 0.0007 | 0.0007 | -0.0000 | n/a |  |  |
| T500k | 0.5 | zone_8 | 0.875 | 0.125 | 0.0007 | 0.0007 | 0.0000 | n/a |  |  |
| T500k | 2 | even_wide__shaped | 0.843 | 0.157 | 0.0011 | 0.0010 | 0.0001 | n/a | 24.0 |  |
| T500k | 2 | even_wide__shaped_leave1.2 | 0.875 | 0.125 | 0.0012 | 0.0010 | 0.0002 | n/a | 32.0 |  |
| T500k | 2 | even_wide__shaped_momentum_lead1 | 0.875 | 0.125 | 0.0012 | 0.0010 | 0.0002 | n/a | 32.0 |  |
| T500k | 2 | even_wide__shaped_momentum_lead4 | 0.875 | 0.125 | 0.0012 | 0.0010 | 0.0002 | n/a | 32.0 |  |
| T500k | 2 | shaped | 0.860 | 0.140 | 0.0011 | 0.0010 | 0.0001 | n/a |  |  |
| T500k | 2 | shaped_leave1.2 | 0.876 | 0.124 | 0.0012 | 0.0010 | 0.0002 | n/a |  |  |
| T500k | 2 | shaped_momentum_lead1 | 0.876 | 0.124 | 0.0012 | 0.0010 | 0.0002 | 0.220 |  |  |
| T500k | 2 | shaped_momentum_lead4 | 0.876 | 0.124 | 0.0012 | 0.0010 | 0.0002 | 0.561 |  |  |
| T500k | 2 | winner180_rule | 0.953 | 0.047 | 0.0010 | 0.0010 | 0.0000 | n/a |  |  |
| T500k | 2 | zone2deg_cap4 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_12 | 0.715 | 0.285 | 0.0010 | 0.0010 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_16 | 0.774 | 0.226 | 0.0010 | 0.0010 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_24 | 0.843 | 0.157 | 0.0011 | 0.0010 | 0.0001 | n/a |  |  |
| T500k | 2 | zone_3 | 0.000 | 1.000 | 0.0000 | 0.0000 | 0.0000 | n/a |  |  |
| T500k | 2 | zone_32 | 0.875 | 0.125 | 0.0012 | 0.0010 | 0.0002 | n/a |  |  |
| T500k | 2 | zone_4 | 0.363 | 0.637 | 0.0010 | 0.0010 | -0.0000 | n/a |  |  |
| T500k | 2 | zone_6 | 0.500 | 0.500 | 0.0010 | 0.0010 | -0.0000 | n/a |  |  |
| T500k | 2 | zone_8 | 0.606 | 0.394 | 0.0010 | 0.0010 | -0.0000 | n/a |  |  |

## Validity

Mesh and seed units with covered poses and shares in [0, 1]: 27 of 27.

## Time (reported only)

| stage | seconds |
|---|---:|
| source | 0.1 |
| probes | 10.1 |
| truth | 108.5 |
| anchors | 115.0 |
| reaches | 5.4 |
| replay | 472.7 |

| tool call | rows | seconds | rows per second |
|---|---:|---:|---:|
| T100k_1 labels | 30275 | 10.2 | 2982.8 |
| T100k_2 labels | 30296 | 9.1 | 3336.6 |
| T100k_3 labels | 30300 | 9.5 | 3182.8 |
| T250k_1 labels | 30281 | 12.0 | 2519.2 |
| T250k_2 labels | 30285 | 11.6 | 2604.0 |
| T250k_3 labels | 30293 | 11.7 | 2580.3 |
| T500k_1 labels | 30294 | 14.8 | 2048.3 |
| T500k_2 labels | 30280 | 15.2 | 1992.1 |
| T500k_3 labels | 30278 | 14.0 | 2158.1 |
| T100k_1 infer seed 1337 | 26759 | 3.7 | 7291.3 |
| T100k_1 infer seed 2024 | 26759 | 2.9 | 9227.2 |
| T100k_1 infer seed 7 | 26759 | 2.8 | 9730.5 |
| T100k_2 infer seed 1337 | 26776 | 4.0 | 6677.3 |
| T100k_2 infer seed 2024 | 26776 | 3.1 | 8693.5 |
| T100k_2 infer seed 7 | 26776 | 3.0 | 8866.2 |
| T100k_3 infer seed 1337 | 26780 | 3.8 | 7103.4 |
| T100k_3 infer seed 2024 | 26780 | 2.7 | 9881.9 |
| T100k_3 infer seed 7 | 26780 | 2.6 | 10300.0 |
| T250k_1 infer seed 1337 | 26765 | 4.5 | 5934.6 |
| T250k_1 infer seed 2024 | 26765 | 4.3 | 6167.1 |
| T250k_1 infer seed 7 | 26765 | 4.3 | 6282.9 |
| T250k_2 infer seed 1337 | 26767 | 4.4 | 6042.2 |
| T250k_2 infer seed 2024 | 26767 | 3.7 | 7273.6 |
| T250k_2 infer seed 7 | 26767 | 4.1 | 6576.7 |
| T250k_3 infer seed 1337 | 26771 | 4.2 | 6389.3 |
| T250k_3 infer seed 2024 | 26771 | 4.1 | 6593.8 |
| T250k_3 infer seed 7 | 26771 | 4.0 | 6743.3 |
| T500k_1 infer seed 1337 | 26774 | 5.0 | 5354.8 |
| T500k_1 infer seed 2024 | 26774 | 4.8 | 5636.6 |
| T500k_1 infer seed 7 | 26774 | 4.8 | 5636.6 |
| T500k_2 infer seed 1337 | 26762 | 4.9 | 5495.3 |
| T500k_2 infer seed 2024 | 26762 | 5.3 | 5049.4 |
| T500k_2 infer seed 7 | 26762 | 5.0 | 5341.7 |
| T500k_3 infer seed 1337 | 26770 | 4.8 | 5553.9 |
| T500k_3 infer seed 2024 | 26770 | 4.7 | 5732.3 |
| T500k_3 infer seed 7 | 26770 | 4.7 | 5659.6 |

## What the count does not cover

- Frame time: nothing is timed here. The tool rows above are timing of the tool calls only.
- The stored answers and the truth are idea 149's tool, not a render of the full scene.
- A radial probe past the object (toward 1.28) is kept when its camera stands outside the bounding sphere; it is a camera on the far side, judged by position only.
- Momentum: the lead point only chooses among containing stored points; with capacity 4 that choice can act, and the lead outside share and frame counts show how often the lead point lies in no stored region.
- Winner 180's rule runs its arc2 prefetch from its own trace (decisions depend on eyes only); the replay has no frame time, and the prefetch runs are counted as network work, not timed.
- Winner 165's tuned zone is 4 degrees; the sphere and shaped arms here use the 2 degree zone of winner 180 at capacity 4, so the like-for-like reference is zone2deg_cap4.

A passing validity gate means the count is valid. It never means that a method wins.
