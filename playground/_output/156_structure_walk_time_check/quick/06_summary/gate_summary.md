# 156_structure_walk_time_check - gate summary (quick run)

gate: for every mesh x config unit (bunny at config A and at config B, dragon_res4 and dragon_res3 at config B): every one of the 7 structures is timed on every chosen view with the hits of the counted walk, and the A/A copy's pooled time is within 1 % of its reference

Gate DECLARED: confirmed by the owner 2026-11-18 (multiple choice) (plan_structure_walk_time_check.md section 3).

A measurement idea: no network, nothing learned. The walks are the CPU walks the selection ideas count (the common kernel, counters compiled out), timed on one pinned core.

## The measurement check (the gate)

| unit | triangles | views | structures not timed | views missing | hit mismatches | A/A pooled ratio (95 % CI) | A/A per-view error p95 | gate |
|---|---:|---:|---:|---:|---:|---|---:|---|
| bunny/A | 4968 | 12 | 0 | 0 | 0 | 0.9982 (0.9937 - 1.0009) | 1.5 % | pass |
| bunny/B | 4968 | 12 | 0 | 0 | 0 | 0.9918 (0.9884 - 0.9976) | 1.9 % | pass |
| dragon_res4/B | 11102 | 12 | 0 | 0 | 0 | 1.0036 (0.9971 - 1.0092) | 2.7 % | pass |
| dragon_res3/B | 47794 | 12 | 0 | 0 | 0 | 0.9994 (0.9929 - 1.0045) | 2.0 % | pass |

## Finding: does the count order structures as the clock does? (reported, not gated)

| unit | views | rank agreement per view (median) | counted-best is fastest (% of views) | time lost by picking the counted-best (95 % CI) | views lost beyond noise | best single by count | best single by time |
|---|---|---:|---:|---|---:|---|---|
| bunny/A | all (12) | 0.893 | 58.3 | 20.51 % (0.19 to 40.81) | 33.3 % | tinybvh | tinybvh |
| bunny/A | interleaved (6) | 0.554 | 33.3 | 40.69 % (21.97 to 57.28) | 66.7 % | uniform-grid | tinybvh |
| bunny/A | cap_holdout (6) | 0.929 | 83.3 | 0.01 % (0.00 to 0.08) | 0.0 % | tinybvh | tinybvh |
| bunny/B | all (12) | 0.839 | 16.7 | 21.78 % (2.62 to 41.42) | 50.0 % | flatbvh-sah | tinybvh |
| bunny/B | interleaved (6) | 0.500 | 0.0 | 41.65 % (23.56 to 57.26) | 83.3 % | uniform-grid | bvh-index |
| bunny/B | cap_holdout (6) | 0.929 | 33.3 | 1.83 % (0.09 to 3.72) | 16.7 % | flatbvh-sah | tinybvh |
| dragon_res4/B | all (12) | 0.929 | 50.0 | 15.98 % (0.03 to 35.30) | 16.7 % | bvh-index | bvh-index |
| dragon_res4/B | interleaved (6) | 0.893 | 33.3 | 33.48 % (0.17 to 51.69) | 33.3 % | uniform-grid | tinybvh |
| dragon_res4/B | cap_holdout (6) | 0.946 | 66.7 | 0.02 % (0.00 to 0.13) | 0.0 % | bvh-index | bvh-index |
| dragon_res3/B | all (12) | 0.964 | 75.0 | 10.37 % (0.00 to 27.47) | 8.3 % | bvh-index | bvh-index |
| dragon_res3/B | interleaved (6) | 0.893 | 50.0 | 21.31 % (0.01 to 39.88) | 16.7 % | uniform-grid | bvh-index |
| dragon_res3/B | cap_holdout (6) | 1.000 | 100.0 | 0.00 % (0.00 to 0.00) | 0.0 % | bvh-index | bvh-index |

## Finding: is there time headroom for a per-view choice? (reported, not gated)

Ratios against the one fastest structure; below 1 is faster. The counted column is the gates' own ceiling. The measured column is split-half (picked on the even rounds, paid on the odd rounds), so noise is not read as headroom.

| unit | views | counted: per-view best / best single | measured: per-view fastest / fastest single (95 % CI) | counted-best per view, in measured time / fastest single (95 % CI) |
|---|---|---:|---|---|
| bunny/A | all (12) | 0.9222 | 1.0001 (0.9999 - 1.0005) | 1.2051 (1.0018 - 1.3945) |
| bunny/A | interleaved (6) | 0.9960 | 1.0002 (1.0000 - 1.0019) | 1.4069 (1.2197 - 1.5786) |
| bunny/A | cap_holdout (6) | 1.0000 | 0.9999 (0.9995 - 1.0000) | 1.0000 (1.0000 - 1.0000) |
| bunny/B | all (12) | 0.9270 | 0.9959 (0.9881 - 1.0021) | 1.2104 (1.0278 - 1.3915) |
| bunny/B | interleaved (6) | 0.9955 | 0.9844 (0.9589 - 0.9972) | 1.4018 (1.2188 - 1.5557) |
| bunny/B | cap_holdout (6) | 0.9979 | 1.0012 (0.9995 - 1.0071) | 1.0181 (1.0002 - 1.0377) |
| dragon_res4/B | all (12) | 0.9111 | 0.9927 (0.9846 - 1.0002) | 1.1502 (1.0000 - 1.3185) |
| dragon_res4/B | interleaved (6) | 0.9824 | 0.9981 (0.9848 - 1.0030) | 1.3307 (0.9797 - 1.5257) |
| dragon_res4/B | cap_holdout (6) | 1.0000 | 1.0002 (1.0000 - 1.0018) | 1.0002 (1.0000 - 1.0013) |
| dragon_res3/B | all (12) | 0.9423 | 0.9988 (0.9965 - 1.0004) | 1.0995 (1.0000 - 1.2648) |
| dragon_res3/B | interleaved (6) | 0.8941 | 0.9972 (0.9949 - 1.0000) | 1.2037 (1.0000 - 1.3726) |
| dragon_res3/B | cap_holdout (6) | 1.0000 | 1.0002 (1.0000 - 1.0015) | 1.0000 (1.0000 - 1.0000) |

## The price of one counted unit, per structure (all views of the unit)

Nanoseconds per composite unit: median over the views (5th - 95th percentile). One price per structure is what idea 55 used; a wide range, or prices that differ between structures, is why a count is not a time.

| unit | structure | ns per ray | counted per ray | ns per counted unit | idea 55's price (bunny) | fastest on (% of views) | counted-best on (% of views) |
|---|---|---:|---:|---|---:|---:|---:|
| bunny/A | bvh-index | 147.4 | 13.6 | 11.97 (10.02 - 14.37) | 11.84 | 0.0 | 0.0 |
| bunny/A | tinybvh | 131.6 | 13.0 | 11.30 (9.43 - 14.41) | 11.51 | 91.7 | 66.7 |
| bunny/A | flatbvh-sah | 147.4 | 13.6 | 12.12 (9.99 - 14.34) | 11.75 | 0.0 | 0.0 |
| bunny/A | rtree | 886.9 | 74.9 | 12.52 (11.12 - 14.72) | 12.51 | 0.0 | 0.0 |
| bunny/A | pca-oriented | 190.4 | 18.1 | 12.05 (9.64 - 13.97) | 11.24 | 0.0 | 0.0 |
| bunny/A | uniform-grid | 224.8 | 13.6 | 15.04 (14.15 - 17.84) | 18.05 | 0.0 | 33.3 |
| bunny/A | lbvh | 163.4 | 15.3 | 12.00 (9.76 - 14.25) | n/a | 8.3 | 0.0 |
| bunny/A | fitted | | | node test 10.95 ns, triangle test 13.98 ns: ratio 1.28 (the gates use 1.2), R2 0.983 | | | |
| bunny/B | bvh-index | 134.4 | 12.9 | 11.69 (9.61 - 14.31) | 11.84 | 25.0 | 33.3 |
| bunny/B | tinybvh | 132.0 | 13.0 | 11.46 (9.44 - 14.38) | 11.51 | 75.0 | 16.7 |
| bunny/B | flatbvh-sah | 134.5 | 12.9 | 11.66 (9.61 - 14.30) | 11.75 | 0.0 | 16.7 |
| bunny/B | rtree | 885.0 | 74.9 | 12.59 (11.03 - 14.78) | 12.51 | 0.0 | 0.0 |
| bunny/B | pca-oriented | 179.0 | 17.5 | 11.96 (9.27 - 14.01) | 11.24 | 0.0 | 0.0 |
| bunny/B | uniform-grid | 224.4 | 13.6 | 14.86 (14.28 - 17.83) | 18.05 | 0.0 | 33.3 |
| bunny/B | lbvh | 148.7 | 14.4 | 11.55 (9.42 - 14.24) | n/a | 0.0 | 0.0 |
| bunny/B | fitted | | | node test 10.57 ns, triangle test 14.15 ns: ratio 1.34 (the gates use 1.2), R2 0.982 | | | |
| dragon_res4/B | bvh-index | 129.4 | 11.7 | 12.01 (10.39 - 14.26) | 11.84 | 58.3 | 58.3 |
| dragon_res4/B | tinybvh | 129.6 | 12.1 | 11.64 (9.97 - 14.22) | 11.51 | 33.3 | 16.7 |
| dragon_res4/B | flatbvh-sah | 131.8 | 12.0 | 11.98 (10.35 - 14.24) | 11.75 | 8.3 | 8.3 |
| dragon_res4/B | rtree | 923.0 | 71.4 | 13.26 (11.65 - 14.87) | 12.51 | 0.0 | 0.0 |
| dragon_res4/B | pca-oriented | 193.1 | 17.4 | 12.32 (10.27 - 13.90) | 11.24 | 0.0 | 0.0 |
| dragon_res4/B | uniform-grid | 239.9 | 13.6 | 16.04 (14.27 - 18.64) | 18.05 | 0.0 | 16.7 |
| dragon_res4/B | lbvh | 149.5 | 13.8 | 11.72 (10.10 - 14.15) | n/a | 0.0 | 0.0 |
| dragon_res4/B | fitted | | | node test 10.89 ns, triangle test 16.43 ns: ratio 1.51 (the gates use 1.2), R2 0.986 | | | |
| dragon_res3/B | bvh-index | 152.9 | 13.1 | 12.29 (11.06 - 14.22) | 11.84 | 83.3 | 83.3 |
| dragon_res3/B | tinybvh | 155.1 | 13.6 | 12.06 (10.80 - 14.07) | 11.51 | 8.3 | 0.0 |
| dragon_res3/B | flatbvh-sah | 157.3 | 13.3 | 12.43 (11.15 - 14.14) | 11.75 | 8.3 | 8.3 |
| dragon_res3/B | rtree | 1200.6 | 88.3 | 13.75 (12.30 - 14.70) | 12.51 | 0.0 | 0.0 |
| dragon_res3/B | pca-oriented | 242.3 | 20.3 | 12.73 (11.25 - 13.71) | 11.24 | 0.0 | 0.0 |
| dragon_res3/B | uniform-grid | 352.4 | 19.7 | 16.51 (14.80 - 18.66) | 18.05 | 0.0 | 8.3 |
| dragon_res3/B | lbvh | 177.3 | 15.6 | 11.93 (10.94 - 14.03) | n/a | 0.0 | 0.0 |
| dragon_res3/B | fitted | | | node test 12.59 ns, triangle test 17.05 ns: ratio 1.35 (the gates use 1.2), R2 0.988 | | | |

## Reading per unit

- **bunny/A**: tinybvh is the fastest on 92 % of the views; picking per view by measured time is -0.01 % faster than the one fastest structure, so a per-view choice has no time headroom here (limit 1 %); the counted-best structure is the fastest on 58 % of the views.
- **bunny/B**: tinybvh is the fastest on 75 % of the views; picking per view by measured time is 0.41 % faster than the one fastest structure, so a per-view choice has no time headroom here (limit 1 %); the counted-best structure is the fastest on 17 % of the views.
- **dragon_res4/B**: bvh-index is the fastest on 58 % of the views; picking per view by measured time is 0.73 % faster than the one fastest structure, so a per-view choice has no time headroom here (limit 1 %); the counted-best structure is the fastest on 50 % of the views.
- **dragon_res3/B**: bvh-index is the fastest on 83 % of the views; picking per view by measured time is 0.12 % faster than the one fastest structure, so a per-view choice has no time headroom here (limit 1 %); the counted-best structure is the fastest on 75 % of the views.

## Not timed

- `bruteforce`: not timed: the linear scan is the cost ceiling, never picked by a selection idea (--time-bruteforce times it)
- `octree`: attcs/OrthoTree parks stucked boxes on INTERNAL nodes; CountedTree has no way to carry primitives on an internal node, so an export would have to invent children the library does not have
- `kdtree`: indexicon kd builds node regions from the full-float-range default narrowed only by cuts at primitive CENTRES, so node regions are not primitive bounds and an exported tree could not answer rays correctly; unsound to export, not merely unreachable
- `nosp-oracle`: not timed: built per view, a reference, never a label
- `quadtree`: 2-D structure; neither W_ray nor W_cull is 2-D

## What this does not say

- The timed walk is the common counted kernel with its counters compiled out (trees) and the counted DDA (uniform grid): the walk the selection ideas count. It is not a library's native traversal (tinybvh's or madmann91's own code may be faster than the common kernel).
- CPU, one thread, one laptop; closest-hit rays of one 64 x 64 grid per view, warm caches.
- A PASS says the timing is usable (all structures timed, hits equal, A/A within the limit). It is not a win of any structure or idea.
- octree and kdtree are not timed: the engine has no counted form for them, so the selection ideas never counted them either.
- Quick runs time a few views with few rounds: wiring and the estimate only, never a verdict.
