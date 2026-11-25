# 187_mip_residency_headroom - headroom count (full run)

gate: idea 187: untimed headroom count for loser 113 (plan sections 4 and 5). Validity: for every mesh of idea 113's stored output (9 meshes), the need masks recomputed from the stored poses and patches equal the stored ones, and the 1 % byte budget binds on the scored views; the count is valid only then. The room (missed bytes of 113's feedback plan minus those of the oracle, in percent of the needed bytes; median over each tier's 3 meshes, with a 95 % bootstrap interval) is reported in the detail and the key metrics and never decides the verdict.

COUNT ONLY. PASS means the count is VALID, never that 113 or any method wins; a room result only permits a proposal.

Every-tier rule on the tier medians: room. Outcome: room above 2 % in every tier: a timed retry may be proposed; the owner decides; a room result is not a win.

| tier | meshes | median room (%) | CI lower | CI upper | mean missed share, feedback (%) | mean missed share, oracle (%) |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 3 | 17.290 | 11.910 | 22.588 | 17.142 | 0.000 |
| T250k | 3 | 13.193 | 10.886 | 16.158 | 13.662 | 0.000 |
| T500k | 3 | 20.120 | 16.711 | 24.475 | 21.299 | 0.000 |

Validity per mesh (gate rows): T100k_1 recheck yes, budget binds yes, T100k_2 recheck yes, budget binds yes, T100k_3 recheck yes, budget binds yes, T250k_1 recheck yes, budget binds yes, T250k_2 recheck yes, budget binds yes, T250k_3 recheck yes, budget binds yes, T500k_1 recheck yes, budget binds yes, T500k_2 recheck yes, budget binds yes, T500k_3 recheck yes, budget binds yes

CI: 95 % percentile bootstrap over the 36 direction ids, joint across the tier's meshes (10000 resamples, seed 20261109). Budget 1.0 % of all mip bytes.

## Reported, never decide

Median room (%) by budget share (the 1 % row is the gate's budget):

| budget share | T100k | T250k | T500k |
|---|---:|---:|---:|
| 0.005 | 20.669 | 17.058 | 23.288 |
| 0.010 | 17.290 | 13.193 | 20.120 |
| 0.015 | 12.770 | 8.020 | 17.089 |

Room reached by each arm (%, median over the tier's meshes):

| arm | T100k | T250k | T500k |
|---|---:|---:|---:|
| feedback | 0.000 | 0.000 | 0.000 |
| oracle | 17.290 | 13.193 | 20.120 |
| constant | -42.376 | -45.739 | -49.095 |
| distance_rule | -8.249 | -5.750 | -5.696 |
| learned_seed1337 | 11.413 | 9.265 | 9.794 |
| learned_seed2024 | 11.473 | 9.154 | 9.848 |
| learned_seed7 | 11.332 | 9.154 | 10.360 |

Fresh texture seeds (reported, the same rule applied per seed):

- seed 20270100: T100k median 14.355 %, T250k median 21.093 %, T500k median 20.654 %; budget binds: T100k_1 yes, T100k_2 yes, T100k_3 yes, T250k_1 yes, T250k_2 yes, T250k_3 yes, T500k_1 yes, T500k_2 yes, T500k_3 yes
- seed 20270200: T100k median 17.281 %, T250k median 19.103 %, T500k median 16.539 %; budget binds: T100k_1 yes, T100k_2 yes, T100k_3 yes, T250k_1 yes, T250k_2 yes, T250k_3 yes, T500k_1 yes, T500k_2 yes, T500k_3 yes
- seed 20270300: T100k median 12.863 %, T250k median 20.425 %, T500k median 20.613 %; budget binds: T100k_1 yes, T100k_2 yes, T100k_3 yes, T250k_1 yes, T250k_2 yes, T250k_3 yes, T500k_1 yes, T500k_2 yes, T500k_3 yes
- seed 20270400: T100k median 16.176 %, T250k median 23.444 %, T500k median 17.705 %; budget binds: T100k_1 yes, T100k_2 yes, T100k_3 yes, T250k_1 yes, T250k_2 yes, T250k_3 yes, T500k_1 yes, T500k_2 yes, T500k_3 yes
- seed 20270500: T100k median 14.538 %, T250k median 18.842 %, T500k median 20.237 %; budget binds: T100k_1 yes, T100k_2 yes, T100k_3 yes, T250k_1 yes, T250k_2 yes, T250k_3 yes, T500k_1 yes, T500k_2 yes, T500k_3 yes

## What this does not say

- Room is a count of bytes, not a time. Upload cost per byte is not linear across mip sizes.
- The oracle moves uploads into prefetch; prefetch bytes are not charged here.
- Textures are synthetic and the visibility test is a centre test, as in 113.
- The path is 113's coarse greedy walk (steps near 13.6 degrees), not a recorded camera path.
- A room result is never a win. It only permits a proposal.
