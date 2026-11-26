# 187_mip_residency_headroom - headroom count (quick run)

gate: idea 187: untimed headroom count for loser 113 (plan sections 4 and 5). Validity: for every mesh of idea 113's stored output (9 meshes), the need masks recomputed from the stored poses and patches equal the stored ones, and the 1 % byte budget binds on the scored views; the count is valid only then. The room (missed bytes of 113's feedback plan minus those of the oracle, in percent of the needed bytes; median over each tier's 3 meshes, with a 95 % bootstrap interval) is reported in the detail and the key metrics and never decides the verdict.

COUNT ONLY. PASS means the count is VALID, never that 113 or any method wins; a room result only permits a proposal.

Every-tier rule on the tier medians: room. Outcome: room above 2 % in every tier: a timed retry may be proposed; the owner decides; a room result is not a win.

| tier | meshes | median room (%) | CI lower | CI upper | mean missed share, feedback (%) | mean missed share, oracle (%) |
|---|---:|---:|---:|---:|---:|---:|
| quick | 1 | 7.726 | 3.240 | 13.112 | 7.726 | 0.000 |

Validity per mesh (gate rows): quick_pair recheck yes, budget binds NO

CI: 95 % percentile bootstrap over the 36 direction ids, joint across the tier's meshes (10000 resamples, seed 20261109). Budget 1.0 % of all mip bytes.

## Reported, never decide

Median room (%) by budget share (the 1 % row is the gate's budget):

| budget share | quick |
|---|---:|
| 0.005 | 12.020 |
| 0.010 | 7.726 |
| 0.015 | 2.440 |

Room reached by each arm (%, median over the tier's meshes):

| arm | quick |
|---|---:|
| feedback | 0.000 |
| oracle | 7.726 |
| constant | -65.870 |
| distance_rule | -13.825 |

Fresh texture seeds (reported, the same rule applied per seed):

- seed 20270100: quick median 11.889 %; budget binds: quick_pair yes
- seed 20270200: quick median 0.795 %; budget binds: quick_pair yes
- seed 20270300: quick median 6.842 %; budget binds: quick_pair yes
- seed 20270400: quick median 6.101 %; budget binds: quick_pair NO
- seed 20270500: quick median 4.738 %; budget binds: quick_pair NO

## What this does not say

- Room is a count of bytes, not a time. Upload cost per byte is not linear across mip sizes.
- The oracle moves uploads into prefetch; prefetch bytes are not charged here.
- Textures are synthetic and the visibility test is a centre test, as in 113.
- The path is 113's coarse greedy walk (steps near 13.6 degrees), not a recorded camera path.
- A room result is never a win. It only permits a proposal.
