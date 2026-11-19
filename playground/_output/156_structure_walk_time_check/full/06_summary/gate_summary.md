# 156_structure_walk_time_check - gate summary (full run)

gate: for every mesh x config unit (bunny at config A and at config B, dragon_res4 and dragon_res3 at config B): every one of the 7 structures is timed on every chosen view with the hits of the counted walk, and the A/A copy's pooled time is within 1 % of its reference

Gate DECLARED: confirmed by the owner 2026-11-18 (multiple choice) (plan_structure_walk_time_check.md section 3).

A measurement idea: no network, nothing learned. The walks are the CPU walks the selection ideas count (the common kernel, counters compiled out), timed on one pinned core.

## The measurement check (the gate)

| unit | triangles | views | structures not timed | views missing | hit mismatches | A/A pooled ratio (95 % CI) | A/A per-view error p95 | gate |
|---|---:|---:|---:|---:|---:|---|---:|---|
| bunny/A | 4968 | 291 | 0 | 0 | 0 | 0.9992 (0.9982 - 1.0001) | 2.6 % | pass |
| bunny/B | 4968 | 291 | 0 | 0 | 0 | 0.9995 (0.9986 - 1.0005) | 2.3 % | pass |
| dragon_res4/B | 11102 | 291 | 0 | 0 | 0 | 0.9996 (0.9986 - 1.0007) | 1.7 % | pass |
| dragon_res3/B | 47794 | 291 | 0 | 0 | 0 | 0.9805 (0.9775 - 0.9833) | 4.4 % | fail |

## Finding: does the count order structures as the clock does? (reported, not gated)

| unit | views | rank agreement per view (median) | counted-best is fastest (% of views) | time lost by picking the counted-best (95 % CI) | views lost beyond noise | best single by count | best single by time |
|---|---|---:|---:|---|---:|---|---|
| bunny/A | all (291) | 0.893 | 78.4 | 9.21 % (5.86 to 12.54) | 16.2 % | tinybvh | tinybvh |
| bunny/A | interleaved (150) | 0.786 | 64.0 | 17.27 % (11.78 to 23.07) | 29.3 % | tinybvh | tinybvh |
| bunny/A | cap_holdout (150) | 0.893 | 93.3 | 0.01 % (0.00 to 0.03) | 2.0 % | tinybvh | tinybvh |
| bunny/B | all (291) | 0.893 | 50.5 | 9.61 % (6.25 to 13.03) | 21.0 % | bvh-index | tinybvh |
| bunny/B | interleaved (150) | 0.857 | 35.3 | 17.65 % (12.05 to 23.47) | 36.0 % | bvh-index | tinybvh |
| bunny/B | cap_holdout (150) | 0.929 | 67.3 | 0.41 % (0.24 to 0.60) | 4.7 % | tinybvh | tinybvh |
| dragon_res4/B | all (291) | 0.929 | 70.4 | 6.53 % (3.64 to 9.91) | 7.9 % | bvh-index | bvh-index |
| dragon_res4/B | interleaved (150) | 0.893 | 64.7 | 11.85 % (6.89 to 17.44) | 14.0 % | bvh-index | bvh-index |
| dragon_res4/B | cap_holdout (150) | 0.964 | 77.3 | 0.11 % (0.05 to 0.19) | 1.3 % | bvh-index | bvh-index |
| dragon_res3/B | all (291) | 0.964 | 83.8 | 2.22 % (0.34 to 4.70) | 1.4 % | bvh-index | bvh-index |
| dragon_res3/B | interleaved (150) | 0.964 | 82.0 | 4.03 % (0.59 to 8.55) | 2.7 % | bvh-index | bvh-index |
| dragon_res3/B | cap_holdout (150) | 0.964 | 85.3 | 0.01 % (0.01 to 0.02) | 0.0 % | bvh-index | bvh-index |

## Finding: is there time headroom for a per-view choice? (reported, not gated)

Ratios against the one fastest structure; below 1 is faster. The counted column is the gates' own ceiling. The measured column is split-half (picked on the even rounds, paid on the odd rounds), so noise is not read as headroom.

| unit | views | counted: per-view best / best single | measured: per-view fastest / fastest single (95 % CI) | counted-best per view, in measured time / fastest single (95 % CI) |
|---|---|---:|---|---|
| bunny/A | all (291) | 0.9711 | 1.0000 (0.9995 - 1.0003) | 1.0919 (1.0592 - 1.1262) |
| bunny/A | interleaved (150) | 0.9461 | 0.9997 (0.9989 - 1.0004) | 1.1723 (1.1189 - 1.2312) |
| bunny/A | cap_holdout (150) | 1.0000 | 1.0002 (1.0000 - 1.0005) | 1.0001 (1.0000 - 1.0003) |
| bunny/B | all (291) | 0.9688 | 1.0028 (1.0017 - 1.0040) | 1.0949 (1.0629 - 1.1283) |
| bunny/B | interleaved (150) | 0.9503 | 1.0031 (1.0014 - 1.0052) | 1.1744 (1.1210 - 1.2328) |
| bunny/B | cap_holdout (150) | 0.9968 | 1.0026 (1.0014 - 1.0043) | 1.0037 (1.0019 - 1.0057) |
| dragon_res4/B | all (291) | 0.9825 | 0.9966 (0.9948 - 0.9982) | 1.0614 (1.0319 - 1.0938) |
| dragon_res4/B | interleaved (150) | 0.9683 | 0.9937 (0.9905 - 0.9964) | 1.1122 (1.0620 - 1.1704) |
| dragon_res4/B | cap_holdout (150) | 0.9999 | 1.0001 (0.9994 - 1.0007) | 0.9999 (0.9997 - 1.0000) |
| dragon_res3/B | all (291) | 0.9959 | 1.0008 (0.9994 - 1.0027) | 1.0212 (0.9999 - 1.0465) |
| dragon_res3/B | interleaved (150) | 0.9926 | 1.0012 (0.9986 - 1.0046) | 1.0386 (1.0047 - 1.0822) |
| dragon_res3/B | cap_holdout (150) | 0.9999 | 1.0003 (0.9999 - 1.0008) | 0.9999 (0.9998 - 1.0000) |

## The price of one counted unit, per structure (all views of the unit)

Nanoseconds per composite unit: median over the views (5th - 95th percentile). One price per structure is what idea 55 used; a wide range, or prices that differ between structures, is why a count is not a time.

| unit | structure | ns per ray | counted per ray | ns per counted unit | idea 55's price (bunny) | fastest on (% of views) | counted-best on (% of views) |
|---|---|---:|---:|---|---:|---:|---:|
| bunny/A | bvh-index | 149.6 | 13.5 | 12.21 (9.93 - 14.52) | 11.84 | 3.4 | 2.1 |
| bunny/A | tinybvh | 132.9 | 12.8 | 11.65 (9.48 - 14.52) | 11.51 | 94.8 | 77.7 |
| bunny/A | flatbvh-sah | 151.4 | 13.7 | 12.31 (9.97 - 14.51) | 11.75 | 1.4 | 2.4 |
| bunny/A | rtree | 911.7 | 75.3 | 12.58 (11.26 - 14.73) | 12.51 | 0.0 | 0.0 |
| bunny/A | pca-oriented | 208.0 | 19.6 | 12.30 (9.43 - 14.18) | 11.24 | 0.0 | 0.0 |
| bunny/A | uniform-grid | 229.0 | 13.8 | 15.14 (14.13 - 17.95) | 18.05 | 0.3 | 17.9 |
| bunny/A | lbvh | 167.2 | 15.5 | 12.13 (9.71 - 14.41) | n/a | 0.0 | 0.0 |
| bunny/A | fitted | | | node test 10.82 ns, triangle test 14.59 ns: ratio 1.35 (the gates use 1.2), R2 0.986 | | | |
| bunny/B | bvh-index | 135.9 | 12.8 | 11.77 (9.72 - 14.37) | 11.84 | 25.8 | 37.8 |
| bunny/B | tinybvh | 133.1 | 12.8 | 11.63 (9.49 - 14.39) | 11.51 | 64.6 | 35.1 |
| bunny/B | flatbvh-sah | 137.6 | 12.9 | 11.79 (9.72 - 14.38) | 11.75 | 9.3 | 12.0 |
| bunny/B | rtree | 915.0 | 75.3 | 12.52 (11.27 - 14.66) | 12.51 | 0.0 | 0.0 |
| bunny/B | pca-oriented | 195.5 | 18.9 | 11.98 (9.32 - 14.08) | 11.24 | 0.0 | 0.0 |
| bunny/B | uniform-grid | 230.3 | 13.8 | 15.08 (14.02 - 18.04) | 18.05 | 0.0 | 15.1 |
| bunny/B | lbvh | 151.6 | 14.6 | 11.68 (9.47 - 14.29) | n/a | 0.3 | 0.0 |
| bunny/B | fitted | | | node test 10.53 ns, triangle test 14.88 ns: ratio 1.41 (the gates use 1.2), R2 0.986 | | | |
| dragon_res4/B | bvh-index | 131.4 | 11.8 | 11.90 (10.40 - 14.35) | 11.84 | 63.2 | 70.8 |
| dragon_res4/B | tinybvh | 132.6 | 12.1 | 11.85 (10.13 - 14.33) | 11.51 | 23.7 | 12.4 |
| dragon_res4/B | flatbvh-sah | 133.8 | 11.9 | 11.99 (10.44 - 14.31) | 11.75 | 13.1 | 10.7 |
| dragon_res4/B | rtree | 977.6 | 75.3 | 13.08 (11.77 - 15.08) | 12.51 | 0.0 | 0.0 |
| dragon_res4/B | pca-oriented | 204.8 | 18.0 | 12.39 (10.44 - 13.92) | 11.24 | 0.0 | 0.0 |
| dragon_res4/B | uniform-grid | 252.5 | 14.5 | 15.18 (14.26 - 18.22) | 18.05 | 0.0 | 6.2 |
| dragon_res4/B | lbvh | 153.4 | 14.0 | 11.75 (10.19 - 14.19) | n/a | 0.0 | 0.0 |
| dragon_res4/B | fitted | | | node test 11.28 ns, triangle test 16.46 ns: ratio 1.46 (the gates use 1.2), R2 0.989 | | | |
| dragon_res3/B | bvh-index | 155.5 | 13.0 | 12.46 (11.33 - 14.34) | 11.84 | 75.6 | 81.1 |
| dragon_res3/B | tinybvh | 162.0 | 13.5 | 12.50 (11.11 - 14.31) | 11.51 | 12.4 | 5.8 |
| dragon_res3/B | flatbvh-sah | 161.6 | 13.2 | 12.65 (11.39 - 14.32) | 11.75 | 12.0 | 11.7 |
| dragon_res3/B | rtree | 1251.2 | 90.3 | 13.81 (12.24 - 15.46) | 12.51 | 0.0 | 0.0 |
| dragon_res3/B | pca-oriented | 257.5 | 20.7 | 13.10 (11.56 - 14.03) | 11.24 | 0.0 | 0.0 |
| dragon_res3/B | uniform-grid | 392.7 | 21.3 | 17.22 (14.60 - 20.48) | 18.05 | 0.0 | 1.4 |
| dragon_res3/B | lbvh | 186.5 | 15.8 | 12.32 (11.19 - 14.21) | n/a | 0.0 | 0.0 |
| dragon_res3/B | fitted | | | node test 13.24 ns, triangle test 17.04 ns: ratio 1.29 (the gates use 1.2), R2 0.989 | | | |

## Reading per unit

- **bunny/A**: tinybvh is the fastest on 95 % of the views; picking per view by measured time is 0.00 % faster than the one fastest structure, so a per-view choice has no time headroom here (limit 1 %); the counted-best structure is the fastest on 78 % of the views.
- **bunny/B**: tinybvh is the fastest on 65 % of the views; picking per view by measured time is -0.28 % faster than the one fastest structure, so a per-view choice has no time headroom here (limit 1 %); the counted-best structure is the fastest on 51 % of the views.
- **dragon_res4/B**: bvh-index is the fastest on 63 % of the views; picking per view by measured time is 0.34 % faster than the one fastest structure, so a per-view choice has no time headroom here (limit 1 %); the counted-best structure is the fastest on 70 % of the views.
- **dragon_res3/B**: bvh-index is the fastest on 76 % of the views; picking per view by measured time is -0.08 % faster than the one fastest structure, so a per-view choice has no time headroom here (limit 1 %); the counted-best structure is the fastest on 84 % of the views.

## Not timed

- `bruteforce`: not timed: the linear scan is the cost ceiling, never picked by a selection idea (--time-bruteforce times it)
- `octree`: attcs/OrthoTree parks stucked boxes on INTERNAL nodes; CountedTree has no way to carry primitives on an internal node, so an export would have to invent children the library does not have
- `kdtree`: indexicon kd builds node regions from the full-float-range default narrowed only by cuts at primitive CENTRES, so node regions are not primitive bounds and an exported tree could not answer rays correctly; unsound to export, not merely unreachable
- `nosp-oracle`: not timed: built per view, a reference, never a label
- `quadtree`: 2-D structure; neither W_ray nor W_cull is 2-D

## Estimate

- estimate: network rows 0 (no network, nothing learned); measure about 425 s (0.12 h): bunny/A 103 s, bunny/B 102 s, dragon_res4/B 104 s, dragon_res3/B 115 s; every other stage is seconds

## What this does not say

- The timed walk is the common counted kernel with its counters compiled out (trees) and the counted DDA (uniform grid): the walk the selection ideas count. It is not a library's native traversal (tinybvh's or madmann91's own code may be faster than the common kernel).
- CPU, one thread, one laptop; closest-hit rays of one 64 x 64 grid per view, warm caches.
- A PASS says the timing is usable (all structures timed, hits equal, A/A within the limit). It is not a win of any structure or idea.
- octree and kdtree are not timed: the engine has no counted form for them, so the selection ideas never counted them either.
- Quick runs time a few views with few rounds: wiring and the estimate only, never a verdict.
